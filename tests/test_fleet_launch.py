import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SESSION = "fc0813c6-0581-4add-a42b-2841da123f04"
MESSAGE = "[bellhop test] one literal argument; $(false)"
FLEET = {
    "GH_TOKEN": "fixture-dev",
    "GH_TOKEN_QUANTUMCRAFTIO": "fixture-org-dev",
    "CLAUDE_CODE_OAUTH_TOKEN": "fixture-fleet-oauth",
}
INJECTED_TMUX = {"TMUX": "/fixture/injected.sock,8765,0", "TMUX_PANE": "%90"}
GITHUB = {k: v for k, v in FLEET.items() if k.startswith("GH_")}
LEGACY_REVIEW_TOKENS = {
    "GH_TOKEN_REVIEW": "fixture-review",
    "GH_TOKEN_REVIEW_QUANTUMCRAFTIO": "fixture-org-review",
}
ADVISORS = {
    "OPENROUTER_API_KEY": "fixture-fleet-openrouter",
    "AI_GATEWAY_API_KEY": "fixture-fleet-gateway",
    "FACTORY_API_KEY": "fixture-fleet-factory",
}
LAYOUT = {"claude": "claude", "codex": "codex", "pi": "pi/agent"}
HOME_KEY = {
    "antigravity": "ANTIGRAVITY_HOME",
    "claude": "CLAUDE_CONFIG_DIR",
    "codex": "CODEX_HOME",
    "pi": "PI_CODING_AGENT_DIR",
}
WATCHED = (
    *FLEET,
    *LEGACY_REVIEW_TOKENS,
    *ADVISORS,
    "SSH_AUTH_SOCK",
    "STUDIO_CANARY",
    "ITERM_SESSION_ID",
    "TMUX",
    "TMUX_PANE",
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
    "SLIMEMOLD_LAUNCH_ID",
    "SLIMEMOLD_LAUNCH_AGENT",
    "AC_CODEX_SPORE_STARTUP",
    "AC_PI_SPORE_HANDLE",
    "AC_PI_SPORE_SESSION",
)
INIT = (
    "import os,runpy,sys; from pathlib import Path; "
    'runpy.run_path(sys.argv[1])["main"](sys.argv[2:],os.environ,Path(os.environ["HOME"]))'
)
# The fake Slime Mold python answers `slimemold policy start-check` from ~/start-check.json.
# It leaves out the text-encoding variable macOS adds to every process.
START_CHECK = """import json, os, sys, time
from pathlib import Path
if sys.argv[1:4] == ["-I", "-m", "slimemold"]:
    home = Path(os.environ["HOME"])
    with open(home / "start-check-calls", "a") as calls:
        env = {k: v for k, v in os.environ.items() if k != "__CF_USER_TEXT_ENCODING"}
        calls.write(json.dumps({"argv": sys.argv[1:], "env": env}) + "\\n")
    answer = home / "start-check.json"
    allowed = {"exit": 0, "decision": "allowed"}
    spec = json.loads(answer.read_text()) if answer.exists() else allowed
    time.sleep(spec.get("sleep", 0))
    reply = {"schema_version": 1, "decision": spec.get("decision"), "reason": "fixture reason"}
    if "raw" in spec:
        sys.stdout.buffer.write(bytes.fromhex(spec["raw"]))
    else:
        print(spec.get("stdout", json.dumps(reply)))
    sys.exit(spec["exit"])
"""
LAUNCHES = {
    "claude": ("claude", "claude-model", "high", "PROMPT", "--session-id", SESSION),
    "codex server": ("codex", "gpt-model", "high", "PROMPT", "app-server", "--listen", "unix:///x"),
    "codex ui": ("codex", "gpt-model", "high", "PROMPT", "--remote", "unix:///x", MESSAGE),
    "pi": ("pi", "openai/gpt-model", "max", "PROMPT", "--session-id", SESSION),
}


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
                (START_CHECK if name == "python" else "")
                + f"""import json, os, sys
print(json.dumps({{"argv": sys.argv[1:], "env": {{k: os.environ[k] for k in {WATCHED!r} if k in os.environ}}, "lookup": os.environ["PATH"].split(os.pathsep)}}))
""",
            )

    def executable(self, name, body):
        path = (self.slimemold / "bin" if name == "python" else self.bins) / name
        path.write_text(f"#!{sys.executable}\n{body}")
        path.chmod(0o700)

    def write_sops(self, values, before=""):
        self.executable(
            "sops",
            f"""import os, sys
from pathlib import Path
if sys.argv[1:3] != ["exec-env", str(Path.home() / "fleet/secrets.yaml")]: sys.exit(15)
if any(k in os.environ for k in ("GH_TOKEN", "STUDIO_CANARY", "SSH_AUTH_SOCK", "GH_AS")): sys.exit(16)
{before}
os.execve("/bin/sh", ["/bin/sh", "-c", sys.argv[3]],
          {{**os.environ, **{values!r}, "PATH": os.environ["PATH"] + os.pathsep + "."}})
""",
        )

    def run_launcher(self, harness, *args, direct=False, home=None, caller=None):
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
            **(caller or {}),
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

    def launch(self, harness, *args, caller=None):
        p = self.run_launcher(harness, *args, caller=caller)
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

    def test_codex_server_keeps_tmux_pane_identity(self):
        tmux = {"TMUX": "/fixture/tmux 'with space'.sock,4321,0", "TMUX_PANE": "%7"}
        self.write_sops(
            FLEET | INJECTED_TMUX,
            before=(
                f"assert os.environ['TMUX'] == {tmux['TMUX']!r}\n"
                f"assert os.environ['TMUX_PANE'] == {tmux['TMUX_PANE']!r}"
            ),
        )
        result = self.launch(
            "codex",
            "gpt-model",
            "high",
            str(self.prompt),
            "app-server",
            "--listen",
            "unix:///tmp/bellhop-test/brigid.sock",
            caller={**tmux, "ITERM_SESSION_ID": "fixture-terminal"},
        )
        self.assertEqual(result["env"], self.fleet_env(FLEET) | tmux)

    def test_codex_server_omits_incomplete_tmux_pane_identity(self):
        socket = "/fixture/tmux.sock,4321,0"
        for tmux in (
            {},
            {"TMUX": "", "TMUX_PANE": ""},
            {"TMUX_PANE": "%7"},
            {"TMUX": "", "TMUX_PANE": "%7"},
            {"TMUX": socket},
            {"TMUX": socket, "TMUX_PANE": ""},
        ):
            with self.subTest(tmux=tmux):
                self.write_sops(
                    FLEET | INJECTED_TMUX,
                    before=(
                        'pane_env = {key: os.environ[key] for key in ("TMUX", "TMUX_PANE") '
                        'if key in os.environ}\n'
                        'assert pane_env == {}, pane_env'
                    ),
                )
                result = self.launch(
                    "codex",
                    "gpt-model",
                    "high",
                    str(self.prompt),
                    "app-server",
                    "--listen",
                    "unix:///tmp/bellhop-test/brigid.sock",
                    caller=tmux,
                )
                self.assertEqual(result["env"], self.fleet_env(FLEET))

    def test_codex_ui_connects_without_credentials(self):
        socket = "unix:///tmp/bellhop-test/brigid.sock"
        result = self.launch(
            "codex", "gpt-model", "high", str(self.prompt), "--remote", socket, MESSAGE
        )
        self.assertEqual(
            result["argv"],
            [
                "-I",
                "-m",
                "slimemold.codex_host",
                "--dangerously-bypass-hook-trust",
                "--remote",
                socket,
                MESSAGE,
            ],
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

    def test_dispatched_pi_gets_its_assigned_handle_and_native_session(self):
        handle = "spore-" + SESSION.replace("-", "")
        prompt = self.home / "spores" / ("a" * 64) / f"{handle}.md"
        prompt.parent.mkdir(parents=True)
        prompt.write_text("Worker instructions")
        result = self.launch(
            "pi", "openai/gpt-model", "max", str(prompt), "--session-id", SESSION, MESSAGE
        )
        env = result["env"]
        self.assertEqual(env["AC_PI_SPORE_HANDLE"], handle)
        self.assertEqual(env["AC_PI_SPORE_SESSION"], SESSION)
        self.assertEqual(env["SLIMEMOLD_LAUNCH_AGENT"], handle)

    def antigravity_fixture(self):
        handle = "spore-" + SESSION.replace("-", "")
        prompt = self.home / "spores" / ("a" * 64) / f"{handle}.md"
        prompt.parent.mkdir(parents=True)
        prompt.write_text("Worker instructions")
        app_home = self.harness_root / "antigravity"
        config = app_home / ".gemini/config"
        config.mkdir(parents=True)
        (config / "AGENTS.md").write_text("Fixture instructions")
        names = (
            "juggler-studio/hooks/hooklinesinker-antigravity.json",
            "studio-antigravity-spores/hooks/antigravity-spore-startup.json",
        )
        hooks = {}
        for name in names:
            hooks.update(json.loads((ROOT / "loadout" / name).read_text()))
        (config / "hooks.json").write_text(json.dumps(hooks))
        settings = app_home / ".gemini/antigravity-cli/settings.json"
        settings.parent.mkdir()
        settings.write_text('{"enableTerminalSandbox":true}')
        return app_home, prompt

    def test_antigravity_spore_uses_isolated_home_and_interactive_prompt(self):
        app_home, prompt = self.antigravity_fixture()
        self.write_sops(FLEET | {"HOME": "/fixture/injected", "XDG_CONFIG_HOME": "/fixture/injected",
                                "GOOGLE_API_KEY": "fixture-api"})
        self.executable("agy", """import json, os, subprocess, sys
from pathlib import Path
keys = ('HOME', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME', 'AGY_CLI_DISABLE_AUTO_UPDATE',
        'SOPS_AGE_KEY_FILE')
handoff = Path(os.environ['AC_ANTIGRAVITY_STARTUP'])
signing_path = subprocess.check_output(['git', 'config', '--type=path', '--get', 'user.signingkey'], text=True)
print(json.dumps({'argv': sys.argv[1:], 'env': {key: os.environ[key] for key in keys},
                  'handoff': json.loads(handoff.read_text()), 'path': str(handoff),
                  'pid': os.getpid(), 'signing_path': signing_path.strip(),
                  'native_api_key': 'GOOGLE_API_KEY' in os.environ}))
""")
        caller = {"XDG_CONFIG_HOME": str(self.home / "custom-config"),
                  "XDG_DATA_HOME": str(self.home / "custom-data")}
        result = self.run_launcher("antigravity", "gemini-fixture", "low", str(prompt),
                                   "--", MESSAGE + "\nsecond line", home=app_home, caller=caller)
        self.assertEqual(result.returncode, 0, result.stderr)
        launch = json.loads(result.stdout)
        initial = launch["argv"][-1]
        self.assertTrue(initial.endswith("\n" + MESSAGE + "\nsecond line"))
        self.assertIn("Wait for the dispatcher's startup check", initial)
        self.assertEqual(launch["argv"], ["--model", "gemini-fixture", "--effort", "low",
                                         "--prompt-interactive", initial])
        self.assertEqual(launch["env"], {
            "HOME": str(app_home),
            **caller,
            "XDG_STATE_HOME": str(self.home / ".local/state"),
            "AGY_CLI_DISABLE_AUTO_UPDATE": "true",
            "SOPS_AGE_KEY_FILE": str(self.home / ".config/sops/age/keys.txt"),
        })
        self.assertFalse(launch["native_api_key"])
        self.assertEqual(Path(launch["path"]).parent, app_home)
        self.assertEqual(launch["signing_path"], str(self.home / "fleet/keys/signing"))
        self.assertEqual(launch["handoff"]["handle"], prompt.stem)
        self.assertEqual(launch["handoff"]["role_path"], str(prompt))
        self.assertEqual(launch["handoff"]["pid"], launch["pid"])
        self.assertNotIn("origin", launch["handoff"])

    def antigravity_origin_fixture(self):
        app_home, role = self.antigravity_fixture()
        state = self.home / "state home"
        directory = state / "slimemold/clock/attempt-origins"
        directory.mkdir(mode=0o700, parents=True)
        attempt = role.stem.removeprefix("spore-")
        destination = directory / f"{attempt}.json"
        caller = {
            "XDG_STATE_HOME": str(state),
            "SLIMEMOLD_ATTEMPT_ID": attempt,
            "SLIMEMOLD_LAUNCH_ID": attempt,
            "SLIMEMOLD_LAUNCH_AGENT": role.stem,
            "SLIMEMOLD_ORIGIN_FILE": str(destination),
        }
        return app_home, role, caller, destination

    def test_antigravity_carries_validated_origin_across_injection(self):
        app_home, role, caller, destination = self.antigravity_origin_fixture()
        clock = destination.parent.parent
        relocated = self.home / "relocated clock"
        clock.rename(relocated)
        clock.symlink_to(relocated, target_is_directory=True)
        assigned_path = destination
        destination = relocated / destination.relative_to(clock)
        caller["SLIMEMOLD_ORIGIN_FILE"] = str(destination)
        origin_keys = [key for key in caller if key.startswith("SLIMEMOLD_")]
        self.write_sops(FLEET | {key: "injected override" for key in origin_keys})
        self.executable("agy", f"""import json, os
from pathlib import Path
record = json.loads(Path(os.environ["AC_ANTIGRAVITY_STARTUP"]).read_text())
print(json.dumps({{"origin": record.get("origin"), "forwarded": sorted(os.environ.keys() & {set(origin_keys)!r})}}))
""")
        for case in ("dispatcher", "no dispatcher"):
            with self.subTest(case=case):
                supplied = caller if case == "dispatcher" else {"XDG_STATE_HOME": caller["XDG_STATE_HOME"]}
                result = self.run_launcher("antigravity", "gemini-fixture", "low", str(role),
                                           "--", MESSAGE, home=app_home, caller=supplied)
                self.assertEqual(result.returncode, 0, result.stderr)
                launch = json.loads(result.stdout)
                self.assertEqual(launch["forwarded"], [])
                if case == "dispatcher":
                    directory = destination.parent.stat()
                    self.assertEqual(launch["origin"], {
                        "attempt_id": caller["SLIMEMOLD_ATTEMPT_ID"],
                        "launch_id": caller["SLIMEMOLD_LAUNCH_ID"],
                        "file": str(assigned_path),
                        "directory_id": [directory.st_dev, directory.st_ino],
                    })
                else:
                    self.assertIsNone(launch["origin"])
                self.assertEqual(list(destination.parent.iterdir()), [])

    def test_antigravity_holds_invalid_origin_before_injection(self):
        app_home, role, caller, destination = self.antigravity_origin_fixture()
        self.write_sops(FLEET, "sys.exit(87)")
        cases = [
            ({key: value for key, value in caller.items() if key != "SLIMEMOLD_LAUNCH_ID"}, "incomplete"),
            (caller | {"SLIMEMOLD_LAUNCH_AGENT": "spore-" + "0" * 32}, "dispatched role"),
            (caller | {"SLIMEMOLD_LAUNCH_ID": "0" * 32}, "dispatched role"),
            (caller | {"SLIMEMOLD_ORIGIN_FILE": str(self.home / destination.name)}, "configured clock state"),
        ]
        for supplied, diagnostic in cases:
            with self.subTest(diagnostic=diagnostic):
                result = self.run_launcher("antigravity", "gemini-fixture", "low", str(role),
                                           "--", MESSAGE, home=app_home, caller=supplied)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(diagnostic, result.stderr)
        target = self.home / "external origins"
        target.mkdir(mode=0o700)
        destination.parent.rmdir()
        destination.parent.symlink_to(target, target_is_directory=True)
        result = self.run_launcher("antigravity", "gemini-fixture", "low", str(role),
                                   "--", MESSAGE, home=app_home, caller=caller)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("origin directory must stay in the clock state", result.stderr)
        self.assertEqual(list(app_home.glob(".ac-antigravity-start-*")), [])
        self.assertEqual(list(target.iterdir()), [])

    def test_antigravity_ack_mode_preserves_deadline_and_literal_message(self):
        app_home, role, caller, destination = self.antigravity_origin_fixture()
        deadline = int(time.time()) + 8
        caller["SLIMEMOLD_ORIGIN_DEADLINE"] = str(deadline)
        self.write_sops(FLEET | {"SLIMEMOLD_ORIGIN_DEADLINE": "1"})
        self.executable("agy", """import json, os, sys
from pathlib import Path
startup = json.loads(Path(os.environ['AC_ANTIGRAVITY_STARTUP']).read_text())
print(json.dumps({'argv': sys.argv[1:], 'start': startup['pid'], 'pid': os.getpid(),
                  'deadline_forwarded': 'SLIMEMOLD_ORIGIN_DEADLINE' in os.environ}))
""")
        ready_path = destination.with_suffix(".ready.json")
        ack_path = destination.with_suffix(".ack.json")
        with ThreadPoolExecutor(max_workers=1) as controller:
            run = controller.submit(
                self.run_launcher, "antigravity", "gemini-fixture", "low", str(role),
                "--require-origin-ack", "--", MESSAGE + "\nsecond line", home=app_home, caller=caller,
            )
            until = time.monotonic() + 4
            while not ready_path.exists() and not run.done() and time.monotonic() < until:
                time.sleep(0.01)
            if run.done():
                self.fail(f"launcher exited before acknowledgement: {run.result().stderr}")
            ready = json.loads(ready_path.read_text())
            self.assertEqual(stat.S_IMODE(ready_path.stat().st_mode), 0o600)
            self.assertEqual(ready, {
                "schema_version": 1,
                "attempt_id": caller["SLIMEMOLD_ATTEMPT_ID"],
                "handle": role.stem,
                "harness": "antigravity",
                "launch_id": caller["SLIMEMOLD_LAUNCH_ID"],
                "deadline": deadline,
                "process": {"pid": ready["process"]["pid"], "started_at": ready["process"]["started_at"]},
                "phase_nonce": ready["phase_nonce"],
            })
            self.assertRegex(ready["phase_nonce"], r"^[a-f0-9]{32}$")
            self.assertGreater(ready["process"]["started_at"], 0)
            ack_temp = ack_path.with_suffix(".tmp")
            with ack_temp.open("w", encoding="utf-8") as stream:
                os.fchmod(stream.fileno(), 0o600)
                json.dump(ready, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(ack_temp, ack_path)
            ack_temp.unlink()
            result = run.result()
        self.assertEqual(result.returncode, 0, result.stderr)
        launch = json.loads(result.stdout)
        self.assertEqual(launch["start"], ready["process"]["pid"])
        self.assertEqual(launch["pid"], ready["process"]["pid"])
        self.assertFalse(launch["deadline_forwarded"])
        self.assertEqual(launch["argv"][:-1], ["--model", "gemini-fixture", "--effort", "low", "--prompt-interactive"])
        self.assertTrue(launch["argv"][-1].endswith(MESSAGE + "\nsecond line"))
        self.assertEqual(sorted(path.name for path in destination.parent.iterdir()), [ack_path.name, ready_path.name])

    def test_antigravity_ack_mode_refuses_incomplete_or_unselected_deadline(self):
        app_home, role, caller, destination = self.antigravity_origin_fixture()
        self.write_sops(FLEET, "sys.exit(87)")
        key = "SLIMEMOLD_ORIGIN_DEADLINE"
        deadline = str(int(time.time()) + 8)
        cases = (
            (["--require-origin-ack"], caller, "requires a managed origin and"),
            (["--require-origin-ack"], {key: deadline}, "requires a managed origin and"),
            (["--require-origin-ack"], caller | {key: "0" + deadline}, "canonical positive Unix seconds"),
            ([], caller | {key: deadline}, f"{key} requires --require-origin-ack"),
        )
        for mode, supplied, diagnostic in cases:
            with self.subTest(diagnostic=diagnostic):
                result = self.run_launcher(
                    "antigravity", "gemini-fixture", "low", str(role), *mode,
                    "--", MESSAGE, home=app_home, caller=supplied,
                )
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(diagnostic, result.stderr)
        self.assertEqual(list(destination.parent.iterdir()), [])

    def test_antigravity_refuses_origin_directory_change_during_injection(self):
        app_home, role, caller, destination = self.antigravity_origin_fixture()
        directory = destination.parent
        moved = directory.with_suffix(".moved")
        self.write_sops(FLEET, f"""directory = Path({str(directory)!r})
directory.rename({str(moved)!r})
directory.mkdir(mode=0o700)
""")
        self.executable("agy", "raise SystemExit(87)")
        result = self.run_launcher("antigravity", "gemini-fixture", "low", str(role),
                                   "--", MESSAGE, home=app_home, caller=caller)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("origin directory changed during injection", result.stderr)
        self.assertEqual(list(app_home.glob(".ac-antigravity-start-*")), [])
        self.assertEqual(list(moved.iterdir()), [])

    def test_antigravity_rejects_standing_role_and_resume_tail(self):
        app_home, prompt = self.antigravity_fixture()
        for role, flag in ((self.prompt, "--"), (prompt, "--conversation")):
            with self.subTest(role=role, flag=flag):
                rejected = self.run_launcher("antigravity", "gemini-fixture", "low", str(role),
                                             flag, MESSAGE, home=app_home)
                self.assertEqual(rejected.returncode, 1, rejected.stderr)
                self.assertIn("expected a dispatched Antigravity role", rejected.stderr)

    def test_antigravity_requires_rendered_hooks_before_injection(self):
        app_home, prompt = self.antigravity_fixture()
        (app_home / ".gemini/config/hooks.json").unlink()
        (self.bins / "sops").unlink()
        result = self.run_launcher("antigravity", "gemini-fixture", "low", str(prompt),
                                   "--", MESSAGE, home=app_home)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("render the Antigravity spore profile", result.stderr)

    def test_antigravity_requires_its_terminal_sandbox_before_injection(self):
        app_home, prompt = self.antigravity_fixture()
        (app_home / ".gemini/antigravity-cli/settings.json").write_text('{"enableTerminalSandbox":false}')
        (self.bins / "sops").unlink()
        result = self.run_launcher("antigravity", "gemini-fixture", "low", str(prompt),
                                   "--", MESSAGE, home=app_home)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("must enable the terminal sandbox", result.stderr)

    def test_antigravity_pause_holds_valid_dispatch_before_injection(self):
        app_home, prompt = self.antigravity_fixture()
        (self.bins / "sops").unlink()
        self.answer_start_check(exit=75, decision="paused")
        paused = self.run_launcher("antigravity", "gemini-fixture", "low", str(prompt),
                                   "--", MESSAGE, home=app_home)
        self.assertEqual(paused.returncode, 75, paused.stderr)
        self.assertEqual(list(app_home.glob(".ac-antigravity-start-*")), [])

    def test_startup_marker_reaches_only_the_dispatched_codex_server(self):
        token = SESSION.replace("-", "")
        handle = f"spore-{token}"
        prompt = self.home / "spores" / ("a" * 64) / f"{handle}.md"
        prompt.parent.mkdir(parents=True)
        prompt.write_text("Worker instructions")
        socket = f"unix:///tmp/bellhop-test/codex-{handle}-{token[:8]}.sock"
        args = ("codex", "gpt-model", "high", str(prompt))
        server = self.launch(*args, "app-server", "--listen", socket)
        self.assertEqual(server["env"]["AC_CODEX_SPORE_STARTUP"], "1")
        ui = self.launch(*args, "--remote", socket, MESSAGE)
        self.assertEqual(ui["env"], {
            **self.fleet_env({}),
            "SLIMEMOLD_LAUNCH_ID": token[:8],
            "SLIMEMOLD_LAUNCH_AGENT": handle,
        })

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

    def test_starts_with_or_without_legacy_review_tokens(self):
        for review_tokens in ({}, LEGACY_REVIEW_TOKENS):
            with self.subTest(review_entries_present=bool(review_tokens)):
                self.write_sops({**FLEET, **review_tokens})
                result = self.launch(
                    "pi", "openai/gpt-model", "max", str(self.prompt), "--session-id", SESSION
                )
                self.assertEqual(result["env"], self.fleet_env(FLEET))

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
        self.write_sops({k: v for k, v in FLEET.items() if k != "GH_TOKEN_QUANTUMCRAFTIO"})
        p = self.run_launcher(
            "pi", "openai/gpt-model", "max", str(self.prompt), "--session-id", SESSION
        )
        self.assertEqual(p.returncode, 1)
        self.assertIn("fleet store lacks GH_TOKEN_QUANTUMCRAFTIO", p.stderr)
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

    def configure_slimemold_env(self, value):
        (self.home / "fleet/launcher.toml").write_text(
            f'sops_file = "~/fleet/secrets.yaml"\nslimemold_env = "{value}"\n'
        )

    def answer_start_check(self, **spec):
        (self.home / "start-check.json").write_text(json.dumps(spec))

    def launch_held(self, entry):
        harness, *args = LAUNCHES[entry]
        args = [str(self.prompt) if a == "PROMPT" else a for a in args]
        return self.run_launcher(harness, *args)

    def holds(self):
        log = self.home / "Library/Logs/fleet/launch-holds.log"
        return [json.loads(line) for line in log.read_text().splitlines()]

    def test_checks_the_start_once_with_a_clean_environment(self):
        self.launch("pi", "openai/gpt-model", "max", str(self.prompt), "--session-id", SESSION)
        calls = [
            json.loads(line)
            for line in (self.home / "start-check-calls").read_text().splitlines()
        ]
        self.assertEqual(
            calls,
            [
                {
                    "argv": ["-I", "-m", "slimemold", "policy", "start-check", "--json"],
                    "env": {
                        "HOME": str(self.home),
                        "PATH": "/usr/bin:/bin",
                        "LANG": "en_US.UTF-8",
                    },
                }
            ],
        )

    def test_a_pause_holds_every_fleet_entry_before_secrets_are_injected(self):
        self.answer_start_check(exit=75, decision="paused")
        (self.bins / "sops").unlink()
        for entry, (harness, *_) in LAUNCHES.items():
            with self.subTest(entry):
                p = self.launch_held(entry)
                self.assertEqual(p.returncode, 75, p.stderr)
                self.assertEqual(
                    p.stderr, f"fleet-{harness}: fleet start held (paused): fixture reason\n"
                )
                self.assertEqual(p.stdout, "")
        self.assertEqual(
            [(h["harness"], h["decision"], h["reason"]) for h in self.holds()],
            [(harness, "paused", "fixture reason") for harness, *_ in LAUNCHES.values()],
        )

    def test_a_start_after_the_pause_lifts_goes_ahead(self):
        self.answer_start_check(exit=75, decision="paused")
        self.assertEqual(self.launch_held("pi").returncode, 75)
        self.answer_start_check(exit=0, decision="allowed")
        self.assertEqual(self.launch_held("pi").returncode, 0)

    def test_holds_as_unavailable_when_the_check_gives_no_trustworthy_answer(self):
        def reply(schema_version):
            return json.dumps(
                {"schema_version": schema_version, "decision": "allowed", "reason": "r"}
            )

        cases = {
            "unreadable policy": (
                {"exit": 69, "decision": "unavailable"},
                "start-check exited 69 with decision 'unavailable': fixture reason",
            ),
            "allowed with a failing exit": (
                {"exit": 75, "decision": "allowed"},
                "start-check exited 75 with decision 'allowed': fixture reason",
            ),
            "paused with a success exit": (
                {"exit": 0, "decision": "paused"},
                "start-check exited 0 with decision 'paused': fixture reason",
            ),
            "older Slime Mold without the command": (
                {"exit": 2, "stdout": "usage: slimemold"},
                "start-check exited 2 without a valid reply",
            ),
            "unknown schema": (
                {"exit": 0, "stdout": reply(schema_version=2)},
                "start-check exited 0 without a valid reply",
            ),
            "boolean schema": (
                {"exit": 0, "stdout": reply(schema_version=True)},
                "start-check exited 0 without a valid reply",
            ),
        }
        for name, (spec, reason) in cases.items():
            with self.subTest(name):
                self.answer_start_check(**spec)
                p = self.launch_held("claude")
                self.assertEqual(p.returncode, 69, p.stderr)
                self.assertEqual(
                    p.stderr, f"fleet-claude: fleet start held (unavailable): {reason}\n"
                )
                self.assertEqual(self.holds()[-1]["reason"], reason)

    def test_holds_when_the_check_cannot_run(self):
        (self.slimemold / "bin/python").unlink()
        p = self.launch_held("codex ui")
        self.assertEqual(p.returncode, 69, p.stderr)
        self.assertIn("fleet start held (unavailable): start-check could not run", p.stderr)

    def test_holds_when_the_check_does_not_answer_in_time(self):
        self.answer_start_check(exit=0, decision="allowed", sleep=7)
        p = self.launch_held("pi")
        self.assertEqual(p.returncode, 69, p.stderr)
        self.assertIn("start-check gave no answer within 5s", p.stderr)

    def test_holds_when_the_check_prints_undecodable_bytes(self):
        self.answer_start_check(exit=0, raw="fffe7b")
        p = self.launch_held("pi")
        self.assertEqual(p.returncode, 69, p.stderr)
        self.assertIn("start-check exited 0 without a valid reply", p.stderr)

    def test_holds_when_the_slimemold_environment_is_missing(self):
        self.configure_slimemold_env("~/nowhere")
        p = self.launch_held("claude")
        self.assertEqual(p.returncode, 69, p.stderr)
        self.assertIn("fleet start held (unavailable): cannot resolve slimemold_env", p.stderr)
        self.assertEqual(self.holds()[-1]["decision"], "unavailable")

    def test_a_fleet_session_can_wake_another_through_bellhop(self):
        # bellhop forwards SOPS_SECRETS from the waking session and drops GIT_CONFIG_GLOBAL.
        p = self.run_launcher("pi", "openai/gpt-model", "max", str(self.prompt), "--session-id", SESSION,
                              caller={"SOPS_SECRETS": str(self.home / "fleet/secrets.yaml")})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["argv"][:2], ["-e", str(self.pi_adapter)])

    def agent_prompt(self, name):
        prompt = self.home / f"{name}.md"
        prompt.write_text("prompt\n")
        return str(prompt)

    def test_a_claude_launch_carries_the_agent_and_a_fresh_launch_id(self):
        args = ("--session-id", SESSION, "--mcp-config", str(self.relay))
        first = self.launch("claude", "m", "high", self.agent_prompt("enki"), *args)
        second = self.launch("claude", "m", "high", self.agent_prompt("enki"), *args)
        self.assertEqual(first["env"]["SLIMEMOLD_LAUNCH_AGENT"], "enki")
        self.assertRegex(first["env"]["SLIMEMOLD_LAUNCH_ID"], r"^[0-9a-f]{32}$")
        self.assertNotEqual(first["env"]["SLIMEMOLD_LAUNCH_ID"], second["env"]["SLIMEMOLD_LAUNCH_ID"])

    def test_codex_server_and_client_share_the_launch_id_of_their_socket(self):
        socket = "unix:///tmp/bellhop-test/codex-brigid-2f7ca337.sock"
        prompt = self.agent_prompt("brigid")
        server = self.launch("codex", "gpt-model", "high", prompt, "app-server", "--listen", socket)
        client = self.launch("codex", "gpt-model", "high", prompt, "--remote", socket, MESSAGE)
        for result in (server, client):
            self.assertEqual(result["env"]["SLIMEMOLD_LAUNCH_ID"], "2f7ca337")
            self.assertEqual(result["env"]["SLIMEMOLD_LAUNCH_AGENT"], "brigid")

    def test_no_identity_when_the_codex_socket_names_another_agent(self):
        socket = "unix:///tmp/bellhop-test/codex-enki-2f7ca337.sock"
        result = self.launch("codex", "gpt-model", "high", self.agent_prompt("brigid"), "--remote", socket, MESSAGE)
        self.assertNotIn("SLIMEMOLD_LAUNCH_ID", result["env"])

    def test_a_public_entry_cannot_select_the_injected_stage(self):
        p = self.run_launcher(
            "pi",
            "--fleet-injected",
            "pi",
            str(self.slimemold),
            "openai/gpt-model",
            "max",
            str(self.prompt),
            "--session-id",
            SESSION,
        )
        self.assertEqual(p.returncode, 1)
        self.assertIn("usage: fleet-", p.stderr)
        self.assertEqual(p.stdout, "")

    def test_the_harness_uses_the_checked_version_when_current_moves(self):
        newer = self.home / "slimemold-v2"
        (newer / "lib/python3.14/site-packages/slimemold/adapters").mkdir(parents=True)
        (newer / "lib/python3.14/site-packages/slimemold/adapters/pi.ts").write_text("")
        current = self.home / "current"
        current.symlink_to(self.slimemold)
        self.configure_slimemold_env("~/current")
        self.write_sops(
            FLEET,
            before=f"os.unlink({str(current)!r}); os.symlink({str(newer)!r}, {str(current)!r})",
        )
        result = self.launch(
            "pi", "openai/gpt-model", "max", str(self.prompt), "--session-id", SESSION
        )
        self.assertEqual(current.resolve(), newer)
        self.assertEqual(result["argv"][:2], ["-e", str(self.pi_adapter)])

    def test_still_holds_when_the_hold_cannot_be_logged(self):
        self.answer_start_check(exit=75, decision="paused")
        (self.home / "Library/Logs").mkdir(parents=True)
        (self.home / "Library/Logs/fleet").write_text("not a directory")
        p = self.launch_held("pi")
        self.assertEqual(p.returncode, 75)
        self.assertIn("fleet-pi: could not record the hold", p.stderr)
        self.assertIn("fleet start held (paused): fixture reason", p.stderr)


if __name__ == "__main__":
    unittest.main()
