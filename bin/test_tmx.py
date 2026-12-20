import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).with_name("tmx")
LOADER = importlib.machinery.SourceFileLoader("tmx", str(MODULE_PATH))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
tmx = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(tmx)


class StewardSessionTests(unittest.TestCase):
    def test_keeps_only_sessions_named_after_a_configured_agent(self):
        sessions = [{"name": n} for n in ("enki", "dev1", "brigid", "old")]
        agents = '{"agents": [{"agent": "enki", "configured": true}, {"agent": "brigid", "configured": true}, {"agent": "old", "configured": false}]}'
        self.assertEqual(tmx.steward_sessions(sessions, agents), [{"name": "enki"}, {"name": "brigid"}])


class SessionNameTests(unittest.TestCase):
    def test_names_the_session_after_the_parent_and_the_directory(self):
        self.assertEqual(tmx.session_name("/Users/me/wrksp/lightbooth/dev1", set()), "lightbooth-dev1")

    def test_names_a_top_level_directory_after_itself(self):
        self.assertEqual(tmx.session_name("/srv", set()), "srv")

    def test_replaces_characters_tmux_rejects(self):
        self.assertEqual(tmx.session_name("/Users/me/my.site:v2", set()), "me-my-site-v2")

    def test_numbers_a_name_that_is_taken(self):
        self.assertEqual(tmx.session_name("/x/app", {"x-app", "x-app-2"}), "x-app-3")


class ParseTests(unittest.TestCase):
    def test_parses_tmux_list_output(self):
        line = tmx.FIELD.join(["app", "1", "claude", "/Users/me/app"])
        self.assertEqual(
            tmx.parse_sessions(line + "\n"),
            [{"name": "app", "attached": True, "command": "claude", "path": "/Users/me/app"}],
        )

    def test_describe_marks_attached_and_shortens_home(self):
        session = {"name": "app", "attached": True, "command": "claude", "path": "/Users/me/app"}
        self.assertEqual(tmx.describe(session, "/Users/me"), "app *\tclaude\t~/app")


class ResumeTests(unittest.TestCase):
    def test_reads_the_directory_from_rl_dry_run(self):
        output = "dry run — nothing launched\n  directory: /Users/me/ac\n  argv: claude --resume abc\n"
        self.assertEqual(tmx.resume_directory(output), "/Users/me/ac")

    def test_dry_runs_only_when_rl_will_not_open_a_picker(self):
        self.assertTrue(tmx.knows_directory(["--last"]))
        self.assertTrue(tmx.knows_directory(["b072fd9b"]))
        self.assertFalse(tmx.knows_directory(["auth bug"]))

    def test_keeps_a_shell_open_after_the_command(self):
        self.assertEqual(
            tmx.shell_command(["rl", "resume", "--last"]),
            ["zsh", "-ic", "rl resume --last; exec zsh -i"],
        )


