import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SESSION = "fc0813c6-0581-4add-a42b-2841da123f04"
MESSAGE = "[bellhop test] one literal argument; $(false)"
FLEET = {
    "GH_TOKEN": "fixture-dev",
    "GH_TOKEN_QUANTUMCRAFTIO": "fixture-org-dev",
    "GH_TOKEN_REVIEW": "fixture-review",
    "GH_TOKEN_REVIEW_QUANTUMCRAFTIO": "fixture-org-review",
    "CLAUDE_CODE_OAUTH_TOKEN": "fixture-fleet-oauth",
}
GITHUB = {k: v for k, v in FLEET.items() if k.startswith("GH_")}
ADVISORS = {
    "OPENROUTER_API_KEY": "fixture-fleet-openrouter",
    "AI_GATEWAY_API_KEY": "fixture-fleet-gateway",
    "FACTORY_API_KEY": "fixture-fleet-factory",
}
LAYOUT = {"claude": "claude", "codex": "codex", "pi": "pi/agent"}
HOME_KEY = {
    "claude": "CLAUDE_CONFIG_DIR",
    "codex": "CODEX_HOME",
    "pi": "PI_CODING_AGENT_DIR",
}
WATCHED = (
    *FLEET,
    *ADVISORS,
    "SSH_AUTH_SOCK",
    "STUDIO_CANARY",
    "ANTHROPIC_API_KEY",
    "GH_AS",
    "JINA_API_KEY",
    "SOPS_SECRETS",
    "SOPS_AGE_KEY_FILE",
    "GIT_CONFIG_GLOBAL",
    "AC_DIR",
    "CLAUDE_CONFIG_DIR",
    "CODEX_HOME",
    "PI_CODING_AGENT_DIR",
)
INIT = (
    "import os,runpy,sys; from pathlib import Path; "
    'runpy.run_path(sys.argv[1])["main"](sys.argv[2:],os.environ,Path(os.environ["HOME"]))'
)


