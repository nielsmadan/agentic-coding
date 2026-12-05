import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

WRAPPERS = Path(__file__).resolve().parents[1] / "fleet" / "smoke"
SESSION = "89b8e20a-aa39-490a-b852-c10829cffa09"
MESSAGE = "[bellhop test from operator] hello; $(touch ignored)"
SOCKET = "unix:///tmp/bellhop-test/example.sock"


class FleetSmokeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.home = self.root / "model home"
        self.home.mkdir()
        self.prompt = self.root / "system prompt.md"
        self.prompt.write_text(
            'First line\nQuote: "second"; slash: \\\\; Unicode: 🐈\n'
        )
        self.env = {
            "HOME": str(self.root),
            "PATH": f"{self.bin}:{os.defpath}",
            "CLAUDE_CONFIG_DIR": str(self.home),
            "PI_CODING_AGENT_DIR": str(self.home),
            "CODEX_HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.root / "config"),
            "CLAUDE_CODE_OAUTH_TOKEN": "fixture-oauth",
            "ANTHROPIC_API_KEY": "unused-fixture-api-key",
            "GH_TOKEN": "test-canary",
            "SSH_AUTH_SOCK": "/test/forwarded-agent",
        }
        self.workspace = self.root / "empty work"
        self.workspace.mkdir()
        self.assets = self.root / "config/enki-smoke"
        self.assets.mkdir(parents=True)
        for name in ("hello.json", "hooks.json"):
            (self.assets / name).write_text("{}")
        self.relay = self.root / "relay.json"
        self.relay.write_text(
            json.dumps(
                {"mcpServers": {"bellhop": {"command": "bellhop", "args": ["_relay"]}}}
            )
        )
        for name in ("pi", "claude", "codex"):
            binary = self.bin / name
            binary.write_text(
                f"#!{sys.executable}\n"
                + """
import json, os, sys
keys = ("CLAUDE_CONFIG_DIR", "PI_CODING_AGENT_DIR", "CODEX_HOME", "GH_TOKEN", "SSH_AUTH_SOCK", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")
print(json.dumps({"argv": sys.argv[1:], "pid": os.getpid(), "keys": sorted(k for k in keys if k in os.environ)}))
"""
            )
            binary.chmod(0o755)

    def launch(self, name, *tail, env=None):
        return subprocess.Popen(
            [WRAPPERS / f"fleet-{name}", "provider/model", "high", self.prompt, *tail],
            env=self.env if env is None else env,
            cwd=self.workspace,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def capture(self, name, *tail):
        with self.launch(name, *tail) as process:
            stdout, stderr = process.communicate(timeout=5)
            self.assertEqual(process.returncode, 0, stderr)
            result = json.loads(stdout)
            self.assertEqual(result["pid"], process.pid)
            return result

    def test_claude_passes_the_relay_and_one_literal_message(self):
        tail = [
            "--session-id",
            SESSION,
            "--mcp-config",
            str(self.root / "relay.json"),
            "--",
            MESSAGE,
        ]
        result = self.capture("claude", *tail)
        self.assertEqual(
            result["argv"],
            [
                "--permission-mode",
                "manual",
                "--setting-sources",
                "local",
                "--strict-mcp-config",
                "--disable-slash-commands",
                "--tools",
                "",
                "--allowedTools=mcp__smoke__ready,mcp__smoke__hello",
                "--settings",
                str(self.assets / "hooks.json"),
                "--model",
                "provider/model",
                "--effort",
                "high",
                "--append-system-prompt-file",
                str(self.prompt),
                *tail[:4],
                str(self.assets / "hello.json"),
                *tail[4:],
            ],
        )
        self.assertEqual(
            result["keys"], ["CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR"]
        )

    def test_claude_fleet_home_supplies_its_own_hooks_and_permission_mode(self):
        (self.assets / "fleet.json").write_text(
            json.dumps({"home": str(self.home), "xdg": {}})
        )
        (self.assets / "hooks.json").unlink()
        tail = ["--session-id", SESSION, "--mcp-config", str(self.relay), "--", MESSAGE]
        result = self.capture("claude", *tail)
        self.assertEqual(
            result["argv"],
            [
                "--setting-sources",
                "user",
                "--strict-mcp-config",
                "--disable-slash-commands",
                "--tools",
                "",
                "--allowedTools=mcp__smoke__ready,mcp__smoke__hello",
                "--model",
                "provider/model",
                "--effort",
                "high",
                "--append-system-prompt-file",
                str(self.prompt),
                "--session-id",
                SESSION,
                "--mcp-config",
                str(self.assets / "hello.json"),
                "--",
                MESSAGE,
            ],
        )
        self.assertEqual(
            result["keys"], ["CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR"]
        )

    def test_claude_rejects_additional_servers_in_the_relay_file(self):
        self.relay.write_text(
            json.dumps({"mcpServers": {"unrelated": {"command": "other-program"}}})
        )
        with self.launch(
            "claude", "--session-id", SESSION, "--mcp-config", str(self.relay)
        ) as process:
            stdout, stderr = process.communicate(timeout=5)
            self.assertNotEqual(process.returncode, 0)
            self.assertEqual(stdout, "")
            self.assertIn("unexpected bellhop relay configuration", stderr)

    def test_pi_loads_the_two_smoke_extensions_and_forwards_the_session(self):
        extensions = self.home / "extensions"
        extensions.mkdir()
        paths = [extensions / name for name in ("bellhop.ts", "hooklinesinker-pi.ts")]
        for path in paths:
            path.touch()
        tail = ["--session-id", SESSION, MESSAGE]
        result = self.capture("pi", *tail)
        self.assertEqual(
            result["argv"],
            [
                "--no-tools",
                "--no-mcp",
                "--no-extensions",
                "-e",
                str(paths[0]),
                "-e",
                str(paths[1]),
                "--model",
                "provider/model",
                "--thinking",
                "high",
                "--append-system-prompt",
                str(self.prompt),
                *tail,
            ],
        )
        self.assertEqual(result["keys"], ["PI_CODING_AGENT_DIR"])

    def test_codex_server_owns_the_prompt_and_ui_only_connects(self):
        tail = ["app-server", "--listen", SOCKET]
        result = self.capture("codex", *tail)
        self.assertEqual(result["keys"], ["CODEX_HOME"])
        args = result["argv"]
        self.assertEqual(args[-3:], tail)
        self.assertEqual(args[:-3:2], ["-c"] * 6)
        settings = tomllib.loads("\n".join(args[1:-3:2]))
        self.assertEqual(
            settings,
            {
                "model": "provider/model",
                "model_reasoning_effort": "high",
                "developer_instructions": self.prompt.read_text(),
                "sandbox_mode": "read-only",
                "approval_policy": "never",
                "features": {"shell_tool": False},
            },
        )
        ui = ["--remote", SOCKET, MESSAGE]
        self.assertEqual(self.capture("codex", *ui)["argv"], ui)

    def test_configuration_errors_stop_before_the_harness_starts(self):
        for name, env, tail, message in [
            (
                "pi",
                self.env,
                ["--session-id", SESSION],
                "missing smoke-home integration",
            ),
            (
                "codex",
                self.env,
                ["app-server", "--listen", "ws://localhost:1111"],
                "unix:///path",
            ),
            (
                "codex",
                {**self.env, "BELLHOP_RUNTIME_DIR": str(self.root / "private")},
                ["--remote", SOCKET, MESSAGE],
                "outside the configured",
            ),
            (
                "codex",
                self.env,
                ["app-server", "--listen", "unix:///tmp/private/../elsewhere.sock"],
                "traversal",
            ),
            ("pi", self.env, ["--session-id", SESSION, "@outside.md"], "Pi session ID"),
            (
                "claude",
                {**self.env, "CLAUDE_CODE_OAUTH_TOKEN": ""},
                ["--session-id", SESSION, "--mcp-config", str(self.relay)],
                "missing fleet CLAUDE_CODE_OAUTH_TOKEN",
            ),
            ("claude", self.env, ["--tools", "Bash"], "expected a Claude session ID"),
            ("claude", {**self.env, "CLAUDE_CONFIG_DIR": ""}, [], "CLAUDE_CONFIG_DIR"),
        ]:
            with (
                self.subTest(name=name, message=message),
                self.launch(name, *tail, env=env) as process,
            ):
                stdout, stderr = process.communicate(timeout=5)
                self.assertNotEqual(process.returncode, 0)
                self.assertEqual(stdout, "")
                self.assertIn(message, stderr)
