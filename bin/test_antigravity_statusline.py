import json
import os
import re
import shlex
import tempfile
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


class CaptureQuotaTests(unittest.TestCase):
    def test_forwards_only_the_quota_section_to_ringleader(self):
        with tempfile.TemporaryDirectory() as directory:
            argv = Path(directory) / "argv"
            stdin = Path(directory) / "stdin"
            rl = Path(directory) / "rl"
            rl.write_text(
                f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {shlex.quote(str(argv))}\n"
                f"cat > {shlex.quote(str(stdin))}\n"
            )
            rl.chmod(0o755)
            payload = state("Gemini Neon (High)")
            with patch.dict(os.environ, {"PATH": f"{directory}:/usr/bin:/bin"}):
                capture = statusline.capture_quota(payload)
            self.assertEqual(capture.wait(timeout=5), 0)
            self.assertEqual(
                argv.read_text().splitlines(), ["usage", "capture", "antigravity"]
            )
            self.assertEqual(json.loads(stdin.read_text()), {"quota": payload["quota"]})

    def test_capture_failure_is_silent(self):
        with patch.dict(os.environ, {"PATH": "/nonexistent"}):
            self.assertIsNone(statusline.capture_quota(state("Gemini Neon (High)")))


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
