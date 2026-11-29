import re
from collections.abc import Sequence
from pathlib import Path

PARTIAL_MARKER = "--8<--"
_FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")


def markdown_body(text: str) -> str:
    if text.startswith("---\n"):
        return text.partition("\n---\n")[2]
    return text


def unfenced_lines(
    body: str, first_line: int = 1
) -> tuple[list[tuple[int, str]], bool]:
    visible: list[tuple[int, str]] = []
    fence = ""
    for number, line in enumerate(body.split("\n"), first_line):
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
            continue
        if marker and (marker[1][0] == "~" or "`" not in marker[2]):
            fence = marker[1]
            continue
        visible.append((number, line))
    return visible, bool(fence)


def partial_folders(
    skills_root: Path, source_roots: Sequence[Path]
) -> tuple[Path, ...]:
    folders = {
        root: (root.parent / "partials",)
        if root.parent.name == "kits"
        else (root.parent / "partials", root.parent / "kits" / "partials")
        for root in source_roots
    }
    if skills_root in folders:
        return folders[skills_root]
    shared = dict.fromkeys(folder for paths in folders.values() for folder in paths)
    return (skills_root.parent / "partials", *shared)


def referenced_partials(
    visible: Sequence[tuple[int, str]], folders: Sequence[Path]
) -> dict[int, Path]:
    directives = {
        number: line
        for number, line in visible
        if line.startswith(f'{PARTIAL_MARKER} "')
    }
    if not directives:
        return {}
    remaining = set(directives.values())
    resolved: dict[str, Path] = {}
    for folder in folders:
        if not remaining or folder.parent.is_symlink() or folder.is_symlink():
            break
        try:
            entries = tuple(folder.iterdir())
        except FileNotFoundError:
            continue
        except OSError:
            break
        for path in entries:
            directive = f'{PARTIAL_MARKER} "{path.name}"'
            if path.suffix != ".md" or directive not in remaining:
                continue
            remaining.remove(directive)
            if not path.is_symlink() and path.is_file():
                resolved[directive] = path
    return {
        number: resolved[line]
        for number, line in directives.items()
        if line in resolved
    }
