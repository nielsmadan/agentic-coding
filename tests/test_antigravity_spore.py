import json
import os
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fleet import antigravity_spore as agy


ORIGINAL = "49b584e4-0b10-4f90-b2ab-adc5e7477cc8"
LATER = "3d3f57c4-26a6-4279-8db0-2df6dfb0d1cb"
HANDLE = "spore-fc0813c605814adda42b2841da123f04"
STARTED = "2026-12-22T23:00:00Z"


class AntigravityStartupTest(unittest.TestCase):
    def setUp(self):
        parent = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = parent / "antigravity"
        self.home.mkdir()
        self.role_file = parent / f"{HANDLE}.md"
        self.role_file.write_text("Fleet role")
        self.new_launch()

    def new_launch(self, origin=None):
        with patch.object(agy, "process_start", return_value=STARTED):
            self.initial, self.slot = agy.prepare_startup(
                self.role_file, "Fleet role", "First task", self.home, self.home.parent, origin
            )
        self.env = {"HOME": str(self.home), agy.STARTUP_FILE: str(self.slot)}

    def managed_launch(self, *, linked_clock=False):
        state = self.home.parent / "state"
        directory = state / "slimemold/clock/attempt-origins"
        directory.mkdir(mode=0o700, parents=True)
        if linked_clock:
            clock = directory.parent
            target = state / "clock target"
            clock.rename(target)
            clock.symlink_to(target, target_is_directory=True)
            directory = target / directory.name
        attempt = HANDLE.removeprefix("spore-")
        destination = directory / f"{attempt}.json"
        metadata = dict(zip(agy.ORIGIN_KEYS, (attempt, attempt, HANDLE, str(destination))))
        self.new_launch(agy.managed_origin(metadata, self.role_file, state))
        return attempt, destination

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
        return {"protocol": 1, "problems": [], "sessions": [{
            "protocol": 1,
            "agent": "antigravity",
            "event": "SessionStart",
            "running": True,
            "remoteHost": None,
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

    def test_origin_ack_rejects_conflicting_or_malformed_records(self):
        _, destination = self.managed_launch()
        startup = agy.read_private_record(self.slot)
        ready = destination.with_suffix(".ready.json")
        ack = destination.with_suffix(".ack.json")
        cases = (
            ("conflicting phase", lambda record: json.dumps(record | {"phase_nonce": "0" * 32}), "does not match"),
            ("boolean version", lambda record: json.dumps(record | {"schema_version": True}), "does not match"),
            ("duplicate field", lambda record: json.dumps(record)[:-1] + ', "schema_version": 1}', "invalid"),
            ("oversized", lambda record: json.dumps(record) + ' ' * 4096, "too large"),
        )
        for case, encode, diagnostic in cases:
            with self.subTest(case=case):
                deadline = agy.OriginAckDeadline(int(time.time()) + 8, time.monotonic_ns() + 8_000_000_000)
                def acknowledge(_):
                    with ack.open("w", encoding="utf-8") as stream:
                        os.fchmod(stream.fileno(), 0o600)
                        stream.write(encode(json.loads(ready.read_text())))

                with patch.object(agy.time, "sleep", side_effect=acknowledge):
                    with self.assertRaisesRegex(ValueError, diagnostic):
                        agy.wait_for_origin_ack(startup["origin"], startup, deadline)
                self.assertEqual(sorted(path.name for path in destination.parent.iterdir()), [ack.name, ready.name])
                ack.unlink()
                ready.unlink()

    def test_origin_ack_preserves_existing_destination(self):
        _, destination = self.managed_launch()
        startup = agy.read_private_record(self.slot)
        ack = destination.with_suffix(".ack.json")
        ack.write_text("existing acknowledgement")
        deadline = agy.OriginAckDeadline(int(time.time()) + 8, time.monotonic_ns() + 8_000_000_000)
        with self.assertRaisesRegex(ValueError, "handoff file already exists"):
            agy.wait_for_origin_ack(startup["origin"], startup, deadline)
        self.assertEqual(list(destination.parent.iterdir()), [ack])
        self.assertEqual(ack.read_text(), "existing acknowledgement")

    def test_origin_ack_late_echo_holds_at_either_clock_limit(self):
        _, destination = self.managed_launch()
        startup = agy.read_private_record(self.slot)
        ready = destination.with_suffix(".ready.json")
        ack = destination.with_suffix(".ack.json")
        original_slots = list(self.home.glob(f"{agy.STARTUP_PREFIX}*"))
        for clock in ("wall", "monotonic"):
            with self.subTest(clock=clock):
                deadline = agy.OriginAckDeadline(50, 20 * agy.NS_PER_SECOND)
                wall_ns = 49 * agy.NS_PER_SECOND
                monotonic_ns = 19 * agy.NS_PER_SECOND

                def late_ack(_):
                    nonlocal wall_ns, monotonic_ns
                    with ack.open("w", encoding="utf-8") as stream:
                        os.fchmod(stream.fileno(), 0o600)
                        stream.write(ready.read_text())
                    if clock == "wall":
                        wall_ns = 50 * agy.NS_PER_SECOND
                    else:
                        wall_ns -= agy.NS_PER_SECOND
                        monotonic_ns = 20 * agy.NS_PER_SECOND

                with (
                    patch.object(agy, "process_start", return_value=STARTED),
                    patch.object(agy.time, "time_ns", side_effect=lambda: wall_ns),
                    patch.object(agy.time, "monotonic_ns", side_effect=lambda: monotonic_ns),
                    patch.object(agy.time, "sleep", side_effect=late_ack),
                    self.assertRaisesRegex(ValueError, "acknowledgement deadline expired"),
                ):
                    agy.prepare_startup(
                        self.role_file, "Fleet role", "First task", self.home,
                        self.home.parent, startup["origin"], ack_deadline=deadline,
                    )
                self.assertEqual(list(self.home.glob(f"{agy.STARTUP_PREFIX}*")), original_slots)
                self.assertEqual(sorted(path.name for path in destination.parent.iterdir()), [ack.name, ready.name])
                ack.unlink()
                ready.unlink()

    def test_resumed_root_with_retained_old_input_cannot_join(self):
        resumed = self.native_event()
        self.new_launch()
        with patch.object(agy, "command_json") as command:
            self.assertEqual(agy.startup_message(resumed, self.env), agy.HOLD)
            command.assert_not_called()

    def test_same_process_replacement_after_unverified_root_cannot_join(self):
        with patch.object(
            agy, "command_json", return_value={"protocol": 1, "problems": [], "sessions": []}
        ) as command:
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

    def test_publishes_managed_origin_before_claim_and_keeps_it_on_refusal(self):
        attempt, destination = self.managed_launch()
        event = self.native_event()
        receipt = {
            "schema_version": 1,
            "attempt_id": attempt,
            "handle": HANDLE,
            "harness": "antigravity",
            "launch_id": attempt,
            "process": {"pid": os.getpid(), "started_at": 1797980400},
            "native_session_id": ORIGINAL,
        }

        def response(args, env):
            if args == [agy.HLS, "sessions", "--json"]:
                return self.snapshot(event)
            self.assertEqual(args, ["callboard", "join", HANDLE, "--native-session", ORIGINAL, "--json"])
            self.assertEqual(json.loads(destination.read_text()), receipt)
            self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)
            raise subprocess.CalledProcessError(2, args)

        with patch.object(agy, "command_json", side_effect=response) as command:
            note = agy.startup_message(event, self.env)
            self.assertIn("registration could not be confirmed", note)
            self.assertEqual(agy.startup_message(self.native_event(LATER), self.env), agy.HOLD)
            self.assertEqual(command.call_count, 2)
        self.assertEqual(json.loads(destination.read_text()), receipt)
        self.assertEqual(list(destination.parent.iterdir()), [destination])

    def test_confirmed_managed_claim_injects_role_with_exact_receipt_mode(self):
        _, destination = self.managed_launch()
        event = self.native_event()
        confirmed = {
            "schema_version": 1,
            "status": "ok",
            "displaced": [],
            "participant": {"handle": HANDLE, "kind": "agent", "route": ORIGINAL},
        }
        previous = os.umask(0o277)
        try:
            with patch.object(agy, "command_json", side_effect=[self.snapshot(event), confirmed]):
                note = agy.startup_message(event, self.env)
        finally:
            os.umask(previous)
        self.assertIn("Fleet role", note)
        self.assertIn("Wait for the dispatcher's startup check", note)
        self.assertEqual(json.loads(destination.read_text())["native_session_id"], ORIGINAL)
        self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)

    def test_managed_origin_conflict_preserves_existing_record(self):
        _, destination = self.managed_launch()
        destination.write_text("existing receipt\n")
        event = self.native_event()
        with patch.object(agy, "command_json", return_value=self.snapshot(event)) as command:
            self.assertEqual(agy.startup_message(event, self.env), agy.HOLD)
            command.assert_called_once_with([agy.HLS, "sessions", "--json"], self.env)
        self.assertEqual(destination.read_text(), "existing receipt\n")
        self.assertEqual(list(destination.parent.iterdir()), [destination])

    def test_managed_origin_refuses_directory_replacement(self):
        _, destination = self.managed_launch()
        directory = destination.parent
        pinned = directory.with_suffix(".pinned")
        directory.rename(pinned)
        directory.mkdir(mode=0o700)
        event = self.native_event()
        with patch.object(agy, "command_json", return_value=self.snapshot(event)) as command:
            self.assertEqual(agy.startup_message(event, self.env), agy.HOLD)
            command.assert_called_once_with([agy.HLS, "sessions", "--json"], self.env)
        self.assertEqual(list(directory.iterdir()), [])
        self.assertEqual(list(pinned.iterdir()), [])

    def test_managed_origin_holds_claim_when_directory_moves_during_publication(self):
        _, destination = self.managed_launch()
        directory = destination.parent
        moved = directory.with_suffix(".moved")
        link = os.link

        def link_then_move(*args, **kwargs):
            link(*args, **kwargs)
            directory.rename(moved)
            directory.mkdir(mode=0o700)

        event = self.native_event()
        with (
            patch.object(agy.os, "link", side_effect=link_then_move),
            patch.object(agy, "command_json", return_value=self.snapshot(event)) as command,
        ):
            self.assertEqual(agy.startup_message(event, self.env), agy.HOLD)
            command.assert_called_once_with([agy.HLS, "sessions", "--json"], self.env)
        self.assertEqual(list(directory.iterdir()), [])
        self.assertEqual(json.loads((moved / destination.name).read_text())["native_session_id"], ORIGINAL)

    def test_managed_origin_holds_claim_when_linked_clock_changes_during_publication(self):
        _, destination = self.managed_launch(linked_clock=True)
        clock = self.home.parent / "state/slimemold/clock"
        target = self.home.parent / "state/replacement clock"
        other_origins = target / "attempt-origins"
        other_origins.mkdir(mode=0o700, parents=True)
        link = os.link

        def link_then_retarget(*args, **kwargs):
            link(*args, **kwargs)
            clock.unlink()
            clock.symlink_to(target, target_is_directory=True)

        event = self.native_event()
        with (
            patch.object(agy.os, "link", side_effect=link_then_retarget),
            patch.object(agy, "command_json", return_value=self.snapshot(event)) as command,
        ):
            self.assertEqual(agy.startup_message(event, self.env), agy.HOLD)
            command.assert_called_once_with([agy.HLS, "sessions", "--json"], self.env)
        self.assertEqual(json.loads(destination.read_text())["native_session_id"], ORIGINAL)
        self.assertEqual(list(other_origins.iterdir()), [])

    def test_managed_origin_requires_complete_local_hls_evidence(self):
        _, destination = self.managed_launch()
        origin = agy.read_private_record(self.slot)["origin"]
        for case in ("problems", "missing problems", "remote", "missing host"):
            with self.subTest(case=case):
                self.new_launch(origin)
                event = self.native_event()
                snapshot = self.snapshot(event)
                if case == "problems":
                    snapshot["problems"] = [{"message": "unreadable ledger"}]
                elif case == "missing problems":
                    del snapshot["problems"]
                elif case == "remote":
                    snapshot["sessions"][0]["remoteHost"] = "fixture.remote"
                else:
                    del snapshot["sessions"][0]["remoteHost"]
                with patch.object(agy, "command_json", return_value=snapshot) as command:
                    self.assertEqual(agy.startup_message(event, self.env), agy.HOLD)
                    command.assert_called_once_with([agy.HLS, "sessions", "--json"], self.env)
                self.assertEqual(list(destination.parent.iterdir()), [])

    def test_settings_link_outside_home_is_refused(self):
        settings = self.home / ".gemini/antigravity-cli/settings.json"
        settings.parent.mkdir(parents=True)
        settings.symlink_to(self.home.parent / "settings.json")
        with self.assertRaisesRegex(ValueError, "configuration trees must stay"):
            agy.isolated_home(str(self.home), self.home.parent)


if __name__ == "__main__":
    unittest.main()
