import subprocess
import unittest
from unittest.mock import patch

import tmx_checkpoint

RECEIPT = {
    "destination_provider": "chosen",
    "destination_model": "model-v1",
    "destination_home": "/fixture/pi",
    "cwd": "/fixture/project",
}
HEADER = "provider  model  context  max-out  thinking  images\n"
CONTEXT = {"HOME": "/fixture", "PATH": "/usr/bin:/bin", "AGENT_REQUIRE_SANDBOX": "1"}


class ModelInventoryTests(unittest.TestCase):
    def test_requires_exact_provider_and_model_even_when_alternatives_exist(self):
        rows = "chosen  model-v1-preview  100K  16K  yes  no\nbackup  model-v1  100K  16K  yes  no\n"
        with (
            patch.object(tmx_checkpoint, "run", side_effect=["1.11.0", HEADER + rows]),
            self.assertRaises(tmx_checkpoint.Refusal) as refusal,
        ):
            tmx_checkpoint.require_model(RECEIPT, CONTEXT)
        self.assertEqual(refusal.exception.code, "model_unavailable")

    def test_accepts_exact_pair_among_available_models(self):
        rows = "backup  model-v1  100K  16K  yes  no\nchosen  model-v1  100K  16K  yes  no\n"
        with patch.object(
            tmx_checkpoint, "run", side_effect=["1.11.0", HEADER + rows]
        ) as run:
            tmx_checkpoint.require_model(RECEIPT, CONTEXT)
        inventory_command, directory, env = run.call_args.args
        self.assertEqual(inventory_command[4], "/fixture/pi")
        self.assertEqual(inventory_command[-2:], ["--offline", "--list-models"])
        self.assertEqual(directory, "/fixture/project")
        self.assertEqual(env, CONTEXT)

    def test_refuses_when_pi_has_no_available_models(self):
        with (
            patch.object(
                tmx_checkpoint, "run", side_effect=["1.11.0", "No models available."]
            ),
            self.assertRaises(tmx_checkpoint.Refusal) as refusal,
        ):
            tmx_checkpoint.require_model(RECEIPT, CONTEXT)
        self.assertEqual(refusal.exception.code, "model_unavailable")

    def test_refuses_unrecognized_pi_version(self):
        with (
            patch.object(tmx_checkpoint, "run", return_value="1.10.0") as run,
            self.assertRaises(tmx_checkpoint.Refusal) as refusal,
        ):
            tmx_checkpoint.require_model(RECEIPT, CONTEXT)
        self.assertEqual(refusal.exception.code, "unsupported_pi")
        self.assertEqual(run.call_count, 1)

    def test_refuses_when_the_wrapper_is_unavailable(self):
        wrapper_failure = subprocess.CalledProcessError(78, ["zsh", "-ic", "pi"])
        with (
            patch.object(tmx_checkpoint, "run", side_effect=wrapper_failure),
            self.assertRaises(tmx_checkpoint.Refusal) as refusal,
        ):
            tmx_checkpoint.require_model(RECEIPT, CONTEXT)
        self.assertEqual(refusal.exception.code, "launch_policy_unavailable")

    def test_reports_inventory_probe_failure_as_typed_refusal(self):
        unavailable = subprocess.CalledProcessError(1, ["pi", "--list-models"])
        with (
            patch.object(tmx_checkpoint, "run", side_effect=["1.11.0", unavailable]),
            self.assertRaises(tmx_checkpoint.Refusal) as refusal,
        ):
            tmx_checkpoint.require_model(RECEIPT, CONTEXT)
        self.assertEqual(refusal.exception.code, "inventory_unavailable")


if __name__ == "__main__":
    unittest.main()
