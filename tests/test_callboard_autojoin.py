from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from io import StringIO
from pathlib import Path
from subprocess import CompletedProcess
import json
import unittest
from unittest.mock import ANY, call, patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "bin" / "callboard-autojoin"
loader = SourceFileLoader("callboard_autojoin", str(SCRIPT))
autojoin = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(autojoin)

HOME = Path("/Users/someone")


class ProjectAndHandle(unittest.TestCase):
    def test_the_project_is_the_origin_repository_name(self):
        checkout = HOME / "wrksp/flowlab/backend2"
        self.assertEqual(autojoin.repo_name("git@github.com:me/flowlab-backend.git", checkout), "flowlab-backend")
        self.assertEqual(autojoin.repo_name("https://github.com/me/Shortcut.Kit", checkout), "shortcut-kit")

    def test_a_checkout_without_origin_is_named_after_its_folder_without_digits(self):
        self.assertEqual(autojoin.repo_name(None, HOME / "wrksp/cadet/pack1"), "pack")
        self.assertEqual(autojoin.default_handle("pack", HOME / "wrksp/cadet/pack1"), "pack1")

    def test_the_handle_adds_the_folder_digits(self):
        self.assertEqual(autojoin.default_handle("callboard", HOME / "wrksp/callboard/dev2"), "callboard2")
        self.assertEqual(autojoin.default_handle("callboard", HOME / "wrksp/all/callboard"), "callboard")

    def test_scratch_and_external_checkouts_have_no_channel(self):
        self.assertFalse(autojoin.has_channel(HOME / "wrksp/_scratch/agent-comms", HOME))
        self.assertTrue(autojoin.has_channel(HOME / "wrksp/all/slimemold", HOME))


class SuffixedHandles(unittest.TestCase):
    def test_bound_handles_move_selection_to_the_next_suffix(self):
        self.assertEqual(next(autojoin.suffixed_handles("app1", {"app1", "app1-2"})), "app1-3")


class OwnHandle(unittest.TestCase):
    def test_a_handle_routed_to_this_session_is_found(self):
        participants = [{"handle": "x", "route": "other"}, {"handle": "mine", "route": "s1"}]
        self.assertEqual(autojoin.own_handle(participants, {"session_id": "s1", "agent": None}), "mine")

    def test_a_handle_routed_to_this_agent_name_is_found(self):
        participants = [{"handle": "builder", "route": "builder"}]
        self.assertEqual(autojoin.own_handle(participants, {"session_id": "s9", "agent": "builder"}), "builder")


