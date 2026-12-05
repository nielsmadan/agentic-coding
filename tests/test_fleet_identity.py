import runpy
import tempfile
import unittest
from pathlib import Path

PROBE = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fleet/smoke/dev-identity")
)["probe"]


class FleetIdentityTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = {
            "GH_TOKEN": "fixture-default",
            "GH_TOKEN_QUANTUMCRAFTIO": "fixture-org",
            "GH_TOKEN_REVIEW": "fixture-review",
            "GH_TOKEN_REVIEW_QUANTUMCRAFTIO": "fixture-org-review",
            "CLAUDE_CODE_OAUTH_TOKEN": "fixture-claude",
            "GH_AS": "review",
            "SSH_AUTH_SOCK": "/fixture-sock",
        }
        self.requests = []
        self.git = []
        self.logins = iter(("quantumcraftdev", "quantumcraftdev"))

    def call(self, cmd, cwd, env):
        extra = set(env) & self.store.keys()
        if Path(cmd[0]).name == "gh":
            self.assertEqual(
                cmd[1:6], ["api", "--method", "GET", "--hostname", "github.com"]
            )
            self.requests.append((cmd[6], extra))
            if cmd[6] == "user":
                return next(self.logins)
            self.assertEqual(cmd[6], "users/quantumcraftdev/ssh_signing_keys")
            return "ssh-ed25519 ZmFrZQ=="
        self.assertEqual(cmd[0], "git")
        self.git.append(cmd[1:])
        self.assertEqual(extra, set())
        self.assertEqual(env["GIT_ALLOW_PROTOCOL"], "file")
        if cmd[1:3] == ["config", "--get"]:
            return {
                "user.email": "author@example.org",
                "user.name": "quantumcraftdev",
                "gpg.format": "ssh",
            }[cmd[3]]
        if cmd[1] == "show":
            return "\0".join(["quantumcraftdev", "author@example.org"] * 2)
        if cmd[1] == "rev-parse":
            return "a" * 40
        return ""

    def probe(self, call=None):
        return PROBE(self.home, self.home, "/bin", self.store, call or self.call)

    def test_selects_one_dev_token_per_read_and_verifies_scratch_signature(self):
        result = self.probe()
        self.assertEqual(
            self.requests,
            [
                ("user", {"GH_TOKEN"}),
                ("users/quantumcraftdev/ssh_signing_keys", {"GH_TOKEN"}),
                ("user", {"GH_TOKEN_QUANTUMCRAFTIO"}),
            ],
        )
        verify = next(cmd for cmd in self.git if "verify-commit" in cmd)
        self.assertEqual(
            verify,
            [
                "-c",
                f"gpg.ssh.allowedSignersFile={self.home / 'public-signers'}",
                "verify-commit",
                "HEAD",
            ],
        )
        self.assertEqual(
            (self.home / "public-signers").read_text(),
            'author@example.org namespaces="git" ssh-ed25519 ZmFrZQ==\n',
        )
        self.assertEqual(result["commit"], "a" * 40)
        self.assertTrue(result["signature_verified"])

    def test_wrong_org_identity_stops_before_signing(self):
        self.logins = iter(("quantumcraftdev", "wrong-actor"))
        with self.assertRaisesRegex(ValueError, "org fleet token"):
            self.probe()
        self.assertFalse(any(cmd[0] == "commit" for cmd in self.git))

    def test_signature_failure_fails_the_probe(self):
        def reject(cmd, cwd, env):
            if "verify-commit" in cmd:
                raise ValueError("unverified commit")
            return self.call(cmd, cwd, env)

        with self.assertRaisesRegex(ValueError, "unverified commit"):
            self.probe(reject)

    def test_missing_org_token_is_not_substituted(self):
        del self.store["GH_TOKEN_QUANTUMCRAFTIO"]
        with self.assertRaisesRegex(ValueError, "GH_TOKEN_QUANTUMCRAFTIO"):
            self.probe(self.fail)
