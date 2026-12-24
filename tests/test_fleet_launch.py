import json
import os
import subprocess
import sys
import tempfile
import unittest
import venv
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
ANTIGRAVITY_STAGES = '''
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from .launcher import StartHeld


Installation = SimpleNamespace

def run_antigravity(params, env, *, source, installation, injector, child_env):
    marker, *args = params
    if marker == "--fleet-core-prepare":
        paths = installation()
        observed = {
            "args": args,
            "account_home": str(paths.account_home),
            "app_home": str(paths.app_home),
            "state_home": str(paths.state_home),
            "fleet_root": str(paths.fleet_root),
            "hooklinesinker": str(paths.hooklinesinker),
            "origin_env": {key: value for key, value in env.items() if key.startswith("SLIMEMOLD_")},
            "runtime": sys.prefix,
            "isolated": bool(sys.flags.isolated),
            "credential_present": "GH_TOKEN" in env,
        }
        (paths.account_home / "antigravity-prepare.json").write_text(json.dumps(observed))
        policy = paths.account_home / "start-check.json"
        if policy.exists():
            spec = json.loads(policy.read_text())
            if spec["exit"] != 0:
                raise StartHeld(spec["decision"], spec["exit"])
        prefix, injector_env = injector(paths)
        stage = {key: str(getattr(paths, key))
                 for key in ("account_home", "app_home", "config_home", "data_home")}
        stage["terminal_env"] = (
            {key: env[key] for key in ("TMUX", "TMUX_PANE")}
            if env.get("TMUX") and env.get("TMUX_PANE") else {}
        )
        command = [*prefix, sys.executable, "-I", "-B", str(source),
                   "--fleet-core-injected", json.dumps(stage), *args]
        os.execve(command[0], command, injector_env)
    if marker != "--fleet-core-injected":
        raise ValueError("fixture expected a private Antigravity launch stage")
    serialized, *args = args
    stage = json.loads(serialized)
    for key in ("account_home", "app_home", "config_home", "data_home"):
        stage[key] = Path(stage[key])
    print(json.dumps({
        "args": args, "argv": sys.orig_argv, "executable": sys.executable,
        "env": child_env(SimpleNamespace(python=Path(sys.executable), **stage)),
    }))
    raise SystemExit(0)
'''
ANTIGRAVITY_HOOK = """import json, sys
print(json.dumps({"runtime": sys.prefix, "isolated": bool(sys.flags.isolated), "input": sys.stdin.read()}))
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
        self.antigravity_runtime = self.home / "antigravity runtime"
        venv.EnvBuilder(symlinks=True).create(self.antigravity_runtime)
        python_version = f"python{sys.version_info.major}.{sys.version_info.minor}"
        package = self.antigravity_runtime / "lib" / python_version / "site-packages/slimemold"
        package.mkdir()
        (package / "__init__.py").touch()
        (package / "antigravity_stages.py").write_text(ANTIGRAVITY_STAGES, encoding="utf-8")
        (package / "antigravity_hook.py").write_text(ANTIGRAVITY_HOOK, encoding="utf-8")
        (package / "launcher.py").write_text(
            "class StartHeld(Exception):\n"
            "    def __init__(self, decision, exit_code):\n"
            "        super().__init__('fixture policy hold')\n"
            "        self.decision = decision\n"
            "        self.reason = 'fixture policy hold'\n"
            "        self.exit_code = exit_code\n",
            encoding="utf-8",
        )
        self.runtime_link = self.home / "antigravity-current"
        self.runtime_link.symlink_to(self.antigravity_runtime, target_is_directory=True)
        (self.home / "fleet/launcher.toml").write_text(
            'sops_file = "~/fleet/secrets.yaml"\nslimemold_env = "~/antigravity-current"\n',
            encoding="utf-8",
        )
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

    def test_antigravity_handoff_keeps_the_pinned_runtime_and_installation_environment(self):
        app_home, role = self.antigravity_fixture()
        config, data, state = (str(self.home / f"custom-{name}") for name in ("config", "data", "state"))
        attempt = SESSION.replace("-", "")
        origin = {
            "SLIMEMOLD_ATTEMPT_ID": attempt,
            "SLIMEMOLD_LAUNCH_ID": attempt,
            "SLIMEMOLD_LAUNCH_AGENT": role.stem,
            "SLIMEMOLD_ORIGIN_FILE": str(Path(state) / "slimemold/clock/attempt-origins" / f"{attempt}.json"),
            "SLIMEMOLD_ORIGIN_DEADLINE": "1893456000",
        }
        pane = {"TMUX": "/fixture/original.sock,3456,0", "TMUX_PANE": "%12"}
        caller = {
            **origin,
            **pane,
            "XDG_CONFIG_HOME": config,
            "XDG_DATA_HOME": data,
            "XDG_STATE_HOME": state,
            "AC_ANTIGRAVITY_HOOK_PYTHON": "/fixture/caller",
        }
        other_runtime = self.home / "other-runtime"
        other_runtime.mkdir()
        self.write_sops(
            FLEET | INJECTED_TMUX | {
                **dict.fromkeys(origin, "injected override"),
                "HOME": "/fixture/injected",
                "XDG_CONFIG_HOME": "/fixture/injected",
                "XDG_DATA_HOME": "/fixture/injected",
                "XDG_STATE_HOME": "/fixture/injected",
                "AC_ANTIGRAVITY_HOOK_PYTHON": "/fixture/injected-python",
                "GOOGLE_API_KEY": "fixture-api",
            },
            f"link = Path({str(self.runtime_link)!r})\n"
            f"link.unlink()\nlink.symlink_to({str(other_runtime)!r}, target_is_directory=True)",
        )
        args = ["gemini-fixture", "low", str(role), "--require-origin-ack", "--", MESSAGE + "\nsecond line"]
        result = self.run_launcher("antigravity", *args, home=app_home, caller=caller)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.runtime_link.resolve(), other_runtime)
        prepared = json.loads((self.home / "antigravity-prepare.json").read_text())
        self.assertEqual(prepared, {
            "args": args,
            "account_home": str(self.home),
            "app_home": str(app_home),
            "state_home": state,
            "fleet_root": str(self.home / "fleet"),
            "hooklinesinker": "/opt/bin/hooklinesinker",
            "origin_env": origin,
            "runtime": str(self.antigravity_runtime),
            "isolated": True,
            "credential_present": False,
        })
        launch = json.loads(result.stdout)
        python = str(self.antigravity_runtime / "bin/python")
        self.assertEqual(launch["args"], args)
        self.assertEqual(launch["executable"], python)
        self.assertEqual(launch["argv"][1:5], [
            "-I", "-B", str(ROOT / "fleet/launch"), "--fleet-core-injected",
        ])
        env = launch["env"]
        expected = {
            **GITHUB,
            **pane,
            "XDG_CONFIG_HOME": config,
            "XDG_DATA_HOME": data,
            "AC_ANTIGRAVITY_HOOK_PYTHON": python,
            "AGENT_HARNESS": "antigravity",
            "AGY_CLI_DISABLE_AUTO_UPDATE": "true",
            "SOPS_AGE_KEY_FILE": str(self.home / ".config/sops/age/keys.txt"),
            "GIT_CONFIG_GLOBAL": str(ROOT / "fleet/gitconfig"),
            "GIT_CONFIG_KEY_0": "user.signingkey",
            "GIT_CONFIG_VALUE_0": str(self.home / "fleet/keys/signing"),
        }
        self.assertEqual({key: env.get(key) for key in expected}, expected)
        self.assertFalse(env.keys() & {
            *origin, "GOOGLE_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "HOME", "XDG_STATE_HOME",
        })
        hook = subprocess.run(
            [str(ROOT / "bin/fleet-antigravity-startup")],
            env=env, input='{"hookEventName":"SessionStart"}', capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(hook.returncode, 0, hook.stderr)
        self.assertEqual(json.loads(hook.stdout), {
            "runtime": str(self.antigravity_runtime),
            "isolated": True,
            "input": '{"hookEventName":"SessionStart"}',
        })

    def test_antigravity_startup_hook_refuses_a_missing_or_relative_interpreter(self):
        hook = ROOT / "bin/fleet-antigravity-startup"
        for env in ({}, {"AC_ANTIGRAVITY_HOOK_PYTHON": "python3"}):
            with self.subTest(env=env):
                result = subprocess.run(
                    [str(hook)], env=env, capture_output=True, text=True, timeout=5,
                )
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("requires the pinned Slime Mold interpreter", result.stderr)

    def test_antigravity_public_alias_refuses_internal_stage_markers(self):
        app_home, _ = self.antigravity_fixture()
        for marker in ("--fleet-core-prepare", "--fleet-core-injected", "--fleet-injected"):
            with self.subTest(marker=marker):
                result = self.run_launcher("antigravity", marker, home=app_home)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("usage: fleet-", result.stderr)
        self.assertFalse((self.home / "antigravity-prepare.json").exists())

    def run_antigravity_stage(self, *args, flags=("-I",), store=None):
        return subprocess.run(
            [str(self.antigravity_runtime / "bin/python"), *flags, "-B", str(ROOT / "fleet/launch"), *args],
            cwd=self.home,
            env={
                **GITHUB,
                "HOME": str(self.home),
                "PATH": os.defpath,
                "SOPS_SECRETS": str(store or self.home / "fleet/secrets.yaml"),
            },
            capture_output=True, text=True, timeout=10, check=False,
        )

    def test_antigravity_child_requires_secrets_from_the_configured_store(self):
        app_home, _ = self.antigravity_fixture()
        stage = json.dumps({
            "account_home": str(self.home),
            "app_home": str(app_home),
            "config_home": str(self.home / ".config"),
            "data_home": str(self.home / ".local/share"),
            "terminal_env": {},
        })
        configured = self.run_antigravity_stage("--fleet-core-injected", stage)
        self.assertEqual(configured.returncode, 0, configured.stderr)
        other = self.run_antigravity_stage(
            "--fleet-core-injected", stage, store=self.home / ".config/sops/secrets.yaml",
        )
        self.assertEqual(other.returncode, 1, other.stderr)
        self.assertIn("not injected from the configured fleet store", other.stderr)

    def test_a_fleet_session_can_start_antigravity(self):
        app_home, prompt = self.antigravity_fixture()
        store = str(self.home / "fleet/secrets.yaml")
        result = self.run_launcher("antigravity", "gemini-fixture", "low", str(prompt),
                                   "--", MESSAGE, home=app_home, caller={"SOPS_SECRETS": store})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["env"]["GIT_CONFIG_GLOBAL"], str(ROOT / "fleet/gitconfig"))

    def test_antigravity_stage_requires_an_isolated_interpreter(self):
        self.antigravity_fixture()
        result = self.run_antigravity_stage("--fleet-core-prepare", flags=())
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("needs its pinned Slime Mold interpreter", result.stderr)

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

    def test_antigravity_holds_before_injection_on_an_older_runtime(self):
        app_home, prompt = self.antigravity_fixture()
        stages, = self.antigravity_runtime.glob("lib/python*/site-packages/slimemold/antigravity_stages.py")
        stages.unlink()
        (self.bins / "sops").unlink()
        result = self.run_launcher("antigravity", "gemini-fixture", "low", str(prompt),
                                   "--", MESSAGE, home=app_home)
        self.assertEqual(result.returncode, 69, result.stderr)
        self.assertIn("pinned Slime Mold runtime lacks the Antigravity launcher", result.stderr)

    def test_antigravity_pause_holds_valid_dispatch_before_injection(self):
        app_home, prompt = self.antigravity_fixture()
        (app_home / ".gemini/config/hooks.json").unlink()
        (self.bins / "sops").unlink()
        self.answer_start_check(exit=75, decision="paused")
        paused = self.run_launcher("antigravity", "gemini-fixture", "low", str(prompt),
                                   "--", MESSAGE, home=app_home)
        self.assertEqual(paused.returncode, 75, paused.stderr)
        self.assertIn("fixture policy hold", paused.stderr)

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