class Autojoin(unittest.TestCase):
    def test_worker_checkout_leaves_registration_to_the_dispatcher(self):
        cwd = "/w/spore-0123456789abcdef0123456789abcdef"
        with patch.object(autojoin, "run", side_effect=AssertionError("unexpected command")) as run:
            note = autojoin.autojoin(cwd, HOME)
        self.assertEqual(note, "The dispatcher assigns this session's handle.")
        run.assert_not_called()

    def test_similar_checkout_names_still_join(self):
        who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": []}), "")
        success = CompletedProcess([], 0, "", "")
        cases = (
            ("spore-123", "app123"),
            ("spore-" + "a" * 31 + "g", "app"),
            ("spore-" + "a" * 32 + "-copy", "app"),
        )
        for name, handle in cases:
            checkout = HOME / "wrksp" / name
            with (
                self.subTest(name=name),
                patch.object(autojoin, "wait_for_session", return_value={"session_id": "s", "agent": None}),
                patch.object(autojoin, "checkout_of", return_value=(checkout, "https://example.org/app.git")),
                patch.object(autojoin, "run", side_effect=[who, success, success]),
            ):
                self.assertEqual(
                    autojoin.autojoin(str(checkout), HOME),
                    f"This session joined callboard as `{handle}` and joined its project channel `group:app`.",
                )

    def test_a_restarted_session_that_is_away_comes_back(self):
        participants = [{"handle": "app", "kind": "agent", "route": "app-agent", "away": {"note": "lunch"}}]
        who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": participants}), "")
        back = CompletedProcess([], 0, "", "")
        with (
            patch.object(autojoin, "wait_for_session", return_value={"session_id": "s", "agent": "app-agent"}),
            patch.object(autojoin, "run", side_effect=[who, back]) as run,
        ):
            note = autojoin.autojoin("/w/app", HOME)
        self.assertEqual(run.call_args_list[1], call(["callboard", "back", "--as", "app"], cwd="/w/app"))
        self.assertIn("ran `callboard back`", note)

    def test_a_failed_back_tells_the_session_to_run_it(self):
        participants = [{"handle": "app", "kind": "agent", "route": "app-agent", "away": {"note": "lunch"}}]
        who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": participants}), "")
        back = CompletedProcess([], 1, "", "schema_too_new")
        with (
            patch.object(autojoin, "wait_for_session", return_value={"session_id": "s", "agent": "app-agent"}),
            patch.object(autojoin, "run", side_effect=[who, back]),
        ):
            note = autojoin.autojoin("/w/app", HOME)
        self.assertIn("`callboard back` failed (schema_too_new); run `callboard back` yourself.", note)

    def test_a_restarted_session_that_is_not_away_just_reports_its_handle(self):
        participants = [{"handle": "app", "kind": "agent", "route": "app-agent", "away": None}]
        who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": participants}), "")
        with (
            patch.object(autojoin, "wait_for_session", return_value={"session_id": "s", "agent": "app-agent"}),
            patch.object(autojoin, "run", side_effect=[who]) as run,
        ):
            note = autojoin.autojoin("/w/app", HOME)
        self.assertEqual(note, "This session is on callboard as `app`.")
        self.assertEqual(run.call_count, 1)

    def test_a_failed_or_unsupported_help_check_skips_a_held_handle(self):
        checkout = HOME / "wrksp/app"
        cwd = str(checkout)
        participants = [{"handle": "app", "kind": "agent", "route": "previous-session"}]
        who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": participants}), "")
        success = CompletedProcess([], 0, "", "")

        cases = [
            CompletedProcess([], 0, "options:\n  --replace-route-unchecked ROUTE\n", ""),
            CompletedProcess([], 0, "options:\n  --json\n", ""),
            CompletedProcess([], 1, "options:\n  --replace-route ROUTE\n", "failed"),
            CompletedProcess([], 127, "", "timed out"),
        ]
        session = {"session_id": "new-session", "agent": None}
        for help_result in cases:
            with (
                self.subTest(help_result=help_result),
                patch.object(autojoin, "wait_for_session", return_value=session),
                patch.object(autojoin, "checkout_of", return_value=(checkout, None)),
                patch.object(autojoin, "run", side_effect=[who, help_result, success, success]) as run,
                patch.object(autojoin.time, "monotonic", side_effect=[100.0, 100.0, 102.0]),
            ):
                self.assertEqual(
                    autojoin.autojoin(cwd, HOME),
                    "This session joined callboard as `app-2` and joined its project channel `group:app`.",
                )
                self.assertEqual(
                    run.call_args_list,
                    [
                        call(["callboard", "who", "--json"], cwd=cwd),
                        call(["callboard", "join", "--help"], cwd=cwd, timeout=2.0),
                        call(["callboard", "join", "app-2", "--json"], cwd=cwd, timeout=8.0),
                        call(["callboard", "group", "join", "app"]),
                    ],
                )

    def test_a_compatible_cli_decides_whether_a_held_default_can_be_joined(self):
        checkout = HOME / "wrksp/app"
        cwd = str(checkout)
        session = {"session_id": "new-session", "agent": None}
        participants = [{"handle": "app", "kind": "agent", "route": "previous-session"}]
        who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": participants}), "")
        help_result = CompletedProcess([], 0, "options:\n  \x1b[36m--replace-route\x1b[0m ROUTE\n", "")
        success = CompletedProcess([], 0, "", "")
        error = {"code": "handle_taken", "message": "handle 'app' current route is previous-session"}
        conflict = CompletedProcess([], 1, json.dumps({"status": "error", "error": error}), "")
        for chosen, attempted, joins in (
            ("app", ("app",), [success]),
            ("app-2", ("app", "app-2"), [conflict, success]),
        ):
            with (
                self.subTest(chosen=chosen),
                patch.object(autojoin, "wait_for_session", return_value=session),
                patch.object(autojoin, "checkout_of", return_value=(checkout, None)),
                patch.object(autojoin, "run", side_effect=[who, help_result, *joins, success]) as run,
            ):
                self.assertEqual(
                    autojoin.autojoin(cwd, HOME),
                    f"This session joined callboard as `{chosen}` and joined its project channel `group:app`.",
                )
                self.assertEqual(
                    run.call_args_list,
                    [
                        call(["callboard", "who", "--json"], cwd=cwd),
                        call(["callboard", "join", "--help"], cwd=cwd, timeout=ANY),
                        *(
                            call(["callboard", "join", handle, "--json"], cwd=cwd, timeout=ANY)
                            for handle in attempted
                        ),
                        call(["callboard", "group", "join", "app"]),
                    ],
                )

    def test_human_and_route_less_agent_handles_get_different_defaults(self):
        checkout = HOME / "wrksp/app"
        cwd = str(checkout)
        session = {"session_id": "new-session", "agent": None}
        success = CompletedProcess([], 0, "", "")
        for kind, chosen in (("human", "app-2"), ("agent", "app")):
            participants = [{"handle": "app", "kind": kind, "route": None}]
            who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": participants}), "")
            with (
                self.subTest(kind=kind),
                patch.object(autojoin, "wait_for_session", return_value=session),
                patch.object(autojoin, "checkout_of", return_value=(checkout, None)),
                patch.object(autojoin, "run", side_effect=[who, success, success]) as run,
            ):
                self.assertEqual(
                    autojoin.autojoin(cwd, HOME),
                    f"This session joined callboard as `{chosen}` and joined its project channel `group:app`.",
                )
                self.assertEqual(
                    run.call_args_list,
                    [
                        call(["callboard", "who", "--json"], cwd=cwd),
                        call(["callboard", "join", chosen, "--json"], cwd=cwd, timeout=ANY),
                        call(["callboard", "group", "join", "app"]),
                    ],
                )

    def test_an_unlisted_reservation_uses_the_next_suffix(self):
        checkout = HOME / "wrksp/app"
        cwd = str(checkout)
        session = {"session_id": "new-session", "agent": None}
        who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": []}), "")
        error = {"code": "handle_taken", "message": "handle 'app' current route is previous-session"}
        conflict = CompletedProcess([], 1, json.dumps({"status": "error", "error": error}), "")
        success = CompletedProcess([], 0, "", "")

        with (
            patch.object(autojoin, "wait_for_session", return_value=session),
            patch.object(autojoin, "checkout_of", return_value=(checkout, None)),
            patch.object(autojoin, "run", side_effect=[who, conflict, success, success]) as run,
            patch.object(autojoin.time, "monotonic", side_effect=[100.0, 100.0, 101.0]),
        ):
            self.assertEqual(
                autojoin.autojoin(cwd, HOME),
                "This session joined callboard as `app-2` and joined its project channel `group:app`.",
            )
            self.assertEqual(
                run.call_args_list,
                [
                    call(["callboard", "who", "--json"], cwd=cwd),
                    call(["callboard", "join", "app", "--json"], cwd=cwd, timeout=10.0),
                    call(["callboard", "join", "app-2", "--json"], cwd=cwd, timeout=9.0),
                    call(["callboard", "group", "join", "app"]),
                ],
            )

    def test_a_join_failure_is_reported_when_it_cannot_advance(self):
        checkout = HOME / "wrksp/app"
        cwd = str(checkout)
        session = {"session_id": "new-session", "agent": None}
        who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": []}), "")
        cases = [
            ("store_unavailable", "cannot open the store", [100.0, 100.0]),
            ("handle_taken", "handle 'app' current route is previous-session", [100.0, 100.0, 110.0]),
        ]
        for code, message, times in cases:
            error = {"code": code, "message": message}
            failed = CompletedProcess([], 1, json.dumps({"status": "error", "error": error}), "")
            with (
                self.subTest(code=code),
                patch.object(autojoin, "wait_for_session", return_value=session),
                patch.object(autojoin, "checkout_of", return_value=(checkout, None)),
                patch.object(autojoin, "run", side_effect=[who, failed]) as run,
                patch.object(autojoin.time, "monotonic", side_effect=times),
            ):
                self.assertEqual(autojoin.autojoin(cwd, HOME), f"`callboard join app` failed: {message}")
                self.assertEqual(
                    run.call_args_list,
                    [
                        call(["callboard", "who", "--json"], cwd=cwd),
                        call(["callboard", "join", "app", "--json"], cwd=cwd, timeout=10.0),
                    ],
                )

    def test_a_named_agent_outside_a_checkout_joins_without_a_channel(self):
        who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": []}), "")
        success = CompletedProcess([], 0, "", "")
        with (
            patch.object(autojoin, "wait_for_session", return_value={"session_id": "s", "agent": "app-lead"}),
            patch.object(autojoin, "checkout_of", return_value=None),
            patch.object(autojoin, "run", side_effect=[who, success]) as run,
        ):
            self.assertEqual(
                autojoin.autojoin("/w/repos", HOME),
                "This session joined callboard as `app-lead` and has no project channel here.",
            )
        self.assertEqual(
            run.call_args_list,
            [
                call(["callboard", "who", "--json"], cwd="/w/repos"),
                call(["callboard", "join", "app-lead", "--json"], cwd="/w/repos", timeout=ANY),
            ],
        )

    def test_a_named_agent_in_a_checkout_joins_the_project_channel(self):
        who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": []}), "")
        success = CompletedProcess([], 0, "", "")
        with (
            patch.object(autojoin, "wait_for_session", return_value={"session_id": "s", "agent": "app-lead"}),
            patch.object(autojoin, "checkout_of", return_value=(HOME / "wrksp/app", None)),
            patch.object(autojoin, "run", side_effect=[who, success, success]),
        ):
            self.assertEqual(
                autojoin.autojoin("/w/app", HOME),
                "This session joined callboard as `app-lead` and joined its project channel `group:app`.",
            )

    def test_an_unnamed_session_outside_a_checkout_does_not_join(self):
        who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": []}), "")
        with (
            patch.object(autojoin, "wait_for_session", return_value={"session_id": "s", "agent": None}),
            patch.object(autojoin, "checkout_of", return_value=None),
            patch.object(autojoin, "run", side_effect=[who]),
        ):
            self.assertEqual(
                autojoin.autojoin("/w/repos", HOME),
                "This folder is not a git checkout, so the session did not join callboard.",
            )

    def test_a_named_agent_whose_handle_is_held_joins_nothing(self):
        held = (
            "`app-lead` is this agent's own handle, but someone else holds it, so this session did not "
            "join callboard. Do not join under another handle; report the conflict."
        )
        guarded = CompletedProcess([], 0, "options:\n  --replace-route ROUTE\n", "")
        unguarded = CompletedProcess([], 0, "options:\n  --json\n", "")
        error = {"code": "handle_taken", "message": "current route is other"}
        conflict = CompletedProcess([], 1, json.dumps({"status": "error", "error": error}), "")
        for kind, route, results, note in (
            ("human", None, [], held),
            ("agent", "other", [unguarded], held),
            ("agent", "other", [guarded, conflict], f"{held} Callboard said: current route is other"),
        ):
            participants = [{"handle": "app-lead", "kind": kind, "route": route}]
            who = CompletedProcess([], 0, json.dumps({"status": "ok", "participants": participants}), "")
            with (
                self.subTest(kind=kind, results=results),
                patch.object(autojoin, "wait_for_session", return_value={"session_id": "s", "agent": "app-lead"}),
                patch.object(autojoin, "checkout_of", return_value=None),
                patch.object(autojoin, "run", side_effect=[who, *results]),
            ):
                self.assertEqual(autojoin.autojoin("/w/repos", HOME), note)