class FleetLaunchTest(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.home = Path(temp).resolve()
        self.bins = self.home / "bin"
        self.bins.mkdir()
        self.harness_root = self.home / "fleet/harness"
        self.harness_homes = {h: self.harness_root / rel for h, rel in LAYOUT.items()}
        for home in self.harness_homes.values():
            home.mkdir(parents=True)
        store = self.home / "fleet/secrets.yaml"
        store.touch(mode=0o600)
        studio = self.home / ".config/sops/secrets.yaml"
        studio.parent.mkdir(parents=True)
        studio.touch(mode=0o600)
        (self.home / ".config/sops/age").mkdir()
        (self.home / ".config/sops/age/keys.txt").touch()
        config = self.home / "fleet/launcher.toml"
        self.slimemold = self.home / "slimemold-env"
        self.pi_adapter = (
            self.slimemold / "lib/python3.14/site-packages/slimemold/adapters/pi.ts"
        )
        self.pi_adapter.parent.mkdir(parents=True)
        self.pi_adapter.write_text("// adapter")
        (self.slimemold / "bin").mkdir()
        config.write_text(
            'sops_file = "~/fleet/secrets.yaml"\nslimemold_env = "~/slimemold-env"\n'
        )
        config.chmod(0o600)
        self.prompt = self.home / "prompt file.md"
        self.prompt.write_text('Layered "prompt"\nline two 🐈\n')
        self.relay = self.home / "relay.json"
        self.relay.write_text("{}")
        self.write_sops(FLEET)
        for name in ("claude", "codex", "pi", "python"):
            self.executable(
                name,
                f"""import json, os, sys
print(json.dumps({{"argv": sys.argv[1:], "env": {{k: os.environ[k] for k in {WATCHED!r} if k in os.environ}}, "lookup": os.environ["PATH"].split(os.pathsep)}}))
""",
            )

    def executable(self, name, body):
        path = (self.slimemold / "bin" if name == "python" else self.bins) / name
        path.write_text(f"#!{sys.executable}\n{body}")
        path.chmod(0o700)

    def write_sops(self, values):
        self.executable(
            "sops",
            f"""import os, shlex, sys
from pathlib import Path
if sys.argv[1:3] != ["exec-env", str(Path.home() / "fleet/secrets.yaml")]: sys.exit(15)
if any(k in os.environ for k in ("GH_TOKEN", "STUDIO_CANARY", "SSH_AUTH_SOCK", "GH_AS")): sys.exit(16)
cmd = shlex.split(sys.argv[3])
os.execve(cmd[0], cmd, {{**os.environ, **{values!r}, "PATH": os.environ["PATH"] + os.pathsep + "."}})
""",
        )

    def run_launcher(self, harness, *args, direct=False, home=None):
        env = {
            "HOME": str(self.home),
            "PATH": f".:{self.bins}::{os.defpath}",
            HOME_KEY[harness]: str(home or self.harness_homes[harness]),
            "SOPS_SECRETS": str(self.home / ".config/sops/secrets.yaml"),
            "STUDIO_CANARY": "fixture",
            "GH_TOKEN": "fixture-studio",
            "GH_AS": "review",
            "ANTHROPIC_API_KEY": "fixture-studio-api-key",
            "JINA_API_KEY": "fixture-studio-jina",
            "OPENROUTER_API_KEY": "fixture-studio-openrouter",
            "CLAUDE_CODE_OAUTH_TOKEN": "fixture-personal",
            "SSH_AUTH_SOCK": "/fixture/sock",
            "BELLHOP_RUNTIME_DIR": "/tmp/bellhop-test",
        }
        program = (
            ["launch", "--fleet-injected", harness] if direct else [f"fleet-{harness}"]
        )
        return subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-c",
                INIT,
                str(ROOT / "fleet/launch"),
                *program,
                *args,
            ],
            cwd=self.home,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def launch(self, harness, *args):
        p = self.run_launcher(harness, *args)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def fleet_env(self, credentials):
        return {
            **credentials,
            **{HOME_KEY[h]: str(home) for h, home in self.harness_homes.items()},
            "SOPS_SECRETS": str(self.home / "fleet/secrets.yaml"),
            "GIT_CONFIG_GLOBAL": str(ROOT / "fleet/gitconfig"),
            "AC_DIR": str(ROOT),
        }

    def test_claude_gets_fleet_credentials_prompt_and_bellhop_tail(self):
        result = self.launch(
            "claude",
            "claude-model",
            "high",
            str(self.prompt),
            "--session-id",
            SESSION,
            "--mcp-config",
            str(self.relay),
            "--",
            MESSAGE,
        )
        self.assertEqual(
            result["argv"],
            [
                "-I",
                "-m",
                "slimemold.claude_host",
                "--model",
                "claude-model",
                "--effort",
                "high",
                "--append-system-prompt-file",
                str(self.prompt),
                "--session-id",
                SESSION,
                "--mcp-config",
                str(self.relay),
                "--",
                MESSAGE,
            ],
        )
        self.assertEqual(result["env"], self.fleet_env(FLEET))
        self.assertEqual(result["lookup"][:2], [str(ROOT / "bin"), str(self.bins)])

    def test_codex_server_gets_github_credentials_and_developer_instructions(self):
        socket = "unix:///tmp/bellhop-test/brigid.sock"
        result = self.launch(
            "codex",
            "gpt-model",
            "high",
            str(self.prompt),
            "app-server",
            "--listen",
            socket,
        )
        self.assertEqual(
            result["argv"],
            [
                "-I",
                "-m",
                "slimemold.codex_host",
                "-c",
                "developer_instructions="
                + json.dumps(self.prompt.read_text(), ensure_ascii=False),
                "-c",
                'model="gpt-model"',
                "-c",
                'model_reasoning_effort="high"',
                "app-server",
                "--listen",
                socket,
            ],
        )
        self.assertEqual(result["env"], self.fleet_env(FLEET))

    def test_codex_ui_connects_without_credentials(self):
        socket = "unix:///tmp/bellhop-test/brigid.sock"
        result = self.launch(
            "codex", "gpt-model", "high", str(self.prompt), "--remote", socket, MESSAGE
        )
        self.assertEqual(
            result["argv"], ["-I", "-m", "slimemold.codex_host", "--remote", socket, MESSAGE]
        )
        self.assertEqual(result["env"], self.fleet_env({}))

    def test_pi_gets_fleet_credentials_and_prompt_file(self):
        result = self.launch(
            "pi",
            "openai/gpt-model",
            "max",
            str(self.prompt),
            "--session-id",
            SESSION,
            MESSAGE,
        )
        self.assertEqual(
            result["argv"],
            [
                "-e",
                str(self.pi_adapter),
                "--model",
                "openai/gpt-model",
                "--thinking",
                "max",
                "--append-system-prompt",
                str(self.prompt),
                "--session-id",
                SESSION,
                MESSAGE,
            ],
        )
        self.assertEqual(result["env"], self.fleet_env(FLEET))

    def test_refuses_pi_without_the_slimemold_exit_adapter(self):
        self.pi_adapter.unlink()
        p = self.run_launcher(
            "pi", "openai/gpt-model", "max", str(self.prompt), "--session-id", SESSION
        )
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("expected one Slime Mold Pi adapter", p.stderr)

    def test_refuses_an_unknown_launcher_setting(self):
        config = self.home / "fleet/launcher.toml"
        config.write_text('sops_file = "~/fleet/secrets.yaml"\nshell = "/bin/sh"\n')
        p = self.run_launcher(
            "pi", "openai/gpt-model", "max", str(self.prompt), "--session-id", SESSION
        )
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("at most slimemold_env", p.stderr)

    def test_passes_the_fleet_jina_key_when_the_store_has_one(self):
        self.write_sops({**FLEET, "JINA_API_KEY": "fixture-fleet-jina"})
        result = self.launch(
            "pi", "openai/gpt-model", "max", str(self.prompt), "--session-id", SESSION
        )
        self.assertEqual(
            result["env"],
            self.fleet_env({**FLEET, "JINA_API_KEY": "fixture-fleet-jina"}),
        )

    def test_passes_the_fleet_advisor_keys_when_the_store_has_them(self):
        self.write_sops({**FLEET, **ADVISORS})
        result = self.launch(
            "pi", "openai/gpt-model", "max", str(self.prompt), "--session-id", SESSION
        )
        self.assertEqual(result["env"], self.fleet_env({**FLEET, **ADVISORS}))

    def test_codex_and_pi_start_without_the_claude_token(self):
        self.write_sops(GITHUB)
        result = self.launch(
            "pi", "openai/gpt-model", "max", str(self.prompt), "--session-id", SESSION
        )
        self.assertEqual(result["env"], self.fleet_env(GITHUB))

    def test_refuses_a_harness_home_outside_the_fleet_layout(self):
        p = self.run_launcher(
            "pi",
            "openai/gpt-model",
            "max",
            str(self.prompt),
            "--session-id",
            SESSION,
            home=self.harness_root / "codex",
        )
        self.assertEqual(p.returncode, 1)
        self.assertIn("PI_CODING_AGENT_DIR must end in pi/agent", p.stderr)
        self.assertEqual(p.stdout, "")

    def test_fails_naming_keys_missing_from_the_fleet_store(self):
        self.write_sops({k: v for k, v in FLEET.items() if k != "GH_TOKEN_REVIEW"})
        p = self.run_launcher(
            "pi", "openai/gpt-model", "max", str(self.prompt), "--session-id", SESSION
        )
        self.assertEqual(p.returncode, 1)
        self.assertIn("fleet store lacks GH_TOKEN_REVIEW", p.stderr)
        self.assertEqual(p.stdout, "")

    def test_claude_requires_the_fleet_provider_token(self):
        self.write_sops(GITHUB)
        p = self.run_launcher(
            "claude",
            "claude-model",
            "high",
            str(self.prompt),
            "--session-id",
            SESSION,
            "--mcp-config",
            str(self.relay),
        )
        self.assertEqual(p.returncode, 1)
        self.assertIn("fleet store lacks CLAUDE_CODE_OAUTH_TOKEN", p.stderr)

    def test_refuses_to_start_the_inner_stage_without_injection(self):
        p = self.run_launcher(
            "pi",
            "openai/gpt-model",
            "max",
            str(self.prompt),
            "--session-id",
            SESSION,
            direct=True,
        )
        self.assertEqual(p.returncode, 1)
        self.assertIn("not injected from the configured fleet store", p.stderr)
        self.assertEqual(p.stdout, "")


if __name__ == "__main__":
    unittest.main()
