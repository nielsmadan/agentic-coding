import json
import os
import pwd
import re
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).with_name("antigravity-statusline")
loader = SourceFileLoader("antigravity_statusline", str(SCRIPT))
statusline = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(statusline)

NOW = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
RESET = NOW + timedelta(days=5)
GEMINI_RESET = RESET.replace(microsecond=123456)


def state(model_name, effort="high"):
    return {
        "cwd": "/tmp",
        "model": {"display_name": model_name, "effort": effort},
        "context_window": {"used_percentage": 42},
        "terminal_width": 100,
        "quota": {
            "gemini-weekly": {
                "remaining_fraction": 0.6,
                "reset_time": GEMINI_RESET.strftime("%Y-%m-%dT%H:%M:%S.%f789Z"),
            },
            "3p-weekly": {"remaining_fraction": 0.9, "reset_time": RESET.isoformat()},
        },
    }


class StatuslineTest(unittest.TestCase):
    def test_gemini_model_and_effort_render_as_neon_high(self):
        payload = state("Gemini Neon (High)")
        payload["quota"] = {}
        with patch.dict(os.environ, {"AGENT_SANDBOX": "1"}):
            footer = statusline.render(payload, NOW)
        self.assertEqual(
            re.sub(r"\x1b\[[0-9;]*m", "", footer),
            "AG 🔒 │ 🤖 neon high │ 🧠 ▓▓▓▓░░░░░░ 42%",
        )

    def test_uses_the_weekly_quota_for_the_active_model_family(self):
        for name, used, reset in (
            ("Gemini Neon (High)", 40, GEMINI_RESET),
            ("Claude Opus 5.5 (High)", 10, RESET),
        ):
            with self.subTest(model=name):
                payload = statusline.claude_payload(state(name), NOW)
                self.assertEqual(
                    payload["rate_limits"]["seven_day"],
                    {"used_percentage": used, "resets_at": reset.timestamp()},
                )

    def test_missing_model_at_startup(self):
        payload = statusline.claude_payload(
            {"model": None, "context_window": None}, NOW
        )
        self.assertEqual(payload["model"], {"display_name": None})
        self.assertEqual(payload["rate_limits"]["seven_day"], None)

    def fake_rl(self, directory, seconds=0):
        rl = directory / "rl"
        rl.write_text(f"""#!{sys.executable}
import json, os, sys, time
from pathlib import Path
call = {{'argv': sys.argv[1:], 'stdin': sys.stdin.read(), 'leads': os.getsid(0) == os.getpid()}}
Path({str(directory / "new")!r}).write_text(json.dumps(call))
os.replace({str(directory / "new")!r}, {str(directory / "call")!r})
time.sleep({seconds})
""")
        rl.chmod(0o700)
        return rl

    def recorded(self, directory):
        deadline = time.monotonic() + 10
        while not (directory / "call").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        return json.loads((directory / "call").read_text())

    def run_script(self, directory, rl, payload):
        source = SCRIPT.read_text()
        for original in ('Path("/opt/bin/rl")', "SCRIPT.parents[1]"):
            self.assertEqual(source.count(original), 1)
        script = directory / "antigravity-statusline"
        script.write_text(
            source.replace('Path("/opt/bin/rl")', f"Path({str(rl)!r})")
            .replace("SCRIPT.parents[1]", f"Path({str(SCRIPT.parents[1])!r})")
        )
        return subprocess.run(
            [sys.executable, str(script)],
            input=payload,
            env={
                **os.environ,
                "PYTHONPATH": str(SCRIPT.parent),
                "PYTHONDONTWRITEBYTECODE": "1",
                "XDG_DATA_HOME": str(directory / "share"),
            },
            capture_output=True, text=True, timeout=30,
        )

    def test_hands_the_raw_payload_to_a_slow_ringleader_without_waiting(self):
        payload = json.dumps(state("Gemini Neon (High)"), indent=3)
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            started = time.monotonic()
            done = self.run_script(directory, self.fake_rl(directory, seconds=8), payload)
            self.assertLess(time.monotonic() - started, 6)
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            self.assertIn("neon high", re.sub(r"\x1b\[[0-9;]*m", "", done.stdout))
            self.assertEqual(self.recorded(directory), {
                "argv": ["usage", "capture", "antigravity", "--state-dir", f"{name}/share/ringleader"],
                "stdin": payload,
                "leads": True,
            })

    def test_a_capture_that_cannot_start_leaves_the_footer_and_exit_code(self):
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            done = self.run_script(directory, directory, json.dumps(state("Gemini Neon (High)")))
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            self.assertIn("neon high", re.sub(r"\x1b\[[0-9;]*m", "", done.stdout))

    def test_finds_ringleader_on_the_path_when_it_is_not_deployed(self):
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            self.fake_rl(directory)
            with patch.object(statusline, "RL", directory / "missing"), patch.dict(os.environ, {"PATH": name}):
                statusline.pass_on_usage(b"{}", directory)
            self.assertEqual(self.recorded(directory)["stdin"], "{}")

    def test_data_home_is_the_configured_one_or_the_accounts(self):
        account = Path(pwd.getpwuid(os.getuid()).pw_dir)
        with patch.dict(os.environ, {"HOME": "/elsewhere", "XDG_DATA_HOME": "/data"}):
            self.assertEqual(statusline.account_data_home(), Path("/data"))
            del os.environ["XDG_DATA_HOME"]
            self.assertEqual(statusline.account_data_home(), account / ".local/share")

    def test_installs_only_when_the_user_has_no_custom_footer(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(json.dumps({"theme": "dark"}))
            statusline.install(path)
            installed = json.loads(path.read_text())
            self.assertEqual(installed["statusLine"]["type"], "command")
            self.assertEqual(installed["theme"], "dark")

            custom = {"theme": "dark", "statusLine": {"command": "custom"}}
            path.write_text(json.dumps(custom))
            statusline.install(path)
            self.assertEqual(json.loads(path.read_text()), custom)


if __name__ == "__main__":
    unittest.main()
