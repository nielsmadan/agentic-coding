import json
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AntigravityStartupTest(unittest.TestCase):
    def test_refuses_a_missing_or_relative_interpreter(self):
        hook = ROOT / "bin/fleet-antigravity-startup"
        for env in ({}, {"SLIMEMOLD_HOOK_PYTHON": "python3"}):
            with self.subTest(env=env):
                result = subprocess.run(
                    [str(hook)], env=env, capture_output=True, text=True, timeout=5,
                )
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("requires the pinned Slime Mold interpreter", result.stderr)

    def test_runs_the_named_interpreter(self):
        with tempfile.TemporaryDirectory() as name:
            python = Path(name) / "python"
            python.write_text("#!/bin/sh\necho \"$@\"\ncat\n")
            python.chmod(0o700)
            result = subprocess.run(
                [str(ROOT / "bin/fleet-antigravity-startup")],
                env={"SLIMEMOLD_HOOK_PYTHON": str(python)},
                input="event", capture_output=True, text=True, timeout=5,
            )
            self.assertEqual((result.returncode, result.stdout), (0, "-I -m slimemold.antigravity_hook\nevent"), result.stderr)

    def test_the_rendered_hook_runs_this_script(self):
        hooks = json.loads((ROOT / "loadout/studio-antigravity-spores/hooks/antigravity-spore-startup.json").read_text())
        [hook] = hooks["zz-callboard-autojoin"]["SessionStart"]
        self.assertEqual(hook["command"], "/opt/ac/bin/fleet-antigravity-startup")


if __name__ == "__main__":
    unittest.main()
