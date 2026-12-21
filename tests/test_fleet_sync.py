import json
import os
from pathlib import Path
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
PROFILE = "studio-agents"
FAKE = """#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys
import time
import tomllib

name = Path(sys.argv[0]).name
row = [name, *sys.argv[1:]]
if name == "loadout":
    config = Path(os.environ["XDG_CONFIG_HOME"]) / "loadout/config.toml"
    row += [tomllib.loads(config.read_text()), *[
        os.environ[key] for key in
        ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "PI_CODING_AGENT_DIR", "XDG_CONFIG_HOME")
    ]]
with Path(os.environ["COMMAND_LOG"]).open("a") as log:
    print(json.dumps(row), file=log)
if name == os.environ.get("PAUSE_COMMAND"):
    release = Path(os.environ["RELEASE_COMMAND"])
    while not release.exists():
        time.sleep(0.01)
sys.exit(37 if os.environ.get("FAIL_COMMAND") == name else 0)
"""


class FleetSyncTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.ac = self.root / "ac"
        self.home = self.root / "personal"
        self.fleet = self.root / "fleet/harness"
        self.config = self.fleet / "config/loadout/config.toml"
        self.personal_config = self.home / ".config/loadout/config.toml"
        self.log = self.root / "calls"
        commands = self.root / "commands"
        commands.mkdir()
        (commands / "python3").symlink_to(sys.executable)

        for file in ("sync.sh", "bin/fleet-sync", "fleet/loadout_source.py", "pratfall/config.toml"):
            target = self.ac / file
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / file, target)
        for file in ("loadout", "prat", "bellhop"):
            self.fake(commands / file)
        self.fake(self.ac / "bin/fleet-codex-trust")
        self.fake(self.ac / "codex/strip_nono_block.py")
        self.alternate = self.root / 'fleet root with "quotes" and 藻'
        for source in (self.ac, self.alternate):
            source.mkdir(exist_ok=True)
            instructions = source / "loadout/instructions"
            instructions.mkdir(parents=True)
            (instructions / "fixture.md").write_text("Fixture instructions.\n")
            (source / "loadout.toml").write_text(
                '[[source]]\nname = "fixture"\npath = "loadout"\n'
                '[codex]\ninstructions = ["fixture"]\n'
            )
            (source / f"{PROFILE}.toml").write_text('extends = "default"\n')

        self.env = {
            "PATH": f"{commands}:/usr/bin:/bin",
            "HOME": str(self.home),
            "FLEET_HOME": str(self.fleet),
            "COMMAND_LOG": str(self.log),
        }

    def fake(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(FAKE)
        path.chmod(0o755)

    def invoke(self, *args, fail="", script="bin/fleet-sync"):
        self.log.unlink(missing_ok=True)
        return subprocess.run(
            [str(self.ac / script), *map(str, args)],
            cwd=self.root,
            env={**self.env, "FAIL_COMMAND": fail},
            capture_output=True,
            text=True,
            timeout=10,
        )

    def register(self, source, extras=""):
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.write_text(f'source = "{source}"\nprofile = "{PROFILE}"\n{extras}')
        return self.config.read_bytes()

    def calls(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def assert_reconciled(self, result, source, harnesses=None):
        self.assertEqual(result.returncode, 0, result.stderr)
        registration = {"source": str(source), "profile": PROFILE}
        if harnesses:
            registration["harnesses"] = harnesses
        self.assertEqual(tomllib.loads(self.config.read_text()), registration)
        self.assertEqual(
            self.calls(),
            [
                [
                    "loadout", "sync", "--global", registration,
                    str(self.fleet / "claude"), str(self.fleet / "codex"),
                    str(self.fleet / "pi/agent"), str(self.fleet / "config"),
                ],
                ["strip_nono_block.py"],
                ["prat", "--config", str(self.fleet / "config/pratfall/config.toml"), "config", "validate"],
                ["fleet-codex-trust", str(self.fleet / "codex/config.toml"), str(self.fleet.parent / "repos")],
                ["bellhop", "integration", "export", "pi", "--to", str(self.fleet / "pi/agent/extensions")],
            ],
        )
        prat = tomllib.loads((self.fleet / "config/pratfall/config.toml").read_text())
        self.assertEqual(prat["profiles"]["advisor-codex"]["native_args"][:2], ["--sandbox", "read-only"])

    def test_fresh_setup_defaults_to_ac(self):
        self.assert_reconciled(self.invoke(), self.ac)

    def test_fresh_setup_without_source_rejects_missing_legacy_profile(self):
        (self.ac / f"{PROFILE}.toml").unlink()
        result = self.invoke()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(f"{PROFILE}.toml", result.stderr)
        self.assertFalse(self.config.exists())
        self.assertEqual(self.calls(), [])

    def test_fresh_setup_selects_fleet_without_legacy_profile(self):
        (self.ac / f"{PROFILE}.toml").unlink()
        self.assert_reconciled(self.invoke("--source", self.alternate), self.alternate)

    def test_legacy_registration_is_reused_without_rewriting(self):
        before = self.register(self.ac, '# keep local registration\nharnesses = ["codex"]\n')
        self.assert_reconciled(self.invoke(), self.ac, ["codex"])
        self.assertEqual(self.config.read_bytes(), before)

    def test_select_reuse_and_roll_back(self):
        self.register(self.ac, 'harnesses = ["codex"]\n')
        self.assert_reconciled(self.invoke("--source", self.alternate.name), self.alternate, ["codex"])
        self.assert_reconciled(self.invoke(), self.alternate, ["codex"])
        legacy = self.ac / f"{PROFILE}.toml"
        profile = legacy.read_bytes()
        legacy.unlink()
        self.assert_reconciled(self.invoke(), self.alternate, ["codex"])
        legacy.write_bytes(profile)
        self.assert_reconciled(self.invoke("--source", self.ac), self.ac, ["codex"])

    def test_selected_symlink_spelling_survives_target_update(self):
        stable = self.root / "current"
        stable.symlink_to(self.ac, target_is_directory=True)
        self.assert_reconciled(self.invoke("--source", stable), stable)
        stable.unlink()
        stable.symlink_to(self.alternate, target_is_directory=True)
        self.assert_reconciled(self.invoke(), stable)

    def test_bad_source_stops_before_reconciliation(self):
        before = self.register(self.ac)
        invalid = self.alternate / f"{PROFILE}.toml"
        invalid.write_text("extends = ")
        retired = self.home / ".claude/CLAUDE.md"
        retired.parent.mkdir(parents=True)
        retired.symlink_to(self.ac / "loadout/instructions/fixture.md")
        for source in (self.root / "missing", self.alternate):
            with self.subTest(source=source):
                result = self.invoke("--source", source)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(str(invalid if source == self.alternate else source), result.stderr)
                self.assertEqual(self.config.read_bytes(), before)
                self.assertEqual(retired.readlink(), self.ac / "loadout/instructions/fixture.md")
                self.assertEqual(self.calls(), [])

    def test_invalid_registration_is_preserved_before_reconciliation(self):
        self.config.parent.mkdir(parents=True)
        retired = self.home / ".claude/CLAUDE.md"
        retired.parent.mkdir(parents=True)
        retired_target = self.ac / "loadout/instructions/fixture.md"
        retired.symlink_to(retired_target)
        source = f'source = "{self.ac}"'
        profile = f'profile = "{PROFILE}"'
        cases = (
            ("unknown key", (source, profile, "future_key = true")),
            ("source must be a non-empty string", (profile,)),
            ("source must be a non-empty string", ("source = false", profile)),
            ("must be an absolute path", ('source = "relative"', profile)),
            ("invalid source", (r'source = "/ac\u0000bad"', profile)),
            ("profile must be a non-empty string", (source, "profile = true")),
            ("profile must be a non-empty string", (source, 'profile = ""')),
            ("harnesses must be a non-empty list of strings", (source, profile, "harnesses = []")),
            ("harnesses must be a non-empty list of strings", (source, profile, 'harnesses = ["codex", 1]')),
            ("harnesses contains duplicate entries", (source, profile, 'harnesses = ["codex", "codex"]')),
            ("unknown harness(es) future", (source, profile, 'harnesses = ["future"]')),
        )
        for message, lines in cases:
            with self.subTest(registration=lines):
                before = ("# keep this registration exactly\n" + "\n".join(lines) + "\n").encode()
                self.config.write_bytes(before)
                result = self.invoke("--source", self.alternate)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(str(self.config), result.stderr)
                self.assertIn(message, result.stderr)
                self.assertEqual(self.config.read_bytes(), before)
                self.assertEqual(retired.readlink(), retired_target)
                self.assertEqual(self.calls(), [])

    def test_missing_registered_source_is_not_silently_replaced(self):
        before = self.register(self.root / "removed")
        result = self.invoke()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual(self.calls(), [])

    def test_failed_render_restores_previous_registration(self):
        before = self.register(self.ac, "# preserve these exact bytes\n")
        result = self.invoke("--source", self.alternate, fail="loadout")
        self.assertEqual(result.returncode, 37, result.stderr)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual([row[0] for row in self.calls()], ["loadout"])
        self.assertEqual(self.calls()[0][3]["source"], str(self.alternate))
        self.assert_reconciled(self.invoke(), self.ac)

    def test_failed_first_render_removes_candidate_registration(self):
        result = self.invoke(fail="loadout")
        self.assertEqual(result.returncode, 37, result.stderr)
        self.assertFalse(self.config.exists())
        self.assert_reconciled(self.invoke(), self.ac)

    def test_companion_failure_keeps_successful_selection(self):
        for command in ("prat", "fleet-codex-trust", "bellhop"):
            with self.subTest(command=command):
                self.register(self.ac)
                result = self.invoke("--source", self.alternate, fail=command)
                self.assertEqual(result.returncode, 37, result.stderr)
                self.assertEqual(
                    tomllib.loads(self.config.read_text()),
                    {"source": str(self.alternate), "profile": PROFILE},
                )
                self.assertEqual(self.calls()[-1][0], command)
                self.assert_reconciled(self.invoke(), self.alternate)

    def start_paused(self, *args, pause):
        release = self.root / "release"
        process = subprocess.Popen(
            [str(self.ac / "bin/fleet-sync"), *map(str, args)],
            cwd=self.root,
            env={**self.env, "PAUSE_COMMAND": pause, "RELEASE_COMMAND": str(release)},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(self.end_process, process)
        deadline = time.monotonic() + 5
        while not any(row[0] == pause for row in self.calls()):
            self.assertIsNone(process.poll())
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.01)
        return process, release

    def end_process(self, process):
        if process.poll() is None:
            process.terminate()
        process.communicate(timeout=10)

    def test_concurrent_switch_waits_for_current_companions(self):
        self.register(self.ac)
        first, release = self.start_paused(pause="fleet-codex-trust")
        with subprocess.Popen(
            [str(self.ac / "bin/fleet-sync"), "--source", str(self.alternate)],
            cwd=self.root,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as second:
            try:
                with self.assertRaises(subprocess.TimeoutExpired):
                    second.wait(timeout=0.25)
            finally:
                release.touch()
            _, stderr = second.communicate(timeout=10)
        self.assertEqual(second.returncode, 0, stderr)
        _, stderr = first.communicate(timeout=10)
        self.assertEqual(first.returncode, 0, stderr)
        calls = self.calls()
        self.assertEqual(calls[4][0], "bellhop")
        self.assertEqual(calls[5][0], "loadout")
        self.assertEqual(calls[5][3]["source"], str(self.alternate))

    def test_cancelled_render_restores_previous_registration(self):
        before = self.register(self.ac)
        process, _ = self.start_paused("--source", self.alternate, pause="loadout")
        self.assertEqual(tomllib.loads(self.config.read_text())["source"], str(self.alternate))
        process.terminate()
        self.assertEqual(process.wait(timeout=10), 143)
        self.assertEqual(self.config.read_bytes(), before)
        process.communicate(timeout=10)
        self.assertEqual([row[0] for row in self.calls()], ["loadout"])

    def test_hangup_waits_for_the_source_handoff(self):
        for pause, selected, expected_calls in (
            ("loadout", self.ac, ["loadout"]),
            ("prat", self.alternate, ["loadout", "strip_nono_block.py", "prat"]),
        ):
            with self.subTest(pause=pause):
                before = self.register(self.ac, "# previous registration\n")
                self.log.unlink(missing_ok=True)
                process, _ = self.start_paused("--source", self.alternate, pause=pause)
                process.send_signal(signal.SIGHUP)
                self.assertEqual(process.wait(timeout=10), 128 + signal.SIGHUP)
                if selected == self.ac:
                    self.assertEqual(self.config.read_bytes(), before)
                self.assertEqual(tomllib.loads(self.config.read_text())["source"], str(selected))
                self.assertEqual([row[0] for row in self.calls()], expected_calls)
                process.communicate(timeout=10)

    def test_hangup_during_spawn_is_forwarded_after_child_starts(self):
        sync_ac = runpy.run_path(str(ROOT / "fleet/loadout_source.py"))["sync_ac"]
        process = mock.MagicMock()
        process.pid = 123
        process.__enter__.return_value = process
        process.wait.return_value = 143

        def spawn(*args, **kwargs):
            signal.raise_signal(signal.SIGHUP)
            return process

        with mock.patch.object(subprocess, "Popen", side_effect=spawn):
            with mock.patch.object(os, "killpg") as terminate:
                process.wait.side_effect = lambda: terminate.assert_called_once_with(123, signal.SIGTERM)
                with self.assertRaises(SystemExit) as result:
                    sync_ac(self.ac, self.alternate, self.env, 42)
                self.assertEqual(result.exception.code, 128 + signal.SIGHUP)
                process.wait.assert_called_once()

    def test_env_keeps_launch_variables_and_skips_source_selection(self):
        self.config.parent.mkdir(parents=True)
        self.config.write_text("invalid registration")
        result = self.invoke("--env")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(),
            [
                f"export CLAUDE_CONFIG_DIR={self.fleet}/claude",
                f"export CODEX_HOME={self.fleet}/codex",
                f"export PI_CODING_AGENT_DIR={self.fleet}/pi/agent",
                f"export GIT_CONFIG_GLOBAL={self.ac}/fleet/gitconfig",
                "unset SSH_AUTH_SOCK",
            ],
        )
        self.assertEqual(self.config.read_text(), "invalid registration")
        self.assertEqual(self.calls(), [])

    def test_fleet_registration_cannot_redirect_into_personal_config(self):
        self.personal_config.parent.mkdir(parents=True)
        self.personal_config.write_text("personal registration")
        self.config.parent.mkdir(parents=True)
        self.config.symlink_to(self.personal_config)
        result = self.invoke("--source", self.alternate)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("must stay in the fleet config directory", result.stderr)
        self.assertEqual(self.personal_config.read_text(), "personal registration")
        self.assertEqual(self.calls(), [])

    def test_legacy_explicit_sync_still_persists_ac(self):
        self.personal_config.parent.mkdir(parents=True)
        self.personal_config.write_text('source = "/old-ac"\nprofile = "studio-agents"\n')
        (self.ac / "studio.toml").touch()
        env = {**self.env, "XDG_CONFIG_HOME": str(self.personal_config.parents[1])}
        env.update({key: str(self.home) for key in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "PI_CODING_AGENT_DIR")})
        result = subprocess.run(
            [str(self.ac / "sync.sh"), "--profile", "studio"],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(tomllib.loads(self.personal_config.read_text()), {"source": str(self.ac), "profile": "studio"})
        self.assertEqual([row[0] for row in self.calls()], ["loadout", "strip_nono_block.py", "prat"])


if __name__ == "__main__":
    unittest.main()
