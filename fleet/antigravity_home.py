from __future__ import annotations

import os
from pathlib import Path


def require_local_tree(path: Path) -> None:
    if path.resolve() != path:
        raise ValueError(f"Antigravity profile path must stay in the fleet home: {path}")
    for directory, subdirs, files in os.walk(path, followlinks=False):
        if any((Path(directory) / entry).is_symlink() for entry in (*subdirs, *files)):
            raise ValueError(f"linked entries are not supported in the Antigravity profile: {directory}")


def antigravity_home(value: str | None, account_home: Path) -> Path:
    requested = Path(value or "")
    if not requested.is_absolute() or not requested.is_dir():
        raise ValueError("ANTIGRAVITY_HOME must name an existing absolute fleet home")
    home = requested.resolve(strict=True)
    if home == account_home.resolve() or home.name != "antigravity":
        raise ValueError("ANTIGRAVITY_HOME must name the dedicated antigravity fleet directory")
    gemini = home / ".gemini"
    for path in (gemini, gemini / "antigravity-cli", gemini / "antigravity-cli/settings.json"):
        if path.resolve() != path:
            raise ValueError("the Antigravity configuration trees must stay in the fleet home")
    require_local_tree(gemini / "config")
    return home
