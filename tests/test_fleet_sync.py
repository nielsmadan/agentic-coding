import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fleet.launcher_config import antigravity_home


ROOT = Path(__file__).resolve().parents[1]


class FleetSyncTest(unittest.TestCase):
    def render_antigravity(self, account, harness, tools):
        return subprocess.run(
            [str(ROOT / "bin/fleet-sync"), "--antigravity"],
            env={
                "HOME": str(account),
                "FLEET_HOME": str(harness),
                "XDG_CONFIG_HOME": str(account / ".config"),
                "PATH": f"{tools}:{Path(sys.executable).parent}:{os.defpath}",
            },
            text=True,
            capture_output=True,
            timeout=10,
        )

    def test_antigravity_settings_link_outside_home_is_refused(self):
        with tempfile.TemporaryDirectory() as scratch:
            account = Path(scratch).resolve()
            app = account / "antigravity"
            settings = app / ".gemini/antigravity-cli/settings.json"
            settings.parent.mkdir(parents=True)
            settings.symlink_to(account / "settings.json")
            with self.assertRaisesRegex(ValueError, "configuration trees must stay"):
                antigravity_home(str(app), account)

    def test_antigravity_onboarding_cache_link_outside_home_is_refused(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            account, harness, tools = (root / name for name in ("account", "harness", "bin"))
            cache = harness / "antigravity/.gemini/antigravity-cli/cache"
            cache.parent.mkdir(parents=True)
            outside = root / "outside"
            outside.mkdir()
            cache.symlink_to(outside, target_is_directory=True)
            onboarding = outside / "onboarding.json"
            initial = '{"consumerOnboardingComplete": false}\n'
            onboarding.write_text(initial)
            tools.mkdir()
            fake = tools / "loadout"
            fake.write_text("#!/bin/sh\nexit 0\n")
            fake.chmod(0o700)

            result = self.render_antigravity(account, harness, tools)
            self.assertEqual(result.returncode, 1)
            self.assertIn("Antigravity onboarding state must be a local file", result.stderr)
            self.assertEqual(onboarding.read_text(), initial)

    def test_antigravity_render_uses_only_its_own_home_and_registration(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            account, harness, tools = (root / name for name in ("account", "harness", "bin"))
            app = harness / "antigravity"
            app.mkdir(parents=True)
            tools.mkdir()
            existing_config = account / ".config/loadout/config.toml"
            existing_config.parent.mkdir(parents=True)
            existing_config.write_text("source = 'fixture'\nprofile = 'studio'\n")
            fake = tools / "loadout"
            fake.write_text(f"#!{sys.executable}\n" + """import json, os, sys
from pathlib import Path
keys = ('HOME', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME', 'XDG_CACHE_HOME')
config = Path(os.environ['XDG_CONFIG_HOME']) / 'loadout/config.toml'
print(json.dumps({'argv': sys.argv[1:], 'env': {key: os.environ[key] for key in keys},
                  'registration': config.read_text()}))
""")
            fake.chmod(0o700)

            result = self.render_antigravity(account, harness, tools)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {
                "argv": ["sync", "--root", str(ROOT), "--profile", "studio-antigravity-spores"],
                "env": {
                    "HOME": str(app),
                    "XDG_CONFIG_HOME": str(app / ".config"),
                    "XDG_DATA_HOME": str(app / ".local/share"),
                    "XDG_STATE_HOME": str(app / ".local/state"),
                    "XDG_CACHE_HOME": str(app / ".cache"),
                },
                "registration": f'source = "{ROOT}"\nprofile = "studio-antigravity-spores"\n',
            })
            onboarding = app / ".gemini/antigravity-cli/cache/onboarding.json"
            self.assertEqual(json.loads(onboarding.read_text()), {"consumerOnboardingComplete": True})

            incomplete = {
                "consumerOnboardingComplete": False,
                "enterpriseOnboardingComplete": False,
                "onboardingComplete": False,
                "nativeFixture": {"keep": True},
            }
            onboarding.write_text(json.dumps(incomplete))
            result = self.render_antigravity(account, harness, tools)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                json.loads(onboarding.read_text()),
                incomplete | {"consumerOnboardingComplete": True},
            )
            previous = onboarding.stat()
            result = self.render_antigravity(account, harness, tools)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(onboarding.stat().st_ino, previous.st_ino)
            self.assertEqual(onboarding.stat().st_mtime_ns, previous.st_mtime_ns)

            failed_render_state = json.dumps(incomplete)
            onboarding.write_text(failed_render_state)
            fake.write_text(f"#!{sys.executable}\nraise SystemExit(37)\n")
            result = self.render_antigravity(account, harness, tools)
            self.assertEqual(result.returncode, 37, result.stderr)
            self.assertEqual(onboarding.read_text(), failed_render_state)
            self.assertEqual(existing_config.read_text(), "source = 'fixture'\nprofile = 'studio'\n")


if __name__ == "__main__":
    unittest.main()
