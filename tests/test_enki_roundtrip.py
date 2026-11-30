import importlib.util
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

SMOKE = Path(__file__).resolve().parents[1] / "fleet" / "smoke"
spec = importlib.util.spec_from_file_location("hello", SMOKE / "hello.py")
hello = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hello)
with patch.dict(sys.modules, {"hello": hello}):
    runner = runpy.run_path(str(SMOKE / "enki"))
reply_id = runner["reply_id"]


class EnkiRoundtripTest(unittest.TestCase):
    def test_read_challenge_is_answered_once_in_its_own_thread(self):
        parent = {
            "id": "cb_current",
            "sender": hello.OPERATOR,
            "parent_id": None,
            "body": hello.challenge("current"),
        }
        rows = [{**parent, "id": "cb_old", "body": hello.challenge("old")}, parent]
        sent = []

        def call(*args):
            if args == ("history", "@smoke-operator"):
                return {"messages": rows}
            if args[0] == "dm":
                sent.append(args)
                rows.append(
                    {
                        "id": "cb_response",
                        "sender": hello.AGENT,
                        "parent_id": args[4],
                        "body": args[2],
                    }
                )
                return {}
            self.fail(f"unexpected call: {args}")

        for _ in range(2):
            hello.perform("hello", "current", call)
        self.assertEqual(
            sent,
            [
                (
                    "dm",
                    "smoke-operator",
                    "Hello from Enki (smoke current).",
                    "--reply-to",
                    "cb_current",
                    "--no-ping",
                )
            ],
        )
        self.assertEqual(
            reply_id(rows, "cb_current", hello.answer("current")), "cb_response"
        )

    def test_only_the_operator_can_trigger_the_fixed_reply(self):
        def call(*args):
            self.assertEqual(args, ("history", "@smoke-operator"))
            return {
                "messages": [
                    {
                        "id": "cb_other",
                        "sender": "someone-else",
                        "body": hello.challenge("current"),
                    }
                ]
            }

        with self.assertRaisesRegex(ValueError, "expected one challenge"):
            hello.perform("hello", "current", call)

    def test_tools_accept_no_recipient_message_or_command_from_model(self):
        for name, args in [
            ("ready", {"recipient": "other"}),
            ("hello", {"body": "custom"}),
            ("bash", {}),
        ]:
            with self.subTest(name=name):
                response = hello.respond(
                    {
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": name, "arguments": args},
                    },
                    "current",
                    self.fail,
                )
                self.assertTrue(response["result"]["isError"])

    def test_failed_launch_still_tears_down_its_private_session(self):
        run = Path("/tmp/example-smoke")

        def call(cmd, env, **kwargs):
            if cmd[:2] == ["callboard", "join"]:
                return {}
            self.assertEqual(cmd[:3], ["bellhop", "launch", "enki"])
            raise RuntimeError("start failed at theme screen")

        stop = Mock()
        exchange = runner["exchange"]
        with (
            patch.dict(exchange.__globals__, checked_json=call, cleanup=stop),
            self.assertRaisesRegex(RuntimeError, "theme screen"),
        ):
            exchange(run, {}, "current", False)
        stop.assert_called_once_with(run / "tmux.sock")

    def test_verifier_requires_correct_parent_sender_body_and_count(self):
        row = {"id": "cb_r", "parent_id": "cb_q", "sender": hello.AGENT, "body": "pong"}
        self.assertIsNone(reply_id([row], "cb_elsewhere", "pong"))
        for invalid in (
            [row, row],
            [{**row, "sender": "someone"}],
            [{**row, "body": "different"}],
        ):
            with (
                self.subTest(invalid=invalid),
                self.assertRaisesRegex(ValueError, "exactly one fixed reply"),
            ):
                reply_id(invalid, "cb_q", "pong")