class Output(unittest.TestCase):
    def test_claude_and_codex_show_the_note_to_the_user_and_the_model(self):
        for harness in ("claude", "codex"):
            with self.subTest(harness=harness):
                out = json.loads(autojoin.hook_output("joined", harness))
                self.assertEqual(out["systemMessage"], "Callboard: joined")
                self.assertEqual(out["hookSpecificOutput"]["additionalContext"], "Callboard: joined")

    def test_an_unknown_harness_gets_plain_text(self):
        self.assertEqual(autojoin.hook_output("joined", None), "Callboard: joined")

    def test_the_hook_cwd_comes_from_stdin(self):
        self.assertEqual(autojoin.hook_cwd(json.dumps({"cwd": "/w/app"})), "/w/app")

    def test_antigravity_gets_an_injected_system_message(self):
        out = json.loads(autojoin.hook_output("joined", "antigravity"))
        self.assertEqual(out, {"injectSteps": [{"systemMessage": {"systemMessage": "Callboard: joined"}}]})

    def test_antigravity_hook_names_its_conversation_for_bellhop(self):
        stdin = json.dumps({"conversationId": "c-1", "cwd": "/w/app"})
        env = autojoin.hook_env(stdin, {"AGENT_HARNESS": "antigravity"})
        self.assertEqual(env["ANTIGRAVITY_CONVERSATION_ID"], "c-1")

    def test_antigravity_hook_keeps_a_conversation_id_agy_already_set(self):
        stdin = json.dumps({"conversationId": "c-1"})
        env = autojoin.hook_env(stdin, {"AGENT_HARNESS": "antigravity", "ANTIGRAVITY_CONVERSATION_ID": "c-0"})
        self.assertEqual(env["ANTIGRAVITY_CONVERSATION_ID"], "c-0")

    def test_codex_worker_start_and_replacements_keep_manual_join_guarded(self):
        cases = [("startup", "original"), *(
            (source, "replacement") for source in ("startup", "resume", "fork", "clear", "compact")
        )]
        for source, session in cases:
            with (
                self.subTest(source=source, session=session),
                patch.dict(autojoin.os.environ, {"SLIMEMOLD_CODEX_SPORE_STARTUP": "1"}),
                patch("sys.argv", ["callboard-autojoin", "--codex-hook"]),
                patch("sys.stdin", StringIO(json.dumps({
                    "source": source, "session_id": session, "cwd": "/w/spore-0123456789abcdef0123456789abcdef",
                }))),
                patch("sys.stdout", new_callable=StringIO) as stdout,
                patch.object(autojoin, "autojoin") as plain_join,
            ):
                self.assertEqual(autojoin.main(), 0)
                output = json.loads(stdout.getvalue())
                note = output["systemMessage"]
                self.assertIn("cannot verify the original Codex thread", note)
                self.assertIn("On the original dispatch's first turn", note)
                self.assertIn("`bellhop whoami --json` and `callboard who`", note)
                self.assertIn("`callboard join HANDLE` in the shell", note)
                self.assertIn("neither this session nor the assigned handle is registered", note)
                self.assertIn("startup check before planning", note)
                self.assertIn("Tell the dispatcher and wait", note)
                self.assertEqual(output["hookSpecificOutput"]["additionalContext"], note)
                plain_join.assert_not_called()

    def test_claude_hook_keeps_its_normal_join_with_an_inherited_codex_marker(self):
        with (
            patch.dict(autojoin.os.environ, {"SLIMEMOLD_CODEX_SPORE_STARTUP": "1", "AGENT_HARNESS": "claude"}),
            patch("sys.argv", ["callboard-autojoin"]),
            patch("sys.stdin", StringIO('{"cwd": "/w/app"}')),
            patch("sys.stdout", new_callable=StringIO) as stdout,
            patch.object(autojoin, "autojoin", return_value="joined") as join,
        ):
            self.assertEqual(autojoin.main(), 0)
            self.assertEqual(json.loads(stdout.getvalue())["systemMessage"], "Callboard: joined")
            join.assert_called_once_with("/w/app", Path.home())


if __name__ == "__main__":
    unittest.main()
