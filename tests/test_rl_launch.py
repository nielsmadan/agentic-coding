import json
import os
from pathlib import Path
import pty
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SHIMS = ROOT / "bin" / "rl-launch"


class RlLaunchTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        home = Path(self.temporary.name)
        (home / ".airc").write_text(
            "for agent in claude claude-raw codex codex-raw droid opencode pi; do\n"
            "  functions[$agent]='print -r -- wrapped $0 \"$@\"'\n"
            "done\n"
        )
        real = home / "bin"
        real.mkdir()
        for agent in ("claude", "codex", "droid", "opencode", "pi"):
            binary = real / agent
            binary.write_text(f'#!/bin/sh\nprintf "%s\\n" "real {agent} $*"\n')
            binary.chmod(0o755)
        self.environment = dict(
            os.environ, HOME=str(home), PATH=f"{SHIMS}:{real}:/usr/bin:/bin"
        )
        self.environment.pop("AGENT_SANDBOX", None)

    def run_piped(self, agent, *args):
        result = subprocess.run(
            [str(SHIMS / agent), *args],
            env=self.environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def run_on_terminal(self, agent, *args):
        primary, secondary = pty.openpty()
        # macOS can discard queued PTY output when the last slave descriptor closes.
        with (
            os.fdopen(primary, "rb", buffering=0) as reader,
            os.fdopen(secondary, "r+b", buffering=0) as terminal,
        ):
            process = subprocess.run(
                [str(SHIMS / agent), *args],
                env=self.environment,
                stdin=terminal,
                stdout=terminal,
                stderr=terminal,
                timeout=15,
            )
            os.set_blocking(reader.fileno(), False)
            output = reader.read() or b""
        self.assertEqual(process.returncode, 0, output)
        return output.decode().strip()

    def test_terminal_launch_goes_through_the_wrapper(self):
        for agent in ("claude", "codex", "droid", "opencode", "pi"):
            with self.subTest(agent=agent):
                self.assertEqual(
                    self.run_on_terminal(agent, "resume", "two words"),
                    f"wrapped {agent} resume two words",
                )

    def test_captured_call_runs_the_real_binary(self):
        self.assertEqual(
            self.run_piped("codex", "exec", "two words"), "real codex exec two words"
        )

    def test_configured_raw_launchers_use_the_raw_wrappers(self):
        launchers = json.loads((ROOT / "ringleader/config.json").read_text())["launchers"]
        for name, agent, flag in (
            ("claude-raw", "claude-code", "--resume"),
            ("codex-raw", "codex", "resume"),
        ):
            with self.subTest(launcher=name):
                launcher = launchers[name]
                self.assertEqual(launcher["agent"], agent)
                self.assertEqual(
                    self.run_on_terminal(
                        agent.removesuffix("-code"), flag, "id", *launcher["args"]
                    ),
                    f"wrapped {name} {flag} id",
                )

    def test_explicit_raw_launch_with_redirected_output(self):
        self.assertEqual(
            self.run_piped("codex", "resume", "id", "--rl-raw"),
            "wrapped codex-raw resume id",
        )

    def test_raw_flag_after_end_of_options_is_preserved(self):
        self.assertEqual(
            self.run_on_terminal("claude", "--", "--rl-raw"),
            "wrapped claude -- --rl-raw",
        )

    def test_raw_launcher_cannot_leave_an_inherited_sandbox(self):
        self.environment["AGENT_SANDBOX"] = "1"
        result = subprocess.run(
            [str(SHIMS / "codex"), "resume", "id", "--rl-raw"],
            env=self.environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(
            result.stderr.strip(),
            "codex-raw: cannot launch outside the current sandbox",
        )

    def test_terminal_codex_launch_inside_a_sandbox_uses_the_inline_server(self):
        self.environment["AGENT_SANDBOX"] = "1"
        self.assertEqual(
            self.run_on_terminal("codex", "resume", "id"),
            "real codex --no-daemon resume id",
        )

    def test_terminal_codex_launch_inside_a_sandbox_prefers_bellhop(self):
        self.environment["AGENT_SANDBOX"] = "1"
        bellhop = Path(self.environment["HOME"]) / "bin" / "bellhop"
        bellhop.write_text('#!/bin/sh\nprintf "%s\\n" "real bellhop $*"\n')
        bellhop.chmod(0o755)
        self.assertEqual(
            self.run_on_terminal("codex", "resume", "id"), "real bellhop codex resume id"
        )


if __name__ == "__main__":
    unittest.main()
