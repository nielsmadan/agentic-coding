from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]

RENDER = """
set -e
eval "$(sed -n '/^render_autonomous_pratfall_config()/,/^}/p;/^codex_advisor_read_only()/,/^}/p' "$SCRIPT_DIR/sync.sh")"
render_autonomous_pratfall_config
"""


def render(script_dir, uses_nono, config_home):
    env = {
        "PATH": "/usr/bin:/bin",
        "SCRIPT_DIR": str(script_dir),
        "PROFILE": "test",
        "USES_NONO": uses_nono,
        "XDG_CONFIG_HOME": str(config_home),
    }
    return subprocess.run(
        ["bash", "-c", f'SCRIPT_DIR="$SCRIPT_DIR"; {RENDER}'], env=env, capture_output=True, text=True
    )


def codex_args(config_home):
    config = tomllib.loads((Path(config_home) / "pratfall" / "config.toml").read_text())
    return config["profiles"]["advisor-codex"]["native_args"], config["defaults"]


class PratfallRenderTest(unittest.TestCase):
    def test_without_nono_the_codex_advisor_is_read_only_with_no_approvals(self):
        with tempfile.TemporaryDirectory() as home:
            result = render(ROOT, "false", home)
            self.assertEqual(result.returncode, 0, result.stderr)
            args, defaults = codex_args(home)
            self.assertEqual(args[:4], ["--sandbox", "read-only", "-c", 'approval_policy="never"'])
            self.assertEqual(defaults, {"timeout": 300})

    def test_with_nono_the_codex_advisor_keeps_full_access(self):
        with tempfile.TemporaryDirectory() as home:
            result = render(ROOT, "true", home)
            self.assertEqual(result.returncode, 0, result.stderr)
            args, _ = codex_args(home)
            self.assertEqual(args[:2], ["--sandbox", "danger-full-access"])

    def test_without_nono_a_moved_sandbox_line_fails_the_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            script_dir = Path(tmp) / "ac"
            (script_dir / "pratfall").mkdir(parents=True)
            (script_dir / "sync.sh").write_text((ROOT / "sync.sh").read_text())
            source = (ROOT / "pratfall" / "config.toml").read_text()
            moved = source.replace('"--sandbox", "danger-full-access",', '"--sandbox","danger-full-access",')
            self.assertNotEqual(moved, source)
            (script_dir / "pratfall" / "config.toml").write_text(moved)
            result = render(script_dir, "false", Path(tmp) / "home")
            self.assertEqual(result.returncode, 1)
            self.assertIn("no longer has the danger-full-access line", result.stderr)
            self.assertFalse((Path(tmp) / "home" / "pratfall" / "config.toml").exists())


if __name__ == "__main__":
    unittest.main()
