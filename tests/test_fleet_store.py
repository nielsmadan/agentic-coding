import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = runpy.run_path(str(ROOT / "fleet/launcher_config.py"))


class FleetStoreTest(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.home = Path(temp).resolve()
        self.store = self.home / "fleet/dedicated file.yaml"
        self.studio = self.home / ".config/sops/secrets.yaml"
        self.config = self.home / "fleet/launcher.toml"
        for p in (self.store, self.studio):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.touch(mode=0o600)

    def select(self, path):
        self.config.write_text(f"sops_file = {json.dumps(str(path))}\n")
        self.config.chmod(0o600)

    def test_config_can_be_checked_before_provisioning_the_encrypted_file(self):
        self.select("~/fleet/secrets.yaml")
        self.assertEqual(
            CONFIG["store_path_from_config"](self.home),
            self.home / "fleet/secrets.yaml",
        )
        with self.assertRaises(FileNotFoundError):
            CONFIG["configured_store"](self.home)

    def test_rejects_malformed_toml_without_echoing_its_contents(self):
        self.config.write_text('sops_file = "fixture-unterminated')
        with self.assertRaises(ValueError) as failed:
            CONFIG["store_path_from_config"](self.home)
        self.assertEqual(str(failed.exception), "invalid TOML in fleet/launcher.toml")

    def test_requires_an_explicit_existing_store(self):
        with self.assertRaises(FileNotFoundError):
            CONFIG["configured_store"](self.home, str(self.studio))
        self.select("~/fleet/nonexistent.yaml")
        with self.assertRaises(FileNotFoundError):
            CONFIG["configured_store"](self.home)
        self.select("~/fleet/dedicated file.yaml")
        self.assertEqual(
            CONFIG["configured_store"](self.home, str(self.studio)), self.store
        )

    def test_rejects_default_store_inherited_store_and_aliases(self):
        custom = self.home / "operator.enc.yaml"
        custom.touch()
        hard = self.home / "fleet/hard.yaml"
        hard.hardlink_to(self.studio)
        link = self.home / "fleet/link.yaml"
        link.symlink_to(custom)
        for path in (self.studio, custom, hard, link):
            self.select(path)
            with self.subTest(path=path), self.assertRaises(ValueError):
                CONFIG["configured_store"](self.home, str(custom))

    def test_fails_closed_on_unsafe_config(self):
        self.select(self.store)
        self.config.chmod(0o666)
        with self.assertRaisesRegex(ValueError, "user-owned"):
            CONFIG["configured_store"](self.home)
        self.select("relative.yaml")
        with self.assertRaisesRegex(ValueError, "absolute"):
            CONFIG["configured_store"](self.home)
        self.config.write_text('sops_files = "typo"\n')
        with self.assertRaisesRegex(ValueError, "must contain sops_file"):
            CONFIG["configured_store"](self.home)

    def test_only_the_fleet_provider_reaches_smoke_claude(self):
        self.select("~/fleet/dedicated file.yaml")
        age = self.home / ".config/sops/age/keys.txt"
        age.parent.mkdir(parents=True)
        age.touch()
        bins = self.home / "bin"
        bins.mkdir()
        fake = bins / "sops"
        fake.write_text(
            f"#!{sys.executable}\n"
            + """import os, shlex, sys
from pathlib import Path
expected = Path.home() / "fleet/dedicated file.yaml"
if sys.argv[1:3] != ["exec-env", str(expected)]: sys.exit(15)
fleet = {"GH_TOKEN":"fixture-dev", "GH_TOKEN_QUANTUMCRAFTIO":"fixture-org-dev", "GH_TOKEN_REVIEW":"fixture-review", "GH_TOKEN_REVIEW_QUANTUMCRAFTIO":"fixture-org-review", "CLAUDE_CODE_OAUTH_TOKEN":"fixture-fleet-oauth"}
if any(k in os.environ for k in (*fleet, "SSH_AUTH_SOCK", "STUDIO_CANARY", "ANTHROPIC_API_KEY", "GH_AS")): sys.exit(16)
if not all(os.path.isabs(d) for d in os.environ["PATH"].split(os.pathsep)): sys.exit(17)
cmd = shlex.split(sys.argv[3]); os.execve(cmd[0], cmd, {**os.environ, **fleet, "PATH":str(Path.home() / "bin")+os.pathsep+os.environ["PATH"]+os.pathsep+"."})
"""
        )
        claude = bins / "claude"
        claude.write_text(
            f"#!{sys.executable}\n"
            + """import json, os, sys
print(json.dumps({"provider_from_fleet": os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")=="fixture-fleet-oauth", "extra_credentials": sorted({"STUDIO_CANARY", "GH_TOKEN", "GH_TOKEN_QUANTUMCRAFTIO", "GH_TOKEN_REVIEW", "GH_TOKEN_REVIEW_QUANTUMCRAFTIO", "GH_AS", "ANTHROPIC_API_KEY", "SSH_AUTH_SOCK", "SOPS_SECRETS", "SOPS_AGE_KEY_FILE"} & os.environ.keys()), "last_arg": sys.argv[-1], "lookup": os.environ["PATH"].split(os.pathsep)}))
"""
        )
        fake.chmod(0o700)
        claude.chmod(0o700)
        work = self.home / "work"
        work.mkdir()
        cfg = self.home / "config/enki-smoke"
        cfg.mkdir(parents=True)
        for name in ("hooks.json", "hello.json"):
            (cfg / name).write_text("{}")
        relay = self.home / "relay.json"
        relay.write_text(
            json.dumps(
                {"mcpServers": {"bellhop": {"command": "bellhop", "args": ["_relay"]}}}
            )
        )
        pfile = self.home / "prompt file.md"
        pfile.write_text("Smoke only")
        message = "[bellhop test] one literal argument; $(false)"
        init = 'import os,runpy,sys; from pathlib import Path; runpy.run_path(sys.argv[1])["main"](sys.argv[2:],os.environ,Path(os.environ["HOME"]))'
        args = [
            sys.executable,
            "-I",
            "-S",
            "-c",
            init,
            str(ROOT / "fleet/smoke/keyed_claude.py"),
            "sample",
            "high",
            str(pfile),
            "--session-id",
            "fc0813c6-0581-4add-a42b-2841da123f04",
            "--mcp-config",
            str(relay),
            "--",
            message,
        ]
        env = {
            "HOME": str(self.home),
            "PATH": f".:{bins}::{os.defpath}",
            "XDG_CONFIG_HOME": str(cfg.parent),
            "CLAUDE_CONFIG_DIR": str(self.home),
            "SOPS_SECRETS": str(self.studio),
            "SOPS_AGE_KEY_FILE": "/wrong-identity",
            "STUDIO_CANARY": "fixture",
            "GH_TOKEN": "fixture-studio",
            "GH_TOKEN_REVIEW": "fixture-studio-review",
            "GH_AS": "review",
            "ANTHROPIC_API_KEY": "fixture-studio-api-key",
            "CLAUDE_CODE_OAUTH_TOKEN": "fixture-personal",
            "SSH_AUTH_SOCK": "/fixture/sock",
        }
        p = subprocess.run(
            args,
            cwd=work,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(
            json.loads(p.stdout),
            {
                "provider_from_fleet": True,
                "extra_credentials": [],
                "last_arg": message,
                "lookup": [
                    str(ROOT / "bin"),
                    str(bins),
                    "/bin",
                    "/usr/bin",
                    "/opt/bin",
                    "/usr/local/share/mise/shims",
                    "/opt/homebrew/bin",
                    "/opt/homebrew/sbin",
                    "/usr/sbin",
                    "/sbin",
                ],
            },
        )