class ForkTests(unittest.TestCase):
    source_id = "dca53761-0ae2-4893-9bc5-fa44e8e91d2e"

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "source.jsonl"
        self.source.write_text(json.dumps({"type": "session", "id": self.source_id}) + "\n")
        self.destination = self.root / "work dir"
        self.destination.mkdir()
        self.enterContext(patch.object(tmx.tempfile, "tempdir", str(self.root)))
        self.lookup = self.enterContext(patch.object(tmx, "find_fork_session", return_value=None))

    def fork(self, *, source=None, source_id=None, directory=None):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            status = tmx.main([
                "fork", "pi", "--source-file", str(source or self.source),
                "--source-id", source_id or self.source_id, "-C", str(directory or self.destination),
            ])
        return status, json.loads(stdout.getvalue())

    def test_launch_uses_a_private_copy_after_source_path_replacement(self):
        original = self.source.read_bytes()

        def launch(name, directory, snapshot, tmux_env, deadline):
            self.source.rename(self.root / "original.jsonl")
            self.source.write_text('{"type":"session","id":"replacement"}\n')
            self.assertEqual(snapshot.read_bytes(), original)
            self.assertEqual(snapshot.parent.stat().st_mode & 0o777, 0o700)
            self.assertEqual(directory, str(self.destination))
            return "$14"

        with patch.object(tmx, "create_fork_session", side_effect=launch) as create:
            status, result = self.fork()
        self.assertEqual(status, 0)
        name = create.call_args.args[0]
        self.assertRegex(name, r"^pi-fork-[0-9a-f]{32}$")
        self.assertEqual(result, {
            "schema_version": 1, "status": "started", "harness": "pi", "source_session_id": self.source_id,
            "tmux_session": name, "tmux_target": "$14",
        })
        self.assertEqual((self.root / "original.jsonl").read_bytes(), original)

    def test_rejects_a_same_size_rewrite_of_the_open_source(self):
        with self.source.open("a") as source:
            source.write(json.dumps({
                "type": "message",
                "message": {"role": "user", "content": [{"type": "text", "text": "A" * (3 * 1024 * 1024)}]},
            }) + "\n")
        os.utime(self.source, (1_000_000, 1_000_000))
        original = self.source.stat()
        other_id = b"161c85ef-4e8b-4183-83e4-8ba595920478"
        replacement = self.source.read_bytes().replace(self.source_id.encode(), other_id).replace(b"A", b"B")
        snapshot_source = tmx.snapshot_source

        def copy_with_rewrite(path, source_id, snapshot, time_left):
            checks = 0

            def rewrite_during_copy():
                nonlocal checks
                checks += 1
                if checks == 2:
                    with self.source.open("r+b") as source:
                        source.write(replacement)
                return time_left()

            snapshot_source(path, source_id, snapshot, rewrite_during_copy)

        with (
            patch.object(tmx, "snapshot_source", side_effect=copy_with_rewrite),
            patch.object(tmx, "create_fork_session") as create,
        ):
            status, result = self.fork()
        after = self.source.stat()
        self.assertEqual((after.st_ino, after.st_size), (original.st_ino, original.st_size))
        self.assertEqual(status, 1)
        self.assertEqual(result["error"], {
            "code": "invalid_source", "message": "The Pi transcript changed while it was being copied.",
        })
        create.assert_not_called()
        self.assertEqual(list(self.root.glob("tmx-pi-fork-*")), [])

    def test_rejects_bad_sources_before_tmux(self):
        fifo = self.root / "fifo.jsonl"
        os.mkfifo(fifo)
        invalid_sources = (
            {"source": "relative.jsonl"}, {"source": self.root / "missing.jsonl"},
            {"source": self.destination}, {"source": fifo},
            {"source_id": self.source_id[:8]}, {"source_id": "161c85ef-4e8b-4183-83e4-8ba595920478"},
        )
        with patch.object(tmx, "create_fork_session") as create:
            for options in invalid_sources:
                with self.subTest(**options):
                    status, result = self.fork(**options)
                    self.assertEqual(status, 1)
                    self.assertEqual(result["error"]["code"], "invalid_source")
            self.source.write_text("invalid json\n")
            self.assertEqual(self.fork()[1]["error"]["code"], "invalid_source")
            self.source.write_text("[" * 3000 + "0" + "]" * 3000 + "\n")
            self.assertEqual(self.fork()[1]["error"]["code"], "invalid_source")
            create.assert_not_called()
        self.assertEqual(list(self.root.glob("tmx-pi-fork-*")), [])

    def test_rejects_missing_or_relative_directory_before_tmux(self):
        with patch.object(tmx, "create_fork_session") as create:
            for directory in ("relative", self.root / "missing", self.source):
                with self.subTest(directory=directory):
                    status, result = self.fork(directory=directory)
                    self.assertEqual(status, 1)
                    self.assertEqual(result["error"]["code"], "invalid_directory")
            create.assert_not_called()

    def test_rejects_header_constants_pi_would_skip_before_launching(self):
        other_id = "161c85ef-4e8b-4183-83e4-8ba595920478"
        other_header = json.dumps({"type": "session", "id": other_id})
        with patch.object(tmx, "create_fork_session") as create:
            for constant in ("NaN", "Infinity", "-Infinity"):
                with self.subTest(constant=constant):
                    self.source.write_text(
                        f'{{"type":"session","id":"{self.source_id}","value":{constant}}}\n'
                        f"{other_header}\n"
                    )
                    status, result = self.fork()
                    self.assertEqual(status, 1)
                    self.assertEqual(result["error"]["code"], "invalid_source")
            create.assert_not_called()
        self.assertEqual(list(self.root.glob("tmx-pi-fork-*")), [])

    def test_removes_snapshot_when_tmux_creation_fails(self):
        with patch.object(tmx, "create_fork_session", side_effect=subprocess.CalledProcessError(1, "tmux")):
            status, result = self.fork()
        self.assertEqual(status, 1)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error"]["code"], "launch_failed")
        self.assertEqual(list(self.root.glob("tmx-pi-fork-*")), [])

    def test_interruption_during_private_directory_creation_removes_it(self):
        create_directory = tempfile.mkdtemp

        def create_then_interrupt(*args, **kwargs):
            path = create_directory(*args, **kwargs)
            signal.raise_signal(signal.SIGTERM)
            return path

        with patch.object(tmx.tempfile, "mkdtemp", side_effect=create_then_interrupt):
            status, result = self.fork()
        self.assertEqual(status, 1)
        self.assertEqual(result["error"]["code"], "launch_failed")
        self.assertEqual(list(self.root.glob("tmx-pi-fork-*")), [])

    def test_recovers_exact_target_after_tmux_client_timeout(self):
        self.lookup.return_value = "$21"
        with patch.object(tmx, "create_fork_session", side_effect=subprocess.TimeoutExpired("tmux", 30)) as create:
            status, result = self.fork()
        name, _, snapshot, tmux_env, _ = create.call_args.args
        self.lookup.assert_called_once_with(name, tmux_env)
        self.assertEqual(status, 0)
        self.assertEqual(result["tmux_target"], "$21")
        self.assertEqual(snapshot.read_bytes(), self.source.read_bytes())

    def test_interruption_during_creation_reconciles_the_target(self):
        def interrupt_creation(*args):
            signal.raise_signal(signal.SIGTERM)

        self.lookup.return_value = "$21"
        with patch.object(tmx, "create_fork_session", side_effect=interrupt_creation):
            status, result = self.fork()
        self.assertEqual(status, 0)
        self.assertEqual(result["tmux_target"], "$21")

    def test_hangup_during_unconfirmed_creation_cancels_pending_snapshot(self):
        def hangup(*args):
            signal.raise_signal(signal.SIGHUP)

        with patch.object(tmx, "create_fork_session", side_effect=hangup) as create:
            status, result = self.fork()
        name, _, snapshot, tmux_env, _ = create.call_args.args
        self.lookup.assert_called_once_with(name, tmux_env)
        self.assertEqual(status, 1)
        self.assertEqual(result["error"]["code"], "launch_failed")
        self.assertIn(name, result["error"]["message"])
        self.assertFalse(snapshot.parent.exists())

    def test_interruption_during_output_preserves_a_known_receipt(self):
        def print_then_interrupt(message):
            print(message)
            signal.raise_signal(signal.SIGTERM)

        with (
            patch.object(tmx, "create_fork_session", return_value="$21"),
            patch.object(tmx, "print", side_effect=print_then_interrupt, create=True),
        ):
            status, result = self.fork()
        self.assertEqual(status, 0)
        self.assertEqual(result["tmux_target"], "$21")

    def test_unconfirmed_launch_preserves_a_claimed_snapshot(self):
        def claim_then_fail(name, directory, snapshot, tmux_env, deadline):
            snapshot.rename(snapshot.with_name("source-123.jsonl"))
            raise subprocess.TimeoutExpired("tmux", 30)

        with patch.object(tmx, "create_fork_session", side_effect=claim_then_fail) as create:
            status, result = self.fork()
        name, _, snapshot, _, _ = create.call_args.args
        self.assertEqual(status, 1)
        self.assertIn(name, result["error"]["message"])
        self.assertEqual(snapshot.with_name("source-123.jsonl").read_bytes(), self.source.read_bytes())

    def test_unknown_harness_is_an_argparse_error(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failure:
            tmx.main(["fork", "codex"])
        self.assertEqual(failure.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
