from pathlib import Path
import re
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


CODEX_ADVISORS = ("advisor-codex", "advisor-codex-light")


def codex_args(config_home):
    config = tomllib.loads((Path(config_home) / "pratfall" / "config.toml").read_text())
    return {name: config["profiles"][name]["native_args"] for name in CODEX_ADVISORS}, config["defaults"]


def advisor_profiles():
    profiles = tomllib.loads((ROOT / "pratfall" / "config.toml").read_text())["profiles"]
    return {name: profile for name, profile in profiles.items() if name.startswith("advisor-")}


def guards(profile):
    return {key: value for key, value in profile.items() if key not in ("model", "effort")}


class PratfallRenderTest(unittest.TestCase):
    def test_without_nono_the_codex_advisors_are_read_only_with_no_approvals(self):
        with tempfile.TemporaryDirectory() as home:
            result = render(ROOT, "false", home)
            self.assertEqual(result.returncode, 0, result.stderr)
            advisors, defaults = codex_args(home)
            for name, args in advisors.items():
                with self.subTest(profile=name):
                    self.assertEqual(args[:4], ["--sandbox", "read-only", "-c", 'approval_policy="never"'])
            self.assertEqual(defaults, {"timeout": 300})

    def test_with_nono_the_codex_advisors_keep_full_access(self):
        with tempfile.TemporaryDirectory() as home:
            result = render(ROOT, "true", home)
            self.assertEqual(result.returncode, 0, result.stderr)
            advisors, _ = codex_args(home)
            for name, args in advisors.items():
                with self.subTest(profile=name):
                    self.assertEqual(args[:2], ["--sandbox", "danger-full-access"])

    def test_without_nono_a_codex_advisor_missing_the_sandbox_line_fails_the_render(self):
        source = (ROOT / "pratfall" / "config.toml").read_text()
        line = '  "--sandbox", "danger-full-access",\n'
        head, middle, tail = source.split(line)
        broken = {
            "moved in the full profile": head + line.replace(", ", ",") + middle + line + tail,
            "moved in the light profile": head + line + middle + line.replace(", ", ",") + tail,
            "deleted from the light profile": head + line + middle + tail,
            "doubled in one, deleted from the other": head + line + line + middle + tail,
            "repeated in another form": source.replace(line, line + '  "-c", "sandbox_mode=danger-full-access",\n'),
            "replaced in both": source.replace("danger-full-access", "workspace-write"),
        }
        for case, config in broken.items():
            with self.subTest(case), tempfile.TemporaryDirectory() as tmp:
                script_dir = Path(tmp) / "ac"
                (script_dir / "pratfall").mkdir(parents=True)
                (script_dir / "sync.sh").write_text((ROOT / "sync.sh").read_text())
                (script_dir / "pratfall" / "config.toml").write_text(config)
                result = render(script_dir, "false", Path(tmp) / "home")
                self.assertEqual(result.returncode, 1)
                self.assertIn("no longer has the danger-full-access line", result.stderr)
                self.assertFalse((Path(tmp) / "home" / "pratfall" / "config.toml").exists())

    def test_light_advisors_differ_from_their_full_counterparts_only_in_model_and_effort(self):
        profiles = advisor_profiles()
        light = [name for name in profiles if name.endswith("-light")]
        self.assertTrue(light)
        for name in light:
            with self.subTest(profile=name):
                self.assertEqual(guards(profiles[name]), guards(profiles[name.removesuffix("-light")]))

    def test_the_skill_calls_every_advisor_profile_and_no_other(self):
        skill = (ROOT / "loadout" / "skills" / "second-opinion" / "SKILL.md").read_text()
        called = set(re.findall(r"\bprat (advisor-[\w-]+) -f", skill))
        self.assertEqual(called, set(advisor_profiles()))


if __name__ == "__main__":
    unittest.main()
