import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

STATUSLINE = Path(__file__).with_name("statusline.sh")
CAPTURE_SCRIPT = Path(__file__).with_name("capture-usage.py")
KILLED_DURING_WRITE = """
import json, os, runpy, signal, sys
def dump(snapshot, handle):
    handle.write("{" * 4096)
    handle.flush()
    os.kill(os.getpid(), signal.SIGKILL)
json.dump = dump
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
TIMEZONE = ZoneInfo("Europe/Berlin")
RESET_AT = datetime(2026, 8, 29, 10, tzinfo=TIMEZONE)


def calculate_fields(at: datetime) -> dict[str, str]:
    source = STATUSLINE.read_text()
    match = re.search(r"\| jq .*? -r '\n(.*?)'\)\"\n", source, re.DOTALL)
    if match is None:
        raise RuntimeError("statusline jq program not found")

    payload = {
        "workspace": {"current_dir": "/tmp/project"},
        "model": {"display_name": "Test"},
        "output_style": {"name": "default"},
        "context_window": {"used_percentage": 0},
        "rate_limits": {
            "seven_day": {
                "used_percentage": 21,
                "resets_at": RESET_AT.timestamp(),
            }
        },
    }
    env = os.environ.copy()
    env["TZ"] = "Europe/Berlin"
    result = subprocess.run(
        [
            "jq",
            "-r",
            "-L",
            str(STATUSLINE.parent),
            "--argjson",
            "test_now",
            str(at.timestamp()),
            match.group(1).replace(
                'include "weekly-usage";',
                'include "weekly-usage";\ndef now: $test_now;',
            ),
        ],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=True,
        env=env,
    )
    return dict(part.split("=", 1) for part in shlex.split(result.stdout))


def cache_after(requested_at: float, ttl: str = "1h") -> dict:
    return {"ttl": ttl, "expires_at": requested_at + {"5m": 300, "1h": 3600}[ttl]}


def capture_weekly_usage(
    directory: str, weekly: dict, prompt_cache: dict | None = None
) -> str:
    env = dict(os.environ, XDG_DATA_HOME=directory)
    env.pop("ANTHROPIC_BASE_URL", None)
    if prompt_cache is None:
        prompt_cache = cache_after(datetime.now().timestamp())
    payload = {
        "cwd": directory,
        "rate_limits": {"seven_day": weekly},
        "prompt_cache": prompt_cache,
    }
    return subprocess.run(
        ["bash", str(STATUSLINE), "--capture-usage"],
        input=json.dumps(payload),
        env=env,
        text=True,
        capture_output=True,
        timeout=5,
        check=True,
    ).stdout


class StatuslineUsageTest(unittest.TestCase):
    def test_daily_allowance_advances_at_five_am_local_time(self) -> None:
        before = calculate_fields(datetime(2026, 8, 24, 4, 59, tzinfo=TIMEZONE))
        after = calculate_fields(datetime(2026, 8, 24, 5, 0, tzinfo=TIMEZONE))

        self.assertEqual(before["seven_today"], "8")
        self.assertEqual(after["seven_today"], "22")

    def test_reset_countdown_remains_exact(self) -> None:
        at = datetime(2026, 8, 24, 9, 20, tzinfo=TIMEZONE)

        fields = calculate_fields(at)

        self.assertEqual(
            fields["seven_left"], str(int(RESET_AT.timestamp() - at.timestamp()))
        )

    def test_captures_current_weekly_usage_across_session_redraws(self) -> None:
        reset = (datetime.now(TIMEZONE) + timedelta(days=3)).timestamp()
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "ringleader/claude-limits.json"

            for used, resets_at, expected in (
                (60, reset, 60),
                (41, reset, 60),
                (62, reset, 62),
                (3, reset + 604800, 3),
            ):
                weekly = {"used_percentage": used, "resets_at": resets_at}
                capture_weekly_usage(directory, weekly)
                self.assertEqual(
                    json.loads(capture.read_text())["rate_limits"]["seven_day"],
                    {"used_percentage": expected, "resets_at": resets_at},
                )

    def test_replaces_an_expired_capture_with_the_current_reading(self) -> None:
        now = datetime.now(TIMEZONE)
        reset = (now + timedelta(days=2)).timestamp()
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "ringleader/claude-limits.json"
            capture.parent.mkdir()
            capture.write_text(
                json.dumps(
                    {
                        "captured_at": (now - timedelta(days=3)).timestamp(),
                        "rate_limits": {
                            "seven_day": {"used_percentage": 98, "resets_at": reset}
                        },
                    }
                )
            )

            weekly = {"used_percentage": 88, "resets_at": reset}
            capture_weekly_usage(directory, weekly)

            snapshot = json.loads(capture.read_text())
            self.assertEqual(snapshot["rate_limits"]["seven_day"], weekly)
            self.assertGreater(
                snapshot["captured_at"], (now - timedelta(minutes=1)).timestamp()
            )

    def test_an_idle_session_keeps_the_time_of_its_last_request(self) -> None:
        now = int(datetime.now().timestamp())
        weekly = {"used_percentage": 40, "resets_at": now + 86400}
        for ttl in ("5m", "1h"):
            with self.subTest(ttl=ttl), tempfile.TemporaryDirectory() as directory:
                capture = Path(directory) / "ringleader/claude-limits.json"

                capture_weekly_usage(directory, weekly, cache_after(now - 7200, ttl))

                self.assertEqual(
                    json.loads(capture.read_text())["captured_at"], now - 7200
                )

    def test_an_idle_session_does_not_replace_a_newer_reading(self) -> None:
        now = int(datetime.now().timestamp())
        newer = {"used_percentage": 60, "resets_at": now + 86400}
        older = {"used_percentage": 70, "resets_at": now + 43200}
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "ringleader/claude-limits.json"

            capture_weekly_usage(directory, newer, cache_after(now - 1200))
            capture_weekly_usage(directory, older, cache_after(now - 7200))

            self.assertEqual(
                json.loads(capture.read_text()),
                {"captured_at": now - 1200, "rate_limits": {"seven_day": newer}},
            )

    def test_a_capture_is_never_dated_in_the_future(self) -> None:
        now = datetime.now().timestamp()
        weekly = {"used_percentage": 40, "resets_at": now + 86400}
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "ringleader/claude-limits.json"

            capture_weekly_usage(directory, weekly, cache_after(now + 600))

            self.assertLessEqual(
                json.loads(capture.read_text())["captured_at"],
                datetime.now().timestamp(),
            )

    def test_saves_nothing_when_the_request_time_is_unknown(self) -> None:
        now = datetime.now().timestamp()
        weekly = {"used_percentage": 40, "resets_at": now + 86400}
        for prompt_cache in (
            {},
            {"ttl": "1h", "expires_at": None},
            {"ttl": "2h", "expires_at": now + 7200},
        ):
            with (
                self.subTest(prompt_cache=prompt_cache),
                tempfile.TemporaryDirectory() as directory,
            ):
                line = capture_weekly_usage(directory, weekly, prompt_cache)

                self.assertIn("40%", line)
                self.assertFalse((Path(directory) / "ringleader").exists())

    def test_a_capture_after_killed_redraws_leaves_one_whole_file(self) -> None:
        reset = (datetime.now(TIMEZONE) + timedelta(days=3)).timestamp()
        weekly = {"used_percentage": 60, "resets_at": reset}
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "ringleader/claude-limits.json"
            capture.parent.mkdir()
            existing = json.dumps({"captured_at": 0, "rate_limits": {}})
            capture.write_text(existing)
            for _ in range(2):
                killed = subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        KILLED_DURING_WRITE,
                        str(CAPTURE_SCRIPT),
                        str(capture),
                    ],
                    input=existing,
                    text=True,
                    timeout=5,
                )
                self.assertEqual(killed.returncode, -signal.SIGKILL)
                self.assertEqual(capture.read_text(), existing)

            capture_weekly_usage(directory, weekly)

            self.assertEqual(
                {entry.name for entry in capture.parent.iterdir()},
                {"claude-limits.json", "claude-limits.lock"},
            )
            self.assertEqual(
                json.loads(capture.read_text())["rate_limits"]["seven_day"], weekly
            )
            self.assertEqual(capture.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
