import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fleet import antigravity_spore as agy


ORIGINAL = "49b584e4-0b10-4f90-b2ab-adc5e7477cc8"
LATER = "3d3f57c4-26a6-4279-8db0-2df6dfb0d1cb"
HANDLE = "spore-fc0813c605814add42b2841da123f04"
STARTED = "2026-12-22T23:00:00Z"


class AntigravityStartupTest(unittest.TestCase):
    def setUp(self):
        parent = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = parent / "antigravity"
        self.home.mkdir()
        self.role_file = parent / f"{HANDLE}.md"
        self.role_file.write_text("Fleet role")
        self.new_launch()

    def new_launch(self):
        with patch.object(agy, "process_start", return_value=STARTED):
            self.initial, self.slot = agy.prepare_startup(
                self.role_file, "Fleet role", "First task", self.home, self.home.parent
            )
        self.env = {"HOME": str(self.home), agy.STARTUP_FILE: str(self.slot)}

    def native_event(self, conversation=ORIGINAL):
        transcript = self.home / ".gemini/antigravity-cli/brain" / conversation
        return {
            "hookEventName": "SessionStart",
            "conversationId": conversation,
            "rootConversationId": conversation,
            "transcriptPath": str(transcript / ".system_generated/logs/transcript.jsonl"),
            "lastUserInput": self.initial,
        }

    def snapshot(self, event):
        return {"protocol": 1, "sessions": [{
            "protocol": 1,
            "agent": "antigravity",
            "event": "SessionStart",
            "running": True,
            "process": {"pid": os.getpid(), "startedAt": STARTED},
            "session": {"id": event["conversationId"], "transcriptPath": event["transcriptPath"]},
        }]}

    def test_exact_fresh_root_joins_once_and_injects_role(self):
        event = self.native_event()
        join_reply = {"schema_version": 1, "status": "ok", "displaced": [], "participant": {
            "handle": HANDLE, "kind": "agent", "route": ORIGINAL,
        }}
        def response(args, env):
            if args == [agy.HLS, "sessions", "--json"]:
                return self.snapshot(event)
            record = json.loads(self.slot.with_suffix(".root.json").read_text())
            self.assertEqual(record, {"schema_version": 1, "handle": HANDLE, "native_session_id": ORIGINAL,
                                      "pid": os.getpid(), "started_at": STARTED})
            return join_reply

        with patch.object(agy, "command_json", side_effect=response) as command:
            note = agy.startup_message(event, self.env)
            self.assertIn("Fleet role", note)
            self.assertIn("startup check before planning", note)
            self.assertEqual(command.call_args.args[0],
                             ["callboard", "join", HANDLE, "--native-session", ORIGINAL, "--json"])
            self.assertEqual(command.call_args.args[1]["ANTIGRAVITY_CONVERSATION_ID"], ORIGINAL)
            self.assertEqual(agy.startup_message(event, self.env), agy.HOLD)
            self.assertEqual(agy.startup_message(self.native_event(LATER), self.env), agy.HOLD)
            self.assertEqual(command.call_count, 2)

    def test_replacement_after_missed_first_event_cannot_join(self):
        later = {**self.native_event(LATER), "lastUserInput": "Another task"}
        with patch.object(agy, "command_json") as command:
            self.assertEqual(agy.startup_message(later, self.env), agy.HOLD)
            self.assertEqual(agy.startup_message(self.native_event(), self.env), agy.HOLD)
            command.assert_not_called()

    def test_resumed_root_with_retained_old_input_cannot_join(self):
        resumed = self.native_event()
        self.new_launch()
        with patch.object(agy, "command_json") as command:
            self.assertEqual(agy.startup_message(resumed, self.env), agy.HOLD)
            command.assert_not_called()

    def test_same_process_replacement_after_unverified_root_cannot_join(self):
        with patch.object(agy, "command_json", return_value={"protocol": 1, "sessions": []}) as command:
            self.assertEqual(agy.startup_message(self.native_event(), self.env), agy.HOLD)
            self.assertEqual(agy.startup_message(self.native_event(LATER), self.env), agy.HOLD)
            command.assert_called_once()

    def test_child_does_not_consume_original_handoff(self):
        child = {**self.native_event(LATER), "rootConversationId": ORIGINAL}
        with patch.object(agy, "command_json") as command:
            self.assertIsNone(agy.startup_message(child, self.env))
            self.assertEqual(json.loads(self.slot.read_text())["initial_digest"], agy.digest(self.initial))
            command.assert_not_called()

    def test_matching_id_with_wrong_process_generation_cannot_join(self):
        event = self.native_event()
        snapshot = self.snapshot(event)
        snapshot["sessions"][0]["process"]["startedAt"] = "2026-12-22T22:00:00Z"
        with patch.object(agy, "command_json", return_value=snapshot) as command:
            self.assertEqual(agy.startup_message(event, self.env), agy.HOLD)
            command.assert_called_once()

    def test_ambiguous_hls_route_cannot_join(self):
        for case in ("second-root", "duplicate-route", "wrong-transcript"):
            with self.subTest(case=case):
                self.new_launch()
                event = self.native_event()
                snapshot = self.snapshot(event)
                if case == "second-root":
                    snapshot["sessions"] += self.snapshot(self.native_event(LATER))["sessions"]
                elif case == "duplicate-route":
                    duplicate = self.snapshot(event)["sessions"][0]
                    duplicate["process"]["pid"] += 1
                    snapshot["sessions"].append(duplicate)
                else:
                    snapshot["sessions"][0]["session"]["transcriptPath"] = "/wrong/transcript.jsonl"
                with patch.object(agy, "command_json", return_value=snapshot) as command:
                    self.assertEqual(agy.startup_message(event, self.env), agy.HOLD)
                    command.assert_called_once()

    def test_unconfirmed_claim_withholds_the_role(self):
        wrong_route = {"schema_version": 1, "status": "ok", "displaced": [], "participant": {
            "handle": HANDLE, "kind": "agent", "route": LATER,
        }}
        for refusal in (wrong_route, subprocess.CalledProcessError(2, "callboard")):
            with self.subTest(refusal=refusal):
                self.new_launch()
                event = self.native_event()
                with patch.object(agy, "command_json", side_effect=[self.snapshot(event), refusal]) as command:
                    note = agy.startup_message(event, self.env)
                    self.assertIn("registration could not be confirmed", note)
                    self.assertNotIn("Fleet role", note)
                    self.assertEqual(agy.startup_message(event, self.env), agy.HOLD)
                    self.assertEqual(command.call_count, 2)

    def test_settings_link_outside_home_is_refused(self):
        settings = self.home / ".gemini/antigravity-cli/settings.json"
        settings.parent.mkdir(parents=True)
        settings.symlink_to(self.home.parent / "settings.json")
        with self.assertRaisesRegex(ValueError, "configuration trees must stay"):
            agy.isolated_home(str(self.home), self.home.parent)


if __name__ == "__main__":
    unittest.main()
