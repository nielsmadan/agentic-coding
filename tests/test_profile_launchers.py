import os
import sys
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ProfileLaunchersTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.config = Path(self.temporary.name) / "loadout" / "config.toml"
        self.config.parent.mkdir()
        self.config.write_text('profile = "unsandboxed"\n')
        self.environment = dict(os.environ, XDG_CONFIG_HOME=self.temporary.name)
        for key in ("AGENT_FORCE_SANDBOX", "AGENT_REQUIRE_SANDBOX"):
            self.environment.pop(key, None)

    def run_shell(self, body):
        return subprocess.run(
            ["zsh", "-f", "-c", body],
            cwd=ROOT,
            env=self.environment,
            text=True,
            capture_output=True,
        )

    def isolate_path(self, *tools):
        bin_dir = Path(self.temporary.name) / "bin"
        bin_dir.mkdir()
        (bin_dir / "python3").symlink_to(sys.executable)
        for tool in tools:
            (bin_dir / tool).write_text("#!/bin/sh\n")
            (bin_dir / tool).chmod(0o755)
        self.environment["PATH"] = f"{bin_dir}:/usr/bin:/bin"

    def run_codex(self, launcher):
        return self.run_shell(f'''
source .airc.d/05-sandbox.zsh
source .airc.d/06-iterm-agent.zsh
source .airc.d/codex.zsh
_agent_raw_dir() {{ return 1; }}
sops-exec() {{ printf '%s\\n' "$@"; }}
{launcher} resume 'two words'
''')

    def test_codex_launchers_run_under_bellhop_when_installed(self):
        self.isolate_path("bellhop")
        command = ["bellhop", "codex", "--dangerously-bypass-hook-trust"]
        expected = {
            "codex": [*command, "resume", "two words"],
            "codex-raw": [*command, "-s", "danger-full-access", "resume", "two words"],
        }
        for launcher, argv in expected.items():
            with self.subTest(launcher=launcher):
                result = self.run_codex(launcher)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), argv)

    def test_codex_launchers_keep_their_own_server_without_bellhop(self):
        self.isolate_path()
        command = ["codex", "--no-daemon", "--dangerously-bypass-hook-trust"]
        expected = {
            "codex": [*command, "resume", "two words"],
            "codex-raw": [*command, "-s", "danger-full-access", "resume", "two words"],
        }
        for launcher, argv in expected.items():
            with self.subTest(launcher=launcher):
                result = self.run_codex(launcher)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), argv)

    def test_launchers_keep_arguments_without_nono(self):
        self.isolate_path()
        standalone = {
            "codex": ["--no-daemon", "--dangerously-bypass-hook-trust"],
            "opencode": ["--standalone"],
        }
        for agent in ("claude", "codex", "opencode", "pi"):
            with self.subTest(agent=agent):
                result = self.run_shell(f'''
source .airc.d/05-sandbox.zsh
source .airc.d/06-iterm-agent.zsh
source .airc.d/{agent}.zsh
_agent_raw_dir() {{ return 1; }}
sops-exec() {{ printf '%s\\n' "$@"; }}
{agent} --version 'two words'
''')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(),
                                 [agent, *standalone.get(agent, []), "--version", "two words"])

    def test_claude_launchers_pass_the_bellhop_relay_when_configured(self):
        relay = Path(self.temporary.name) / "bellhop" / "bellhop-mcp.json"
        relay.parent.mkdir()
        relay.write_text("{}")
        for launcher in ("claude", "claude-raw"):
            with self.subTest(launcher=launcher):
                result = self.run_shell(f'''
source .airc.d/05-sandbox.zsh
source .airc.d/06-iterm-agent.zsh
source .airc.d/claude.zsh
_agent_raw_dir() {{ return 1; }}
sops-exec() {{ printf '%s\\n' "$@"; }}
{launcher} mcp list
''')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(),
                                 ["claude", f"--mcp-config={relay}", "mcp", "list"])

    def test_sandboxed_claude_passes_the_bellhop_relay(self):
        relay = Path(self.temporary.name) / "bellhop" / "bellhop-mcp.json"
        relay.parent.mkdir()
        relay.write_text("{}")
        self.config.write_text('profile = "default"\n')
        result = self.run_shell('''
source .airc.d/05-sandbox.zsh
source .airc.d/06-iterm-agent.zsh
source .airc.d/claude.zsh
_agent_raw_dir() { return 1; }
_agent_sandboxed() { shift; printf '%s\\n' "$@"; }
claude mcp list
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(),
                         ["claude", f"--mcp-config={relay}", "mcp", "list"])

    def run_agy(self, launcher, prelude=""):
        return self.run_shell(f'''
source .airc.d/05-sandbox.zsh
source .airc.d/antigravity.zsh
_agent_raw_dir() {{ return 1; }}
sops-exec() {{ printf '%s\\n' "$@"; }}
_agent_sandboxed() {{ printf '%s\\n' "$@"; }}
{prelude}
{launcher} --version
''')

    def test_sandboxed_agy_drops_its_terminal_sandbox_and_shared_server(self):
        self.config.write_text('profile = "default"\n')
        self.isolate_path("nono")
        self.environment["HOME"] = self.temporary.name
        profile = Path(self.temporary.name) / ".config" / "nono" / "profiles" / "antigravity-local.json"
        profile.parent.mkdir(parents=True)
        profile.write_text("{}")
        result = self.run_agy("agy")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "antigravity-local", "agy", "--no-server",
            "--settings", '{"enableTerminalSandbox":false}', "--version",
        ])

    def test_agy_keeps_its_terminal_sandbox_without_nono(self):
        self.config.write_text('profile = "default"\n')
        self.isolate_path()
        result = self.run_agy("agy")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["antigravity-local", "agy", "--version"])

    def test_raw_agy_keeps_its_terminal_sandbox(self):
        for launcher, prelude in (("agy-raw", ""), ("agy", ""), ("agy", "_agent_unsandboxed_profile() { return 1; }; _agent_raw_dir() { return 0; }")):
            with self.subTest(launcher=launcher, prelude=prelude):
                result = self.run_agy(launcher, prelude)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), ["agy", "--version"])

    def test_agy_inside_the_sandbox_runs_directly(self):
        self.isolate_path()
        bin_dir = Path(self.temporary.name) / "bin"
        (bin_dir / "agy").write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
        (bin_dir / "agy").chmod(0o755)
        self.environment["AGENT_SANDBOX"] = "1"
        result = self.run_agy("agy")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "--no-server", "--settings", '{"enableTerminalSandbox":false}', "--version",
        ])

    def test_profile_switch_is_read_on_each_call(self):
        result = self.run_shell('''
source .airc.d/05-sandbox.zsh
_agent_unsandboxed_profile
printf '%s\\n' "$?"
printf 'profile = "autonomous"\\n' > "$XDG_CONFIG_HOME/loadout/config.toml"
_agent_unsandboxed_profile
printf '%s\\n' "$?"
''')
        self.assertEqual(result.stdout.splitlines(), ["0", "1"])

    def test_studio_launches_without_nono(self):
        self.config.write_text('profile = "studio"\n')
        result = self.run_shell("source .airc.d/05-sandbox.zsh; _agent_unsandboxed_profile")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_agent_device_runs_with_a_disabled_nono_shim(self):
        self.environment.pop("AGENT_SANDBOX", None)
        self.isolate_path("nono", "agent-device-daemon", "agent-device")
        bin_dir = Path(self.temporary.name) / "bin"
        (bin_dir / "nono").write_text("#!/bin/sh\nexit 1\n")
        (bin_dir / "agent-device-daemon").write_text("#!/bin/sh\nexec nono\n")
        (bin_dir / "agent-device").write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
        for profile in ("studio", "unsandboxed"):
            with self.subTest(profile=profile):
                self.config.write_text(f'profile = "{profile}"\n')
                result = self.run_shell('''
source .airc.d/05-sandbox.zsh
source .airc.d/agent-device.zsh
agent-device session list 'two words'
''')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), ["session", "list", "two words"])

    def test_explicit_sandbox_requirements_take_precedence(self):
        for key in ("AGENT_FORCE_SANDBOX", "AGENT_REQUIRE_SANDBOX"):
            with self.subTest(key=key):
                self.environment[key] = "1"
                result = self.run_shell("source .airc.d/05-sandbox.zsh; _agent_unsandboxed_profile")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.environment.pop(key)


class SyncSetupProfileTest(unittest.TestCase):
    def select_setup_profile(self, profile, studio_harnesses=""):
        return subprocess.run(
            ["bash", "-ec", """
eval "$(sed -n '/^select_setup_profile()/,/^}/p' "$SCRIPT_DIR/sync.sh")"
select_setup_profile "$1"
""", "test", profile],
            env={"PATH": os.defpath, "SCRIPT_DIR": str(ROOT), "AC_SYNC_STUDIO_HARNESSES": studio_harnesses},
            text=True,
            capture_output=True,
            timeout=5,
        )

    def test_selects_setup_for_registered_ac_profiles(self):
        for profile in ("default", "autonomous", "unsandboxed", "studio"):
            with self.subTest(profile=profile):
                result = self.select_setup_profile(profile)
                self.assertEqual((result.returncode, result.stdout), (0, f"{profile}\n"), result.stderr)

    def test_selects_studio_setup_for_a_separate_registration(self):
        result = self.select_setup_profile("secondary", studio_harnesses="1")
        self.assertEqual((result.returncode, result.stdout), (0, "studio\n"), result.stderr)

    def test_requires_setup_selection_for_an_external_profile(self):
        result = self.select_setup_profile("secondary")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Select Studio harness setup explicitly.", result.stderr)


class SopsExecTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        base = Path(self.temporary.name)
        self.store = base / "secrets.yaml"
        self.key = base / "keys.txt"
        fake_bin = base / "bin"
        fake_bin.mkdir()
        sops = fake_bin / "sops"
        sops.write_text('#!/bin/sh\n[ "$1" = exec-env ] || exit 15\necho "$2" > "$SOPS_OPENED"\nshift 2\nexec sh -c "$1"\n')
        sops.chmod(0o755)
        self.environment = dict(
            os.environ,
            PATH=f"{fake_bin}:{os.environ['PATH']}",
            HOME=str(base),
            SOPS_OPENED=str(base / "opened"),
            SOPS_SECRETS=str(self.store),
            SOPS_AGE_KEY_FILE=str(self.key),
            AGENT_REQUIRE_SECRETS="1",
        )

    def run_sops_exec(self, *argv):
        return subprocess.run(
            [str(ROOT / "bin" / "sops-exec"), *argv],
            env=self.environment,
            text=True,
            capture_output=True,
        )

    def test_required_secrets_refuse_without_a_store(self):
        result = self.run_sops_exec("echo", "ran")
        self.assertEqual(result.returncode, 78)
        self.assertIn("refusing to run 'echo' without secrets", result.stderr)

    def test_opens_the_named_store_with_the_default_age_key(self):
        default = Path(self.environment["HOME"]) / ".config/sops"
        (default / "age").mkdir(parents=True)
        for path in (self.store, default / "secrets.yaml", default / "age/keys.txt"):
            path.write_text("")
        del self.environment["SOPS_AGE_KEY_FILE"]
        result = self.run_sops_exec("echo", "ran")
        self.assertEqual((result.returncode, result.stdout), (0, "ran\n"), result.stderr)
        self.assertEqual(Path(self.environment["SOPS_OPENED"]).read_text().strip(), str(self.store))

    def test_requirement_is_not_inherited_by_the_child(self):
        self.store.write_text("")
        self.key.write_text("")
        result = self.run_sops_exec("env")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"SOPS_SECRETS={self.store}", result.stdout.splitlines())
        names = {line.split("=", 1)[0] for line in result.stdout.splitlines()}
        self.assertNotIn("AGENT_REQUIRE_SECRETS", names)

    def test_nested_call_without_a_store_runs_the_command(self):
        self.store.write_text("")
        self.key.write_text("")
        nested = f'SOPS_SECRETS=/nonexistent {ROOT / "bin" / "sops-exec"} echo nested-ran'
        result = self.run_sops_exec("sh", "-c", nested)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "nested-ran\n")


if __name__ == "__main__":
    unittest.main()
