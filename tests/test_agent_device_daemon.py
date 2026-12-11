from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "bin" / "agent-device-daemon"


def load_script():
    loader = SourceFileLoader("agent_device_daemon", str(SCRIPT))
    module = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


daemon = load_script()

INSTALLED = (
    "/opt/node/bin/node /mise/npm-agent-device/0.21.41/node_modules/.mise/agent-device@0.21.41"
    "/node_modules/agent-device/dist/src/internal/daemon.js"
)
PACKAGE = "/mise/npm-agent-device/0.21.41/node_modules/.mise/agent-device@0.21.41/node_modules/agent-device"


class OwnCliTest(unittest.TestCase):
    def test_uses_the_daemons_own_install(self):
        self.assertEqual(
            daemon.own_cli(INSTALLED, exists=lambda path: True),
            ["/opt/node/bin/node", f"{PACKAGE}/bin/agent-device.mjs"],
        )

    def test_matches_the_legacy_daemon_path(self):
        command = "/usr/bin/node /pkg/agent-device/dist/src/daemon.js --flag"
        self.assertEqual(
            daemon.own_cli(command, exists=lambda path: True),
            ["/usr/bin/node", "/pkg/agent-device/bin/agent-device.mjs"],
        )

    def test_falls_back_to_path_when_the_install_is_gone(self):
        self.assertEqual(daemon.own_cli(INSTALLED, exists=lambda path: False), ["agent-device"])

    def test_falls_back_to_path_for_an_unrecognised_process(self):
        self.assertEqual(daemon.own_cli("/usr/bin/python3 server.py", exists=lambda path: True), ["agent-device"])


class UpgradeActionTest(unittest.TestCase):
    def test_same_version_is_current(self):
        self.assertEqual(daemon.upgrade_action("0.21.46", "0.21.46", None), "current")

    def test_idle_daemon_behind_the_cli_restarts(self):
        self.assertEqual(daemon.upgrade_action("0.21.41", "0.21.46", []), "restart")

    def test_busy_daemon_behind_the_cli_waits(self):
        self.assertEqual(daemon.upgrade_action("0.21.41", "0.21.46", ["app2-xiaomi"]), "wait")

    def test_unreadable_sessions_wait(self):
        self.assertEqual(daemon.upgrade_action("0.21.41", "0.21.46", None), "wait")

    def test_unknown_cli_version_is_current(self):
        self.assertEqual(daemon.upgrade_action("0.21.41", None, []), "current")


class RegisteredTest(unittest.TestCase):
    def test_reads_pid_and_version(self):
        self.assertEqual(daemon.registered('{"pid": 4323, "version": "0.21.46"}'), (4323, "0.21.46"))

    def test_missing_record_has_no_daemon(self):
        self.assertEqual(daemon.registered(""), (None, None))


if __name__ == "__main__":
    unittest.main()
