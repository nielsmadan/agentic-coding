from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).with_name("gh")
LOADER = importlib.machinery.SourceFileLoader("gh_wrapper", str(MODULE_PATH))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
gh = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(gh)


def executable(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(0o755)
    return path


class RealGhTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.wrapper_dir = self.tmp / "wrapper"
        self.wrapper_dir.mkdir()
        (self.wrapper_dir / "gh").symlink_to(MODULE_PATH)
        self.real = executable(self.tmp / "installs" / "bin" / "gh", "echo real")

    def mise_shims(self, mise_body: str) -> Path:
        mise = executable(self.tmp / "bin" / "mise", mise_body)
        shims = self.tmp / "shims"
        shims.mkdir()
        (shims / "gh").symlink_to(mise)
        return shims

    def search_path(self, *dirs: Path) -> str:
        return os.pathsep.join(str(d) for d in dirs)

    def test_resolves_mise_shim_to_the_active_gh(self):
        shims = self.mise_shims(f'[ "$2" = gh ] && echo {self.real}')
        found, note = gh.real_gh(self.search_path(self.wrapper_dir, shims))
        self.assertEqual(found, str(self.real))
        self.assertIsNone(note)

    def test_falls_back_to_latest_when_mise_has_no_active_gh(self):
        shims = self.mise_shims(f'[ "$2" = --tool ] && [ "$3" = gh@latest ] && echo {self.real}; [ "$2" = --tool ]')
        found, note = gh.real_gh(self.search_path(self.wrapper_dir, shims))
        self.assertEqual(found, str(self.real))
        self.assertIsNone(note)

    def test_skips_a_shim_mise_cannot_resolve_for_the_next_gh_on_path(self):
        shims = self.mise_shims('echo "mise ERROR Config files in /proj/mise.toml are not trusted." >&2; exit 1')
        found, note = gh.real_gh(self.search_path(self.wrapper_dir, shims, self.real.parent))
        self.assertEqual(found, str(self.real))
        self.assertIsNone(note)

    def test_reports_nothing_when_only_the_wrapper_and_a_dead_shim_exist(self):
        shims = self.mise_shims(f"echo {MODULE_PATH}")
        found, note = gh.real_gh(self.search_path(self.wrapper_dir, shims))
        self.assertIsNone(found)
        self.assertIsNone(note)

    def test_keeps_the_first_failing_mise_probe_error(self):
        shims = self.mise_shims('[ "$2" = --tool ] && { echo "mise ERROR tool gh@latest not found" >&2; exit 1; }; echo "mise ERROR Config files in /proj/mise.toml are not trusted." >&2; exit 1')
        found, note = gh.real_gh(self.search_path(self.wrapper_dir, shims))
        self.assertIsNone(found)
        self.assertIn("not trusted", note)

    def test_refuses_to_run_once_reentered_too_often(self):
        environment = dict(os.environ, AC_GH_WRAPPER_DEPTH=str(gh.MAX_DEPTH))
        result = subprocess.run(
            [sys.executable, str(MODULE_PATH), "--version"],
            capture_output=True, text=True, env=environment, timeout=10,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("refusing to loop", result.stderr)

    def test_wrapper_exits_with_mise_error_when_giving_up(self):
        shims = self.mise_shims('echo "mise ERROR Config files in /proj/mise.toml are not trusted." >&2; exit 1')
        gitbin = executable(self.tmp / "gitbin" / "git", "exit 128")
        environment = dict(os.environ, PATH=self.search_path(self.wrapper_dir, shims, gitbin.parent))
        result = subprocess.run(
            [sys.executable, str(MODULE_PATH), "--version"],
            capture_output=True, text=True, env=environment, timeout=10, cwd=self.tmp,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("not on PATH", result.stderr)
        self.assertIn("not trusted", result.stderr)


class TokenForTests(unittest.TestCase):
    TOKENS = {
        "GH_TOKEN": "dev-classic",
        "GH_TOKEN_QUANTUMCRAFTIO": "dev-org",
    }

    def test_uses_the_owner_token(self):
        self.assertEqual(gh.token_for("quantumcraftio", self.TOKENS), "dev-org")

    def test_keeps_the_inherited_token_for_an_owner_without_one(self):
        self.assertIsNone(gh.token_for("nielsmadan", self.TOKENS))


if __name__ == "__main__":
    unittest.main()
