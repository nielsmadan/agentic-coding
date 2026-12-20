import importlib.machinery
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("sync-antigravity-policy")
LOADER = importlib.machinery.SourceFileLoader("sync_antigravity_policy", str(SCRIPT))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
policy = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(policy)


class SyncAntigravityPolicyTests(unittest.TestCase):
    def test_merges_shared_denial_with_local_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "settings.json"
            source = Path(directory) / "permissions.toml"
            source.write_text('[shell]\ndeny = ["git push"]\n')
            original = {
                "agentMode": "auto",
                "trustedWorkspaces": ["/workspace"],
                "permissions": {"allow": ["command(ls)"], "deny": ["command(rm)"]},
            }
            settings.write_text(json.dumps(original))
            policy.sync_policy(settings, policy.native_denials(source))
            modified_at = settings.stat().st_mtime_ns
            policy.sync_policy(settings, policy.native_denials(source))

            self.assertEqual(
                json.loads(settings.read_text()),
                {
                    **original,
                    "permissions": {
                        "allow": ["command(ls)"],
                        "deny": ["command(rm)", "command(git push)"],
                    },
                },
            )
            self.assertEqual(settings.stat().st_mtime_ns, modified_at)

    def test_creates_policy_without_a_catch_all(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "settings.json"
            settings.write_text('{"agentMode":"auto"}')
            policy.sync_policy(settings, ["command(git push)"])
            self.assertEqual(
                json.loads(settings.read_text()),
                {"agentMode": "auto", "permissions": {"deny": ["command(git push)"]}},
            )


if __name__ == "__main__":
    unittest.main()
