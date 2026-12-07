from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
import json
import unittest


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


class FreeHandle(unittest.TestCase):
    def test_a_handle_held_by_a_live_session_moves_to_the_next_suffix(self):
        participants = [
            {"handle": "app1", "kind": "agent", "route": "live-a"},
            {"handle": "app1-2", "kind": "agent", "route": "live-b"},
        ]
        self.assertEqual(autojoin.free_handle("app1", participants, {"live-a", "live-b"}), "app1-3")

    def test_a_handle_whose_session_ended_is_reused(self):
        participants = [{"handle": "app1", "kind": "agent", "route": "gone"}]
        self.assertEqual(autojoin.free_handle("app1", participants, {"live-a"}), "app1")

    def test_a_human_handle_is_never_reused(self):
        participants = [{"handle": "niels", "kind": "human", "route": None}]
        self.assertEqual(autojoin.free_handle("niels", participants, set()), "niels-2")

    def test_live_routes_include_agent_names(self):
        sessions = [{"session_id": "s1", "agent": None}, {"session_id": "s2", "agent": "builder"}]
        self.assertEqual(autojoin.live_routes(sessions), {"s1", "s2", "builder"})


class OwnHandle(unittest.TestCase):
    def test_a_handle_routed_to_this_session_is_found(self):
        participants = [{"handle": "x", "route": "other"}, {"handle": "mine", "route": "s1"}]
        self.assertEqual(autojoin.own_handle(participants, {"session_id": "s1", "agent": None}), "mine")

    def test_a_handle_routed_to_this_agent_name_is_found(self):
        participants = [{"handle": "builder", "route": "builder"}]
        self.assertEqual(autojoin.own_handle(participants, {"session_id": "s9", "agent": "builder"}), "builder")


class Output(unittest.TestCase):
    def test_devin_gets_json_context(self):
        out = json.loads(autojoin.hook_output("joined", "devin"))
        self.assertEqual(out["hookSpecificOutput"]["additionalContext"], "Callboard: joined")

    def test_claude_gets_plain_text(self):
        self.assertEqual(autojoin.hook_output("joined", None), "Callboard: joined")

    def test_the_hook_cwd_comes_from_stdin(self):
        self.assertEqual(autojoin.hook_cwd(json.dumps({"cwd": "/w/app"})), "/w/app")


if __name__ == "__main__":
    unittest.main()
