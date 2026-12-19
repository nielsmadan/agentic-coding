import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SYNC = Path(__file__).with_name("sync-ringleader-config")


class SyncRingleaderConfigTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data_home = root / "data"
        self.config = self.data_home / "ringleader/config.json"
        self.script = root / "bin/sync-ringleader-config"
        self.script.parent.mkdir()
        shutil.copyfile(SYNC, self.script)
        self.shell_config = root / ".airc.d"
        self.shell_config.mkdir()
        (self.shell_config / "07-model-tiers.zsh").write_text(
            "_pig_default_preset() { print -r -- 'current-neon:medium'; }\n"
        )
        (self.shell_config / "pi.zsh").write_text(
            'pix() { pi --provider openai --model "current sol:max" "$@"; }\n'
            'pig() { pi --provider google-ai-ultra --model "$(_pig_default_preset)" "$@"; }\n'
        )
        self.source = root / "ringleader/config.json"
        self.source.parent.mkdir()
        self.source.write_text(
            json.dumps(
                {
                    "inbox_keys": "circus",
                    "usage_cache_seconds": 120,
                    "launchers": {
                        "cl-opus": {"agent": "claude-code", "args": ["--model", "opus"]}
                    },
                }
            )
        )

    def run_sync(self, *, check=True):
        return subprocess.run(
            [sys.executable, str(self.script)],
            env={**os.environ, "XDG_DATA_HOME": str(self.data_home)},
            capture_output=True,
            text=True,
            timeout=10,
            check=check,
        )

    def test_creates_config_and_launchers_from_repo_sources(self):
        self.run_sync()

        self.assertEqual(
            json.loads(self.config.read_text()),
            {
                "inbox_keys": "circus",
                "usage_cache_seconds": 120,
                "launchers": {
                    "cl-opus": {"agent": "claude-code", "args": ["--model", "opus"]},
                    "pix": {
                        "agent": "pi",
                        "args": ["--provider", "openai", "--model", "current sol:max"],
                    },
                    "pig": {
                        "agent": "pi",
                        "args": [
                            "--provider",
                            "google-ai-ultra",
                            "--model",
                            "current-neon:medium",
                        ],
                    },
                },
            },
        )

    def test_applies_repo_settings_and_preserves_local_state(self):
        self.config.parent.mkdir(parents=True)
        local_launcher = {"agent": "codex", "args": ["--model", "gpt-6.2-sol"]}
        self.config.write_text(
            json.dumps(
                {
                    "inbox_keys": "vim",
                    "usage_cache_seconds": 60,
                    "archive_delete_default_notice_shown": True,
                    "launchers": {
                        "local-codex": local_launcher,
                        "cl-opus": {
                            "agent": "claude-code",
                            "args": ["--model", "sonnet"],
                        },
                        "pix": {"agent": "pi", "args": ["--model", "old-sol"]},
                    },
                }
            )
        )

        self.run_sync()
        config = json.loads(self.config.read_text())
        modified_at = self.config.stat().st_mtime_ns
        self.run_sync()

        self.assertEqual(config["inbox_keys"], "circus")
        self.assertEqual(config["usage_cache_seconds"], 120)
        self.assertTrue(config["archive_delete_default_notice_shown"])
        self.assertEqual(
            set(config["launchers"]), {"local-codex", "cl-opus", "pix", "pig"}
        )
        self.assertEqual(config["launchers"]["local-codex"], local_launcher)
        self.assertEqual(config["launchers"]["cl-opus"]["args"], ["--model", "opus"])
        self.assertEqual(config["launchers"]["pix"]["args"][-1], "current sol:max")
        self.assertEqual(self.config.stat().st_mtime_ns, modified_at)

    def test_reports_invalid_launcher_config_without_replacing_it(self):
        self.config.parent.mkdir(parents=True)
        invalid = '{"launchers": []}'
        self.config.write_text(invalid)

        result = self.run_sync(check=False)

        self.assertEqual(result.returncode, 1)
        self.assertIn('"launchers" must be a JSON object', result.stderr)
        self.assertEqual(self.config.read_text(), invalid)
