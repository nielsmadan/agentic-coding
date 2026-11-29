"""Render the publishable skill subset into a standalone repository tree.

Run as a script path (`python3 publish/sync.py`), never `python3 -m publish.sync`:
from the repo root the latter puts the repo root on sys.path, where the `loadout/`
config directory shadows the installed `loadout` package as a namespace package
and imports successfully with `__file__` set to None.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
import tomllib
from pathlib import Path
from typing import Callable, Protocol, Sequence

if __package__:
    from . import skill_text
else:
    import skill_text

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "publish" / "skills.toml"
SKILLS_ROOT = REPO_ROOT / "loadout" / "skills"
KIT_SKILLS_ROOT = REPO_ROOT / "loadout" / "kits" / "skills"
SKILL_ROOTS = (SKILLS_ROOT, KIT_SKILLS_ROOT)


def load_manifest(
    path: Path,
) -> tuple[list[str], list[str], list[str], list[tuple[str, list[str]]]]:
    """(publish, private, local, groups) — publish is the concatenation of the
    groups, which drive the README's sections in manifest order. `local` skills
    are gitignored: never published, never pushed, and allowed to be absent in
    a fresh clone."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    groups = [(title, list(names)) for title, names in data.get("groups", {}).items()]
    publish = [name for _, names in groups for name in names]
    return (
        publish,
        list(data.get("private", [])),
        list(data.get("local", [])),
        groups,
    )


def available_skills(skills_root: Path) -> list[str]:
    if not skills_root.is_dir():
        return []
    return sorted(
        entry.name
        for entry in skills_root.iterdir()
        if entry.is_dir() and (entry / "SKILL.md").is_file()
    )


def skill_locations(skills_roots: Sequence[Path]) -> tuple[dict[str, Path], list[str]]:
    locations: dict[str, Path] = {}
    errors: list[str] = []
    for root in skills_roots:
        for name in available_skills(root):
            if name in locations:
                errors.append(
                    f"{name}: defined in both {locations[name].parent} and {root}"
                )
            else:
                locations[name] = root / name
    return locations, errors


def manifest_errors(
    available: list[str],
    publish: list[str],
    private: list[str],
    local: list[str] = [],
) -> list[str]:
    errors: list[str] = []
    for label, listed in (("publish", publish), ("private", private), ("local", local)):
        for name in sorted({n for n in listed if listed.count(n) > 1}):
            errors.append(f"{name}: listed more than once in {label}")
    for a, b in (("publish", "private"), ("publish", "local"), ("private", "local")):
        lists = {"publish": publish, "private": private, "local": local}
        for name in sorted(set(lists[a]) & set(lists[b])):
            errors.append(f"{name}: listed in both {a} and {b}")
    classified = set(publish) | set(private) | set(local)
    for name in available:
        if name not in classified:
            errors.append(
                f"{name}: unclassified — add it to a group, private, or local "
                f"in publish/skills.toml"
            )
    # local skills are gitignored, so a fresh clone legitimately lacks them
    for name in sorted(classified - set(available) - set(local)):
        errors.append(f"{name}: listed in publish/skills.toml but no such skill")
    return errors


def skill_sources(
    publish: list[str], locations: dict[str, Path], overrides_root: Path
) -> tuple[dict[str, Path], list[str]]:
    sources = {name: locations[name] for name in publish if name in locations}
    listed = set(publish)
    if overrides_root.is_symlink():
        return sources, ["overrides: symlinked directory refused"]
    if not overrides_root.exists():
        return sources, []
    if not overrides_root.is_dir():
        return sources, ["overrides: expected a directory"]
    errors: list[str] = []
    for override in sorted(overrides_root.iterdir()):
        name = override.name
        if override.is_file() and not override.is_symlink() and name not in listed:
            continue
        if name not in listed:
            errors.append(f"overrides/{name}: skill is not listed in a publish group")
        elif override.is_symlink():
            errors.append(f"overrides/{name}: symlinked directory refused")
        elif not override.is_dir():
            errors.append(f"overrides/{name}: expected a skill directory")
        elif (override / "SKILL.md").is_symlink():
            errors.append(f"overrides/{name}: symlinked SKILL.md refused")
        elif not (override / "SKILL.md").is_file():
            errors.append(f"overrides/{name}: missing SKILL.md")
        else:
            sources[name] = override
    return sources, errors


def resolve_sources(
    publish: list[str], manifest_path: Path, skills_roots: Sequence[Path]
) -> tuple[set[str], dict[str, Path], list[str]]:
    locations, errors = skill_locations(skills_roots)
    sources, override_errors = skill_sources(
        publish, locations, manifest_path.parent / "overrides"
    )
    return set(locations) | set(sources), sources, errors + override_errors


def check_manifest(
    *, manifest_path: Path = MANIFEST_PATH, skills_roots: Sequence[Path] = SKILL_ROOTS
) -> list[str]:
    publish, private, local, _ = load_manifest(manifest_path)
    available, _, errors = resolve_sources(publish, manifest_path, skills_roots)
    return errors + manifest_errors(sorted(available), publish, private, local)


# `/Users/nielsmadan`, not `/Users/` — the risk is identity leaking, not the
# literal prefix. `doc/references/` legitimately uses `/Users/name/projects/app`
# as an example of a path NOT to write, and mode-review.md tells the reader to
# grep for `/Users/`. Broadening this re-breaks both.
# `$HOME/ac` and friends are the bash-snippet spelling of the same identity leak.
PERSONAL = re.compile(
    r"~/(?:ac|rc|wrksp)\b|\$HOME/(?:ac|rc|wrksp)\b"
    r"|/Users/nielsmadan|nielsmadan@|quantumcraft"
)
_KEY = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*):\s*(.*)$")
_FENCE = re.compile(r"^---\s*$")
_BLOCK = re.compile(r"^[>|](?:[0-9][+-]?|[+-][0-9]?)?$")

MAX_NAME = 64
MAX_DESCRIPTION = 1024


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def parse_frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---\n"):
        return {}
    lines = text.split("\n")[1:]
    end = next((i for i, line in enumerate(lines) if _FENCE.match(line)), None)
    if end is None:
        return {}
    values: dict[str, str] = {}
    i = 0
    while i < end:
        match = _KEY.match(lines[i])
        i += 1
        if not match:
            continue
        key, raw = match.group(1), match.group(2).strip()
        if _BLOCK.match(raw):
            # both block styles fold to spaces: values feed the length guard
            # and one-line README table cells
            parts: list[str] = []
            while i < end and (not lines[i].strip() or lines[i][0] in " \t"):
                if lines[i].strip():
                    parts.append(lines[i].strip())
                i += 1
            values[key] = " ".join(parts)
        else:
            parts = [raw] if raw else []
            while i < end and lines[i].strip() and lines[i][0] in " \t":
                parts.append(lines[i].strip())
                i += 1
            values[key] = _unquote(" ".join(parts))
    return values


def reference_pattern(name: str) -> re.Pattern[str]:
    escaped = re.escape(name)
    # Zero-width leading context so match.start() lands on the reference itself,
    # keeping _line_of accurate for matches at the start of a line.
    return re.compile(rf"(?:(?<=[\s`])|^)/{escaped}\b|`{escaped}`", re.M)


def guard_errors(name: str, text: str, private: list[str]) -> list[str]:
    errors: list[str] = []
    for match in PERSONAL.finditer(text):
        line = _line_of(text, match.start())
        errors.append(f"{name}: personal string {match.group(0)!r} (SKILL.md:{line})")
    frontmatter = parse_frontmatter(text)
    declared = frontmatter.get("name", "")
    if declared != name:
        errors.append(f"{name}: frontmatter name {declared!r} does not match directory")
    if len(declared) > MAX_NAME:
        errors.append(f"{name}: name is {len(declared)} chars, max {MAX_NAME}")
    description = frontmatter.get("description", "")
    if not description:
        errors.append(f"{name}: description is empty")
    elif len(description) > MAX_DESCRIPTION:
        errors.append(
            f"{name}: description is {len(description)} chars, max {MAX_DESCRIPTION}"
        )
    if "|" in description:
        errors.append(
            f"{name}: description contains '|', which breaks the README table"
        )
    for other in private:
        for match in reference_pattern(other).finditer(text):
            line = _line_of(text, match.start())
            errors.append(
                f"{name}: references unpublished skill {other!r} (SKILL.md:{line})"
            )
    return errors


def marker_errors(name: str, text: str) -> list[str]:
    lines, unclosed_fence = skill_text.unfenced_lines(skill_text.markdown_body(text))
    for _, line in lines:
        if line.startswith(":::"):
            return [f"{name}: still contains ::: harness markers after rendering"]
        if line.lstrip().startswith(skill_text.PARTIAL_MARKER):
            return [f"{name}: still contains a partial include after rendering"]
    if unclosed_fence:
        return [f"{name}: unbalanced code fence — marker check unreliable"]
    return []


def tree_guard_errors(tree: Path, private: list[str]) -> list[str]:
    skills_dir = tree / "skills"
    if not skills_dir.is_dir():
        return [f"{skills_dir}: skills directory missing"]
    errors: list[str] = []
    for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        document = skill_dir / "SKILL.md"
        if not document.is_file():
            errors.append(f"{skill_dir.name}: missing SKILL.md")
            continue
        errors.extend(
            guard_errors(
                skill_dir.name,
                document.read_text(encoding="utf-8", errors="ignore"),
                private,
            )
        )
        for support in sorted(skill_dir.rglob("*")):
            if not support.is_file() or support == document:
                continue
            content = support.read_text(encoding="utf-8", errors="ignore")
            relative = support.relative_to(skills_dir)
            for match in PERSONAL.finditer(content):
                line = _line_of(content, match.start())
                errors.append(f"{relative}:{line}: personal string {match.group(0)!r}")
            for other in private:
                for match in reference_pattern(other).finditer(content):
                    line = _line_of(content, match.start())
                    errors.append(
                        f"{relative}:{line}: references unpublished skill {other!r}"
                    )
    return errors


LOADOUT_BANNER = re.compile(r"^<!-- Generated by loadout from skills/.*?-->$", re.M)
PROVENANCE = (
    "<!-- Generated from https://github.com/nielsmadan/agentic-coding — "
    "edits here are overwritten. -->"
)
HARNESS = "claude"


class SkillLike(Protocol):
    name: str
    document: Path
    supporting: tuple[Path, ...]


Loader = Callable[
    [], tuple[Callable[[Path], Sequence[SkillLike]], Callable[[SkillLike, str], str]]
]


def swap_banner(text: str) -> str:
    return LOADOUT_BANNER.sub(PROVENANCE, text, count=1)


def render_tree(
    out: Path,
    names: list[str],
    skills: Sequence[SkillLike],
    render: Callable[[SkillLike, str], str],
) -> list[str]:
    """Rebuild <out>/skills/ only. Never touch the output root — .github/ lives there."""
    destination = out / "skills"
    wanted = set(names)
    rendered = [
        (skill, swap_banner(render(skill, HARNESS)))
        for skill in skills
        if skill.name in wanted
    ]
    errors = [
        error
        for skill, document in rendered
        for error in marker_errors(skill.name, document)
    ]
    if errors:
        return errors
    if destination.exists():
        shutil.rmtree(destination)
    for skill, document in rendered:
        skill_out = destination / skill.name
        skill_out.mkdir(parents=True)
        (skill_out / "SKILL.md").write_text(document, encoding="utf-8")
        source_dir = skill.document.parent
        for relative in skill.supporting:
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError(
                    f"{skill.name}: supporting path escapes the skill directory: "
                    f"{relative}"
                )
            source = source_dir / relative
            if source.is_symlink():
                raise ValueError(
                    f"{skill.name}: symlinked supporting file refused: {relative}"
                )
            if not source.resolve().is_relative_to(source_dir.resolve()):
                raise ValueError(
                    f"{skill.name}: supporting path escapes the skill directory: "
                    f"{relative}"
                )
            target = skill_out / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    return []


def load_loadout(
    skills_roots: Sequence[Path] = SKILL_ROOTS,
) -> tuple[Callable, Callable]:
    try:
        from loadout.errors import LoadoutError
        from loadout.partials import cached_partial_reader
        from loadout.skills import Skill, discover_skills, render_skill
    # ImportError, not ModuleNotFoundError: the shadowing case this message
    # describes imports the namespace package fine and fails on the symbols.
    except ImportError:
        raise SystemExit(
            "loadout is not importable. Run with the pinned renderer:\n"
            "  uv run --no-project --with-requirements publish/requirements.txt "
            "python3 publish/sync.py ...\n"
            "Note: run this file as a script path, not with -m, or the loadout/ "
            "config directory shadows the package."
        )
    read_partial = cached_partial_reader()

    def discover(root: Path) -> Sequence[Skill]:
        return discover_skills(
            root, partial_folders=skill_text.partial_folders(root, skills_roots)
        )

    def render(skill: Skill, harness: str) -> str:
        try:
            return render_skill(skill, harness, read_partial=read_partial)
        except LoadoutError as error:
            raise ValueError(str(error)) from error

    return discover, render


MARKETPLACE_NAME = "nlsmdn"
PLUGIN_NAME = "nlsmdn"
# Codex reinstalls a plugin only when its version changes, so build() bumps the
# patch whenever the published tree changes; raise this floor for a major/minor.
# The Claude side stays version-less (commit-SHA pinning).
PLUGIN_VERSION = "1.0.0"
OWNER = {"name": "Niels Madan", "url": "https://github.com/nielsmadan"}
HOMEPAGE = "https://github.com/nielsmadan/skills"
SUMMARY = "Opinionated agent skills for code review, research, and daily workflow"
LONG_SUMMARY = (
    "Opinionated agent skills for the daily development loop, organized in "
    "groups: multi-perspective code review (an orchestrator plus dedicated "
    "reviewers for architecture, security, performance, correctness, interfaces, "
    "and language-specific design, with cross-CLI second opinions), planning and "
    "research workflows, testing and debugging, git and session history, docs "
    "and writing, web and mobile workflows (SEO, Flutter and React Native "
    "upgrades), and small environment tools. Generated from a single source "
    "repo and republished when it changes."
)
KEYWORDS = ["agent-skills", "code-review", "planning", "testing", "workflow"]

LICENSE_TEXT = """MIT License

Copyright (c) 2026 Niels Madan

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


def build_marketplace() -> dict:
    return {
        "name": MARKETPLACE_NAME,
        "owner": dict(OWNER),
        "description": SUMMARY,
        "plugins": [{"name": PLUGIN_NAME, "source": "./", "description": SUMMARY}],
    }


def build_plugin() -> dict:
    return {
        "name": PLUGIN_NAME,
        "description": SUMMARY,
        "author": dict(OWNER),
        "homepage": HOMEPAGE,
        "license": "MIT",
    }


def build_codex_plugin(version: str) -> dict:
    return {
        "name": PLUGIN_NAME,
        "version": version,
        "description": SUMMARY,
        "author": dict(OWNER),
        "homepage": HOMEPAGE,
        "repository": HOMEPAGE,
        "license": "MIT",
        "keywords": list(KEYWORDS),
        "skills": "./skills/",
        "interface": {
            "displayName": PLUGIN_NAME,
            "shortDescription": SUMMARY,
            "longDescription": LONG_SUMMARY,
            "developerName": OWNER["name"],
            "category": "Developer Tools",
            "websiteURL": HOMEPAGE,
        },
    }


def build_cursor_plugin(version: str) -> dict:
    return {
        "name": PLUGIN_NAME,
        "displayName": PLUGIN_NAME,
        "description": SUMMARY,
        "version": version,
        "author": dict(OWNER),
        "publisher": OWNER["name"],
        "homepage": HOMEPAGE,
        "repository": HOMEPAGE,
        "license": "MIT",
        "keywords": list(KEYWORDS),
        "category": "Developer Tools",
        "tags": ["skills", "code-review", "workflow"],
        "skills": "./skills/",
    }


def build_agents_marketplace() -> dict:
    return {
        "name": MARKETPLACE_NAME,
        "interface": {"displayName": "nlsmdn skills"},
        "plugins": [
            {
                "name": PLUGIN_NAME,
                "source": {"source": "local", "path": "./"},
                "policy": {"installation": "AVAILABLE"},
                "category": "Developer Tools",
            }
        ],
    }


def build_readme(grouped: list[tuple[str, list[tuple[str, str]]]]) -> str:
    total = sum(len(entries) for _, entries in grouped)
    sections = "\n\n".join(
        f"### {title}\n\n| Skill | Description |\n|---|---|\n"
        + "\n".join(f"| `{name}` | {description} |" for name, description in entries)
        for title, entries in grouped
    )
    return f"""# nlsmdn skills

{SUMMARY}. {total} skills, generated from
[nielsmadan/agentic-coding](https://github.com/nielsmadan/agentic-coding) — do not edit this repo
directly, changes are overwritten.

## Install

Claude Code, as a plugin:

```
claude plugin marketplace add nielsmadan/skills
claude plugin install nlsmdn@nlsmdn
```

Skills then appear as `/nlsmdn:code-review` and so on.

Codex, as a plugin:

```
codex plugin marketplace add nielsmadan/skills
```

Then install `nlsmdn` from `/plugins` and start a new session.

Any other agent (Cursor, OpenCode, Zed, Copilot CLI, Gemini CLI, Amp):

```
npx skills add nielsmadan/skills
```

Add `--skill <name>` to install one, or `--all` to cover every detected agent.

## Notes

- In Claude Code, third-party marketplaces default to **auto-update off**.
  Enable it per marketplace in `/plugin`, or run `claude plugin update nlsmdn`
  when you want changes.
- The Claude Code plugin has no `version` field: the version resolves to the
  source commit SHA, so every push is available immediately to anyone who
  updates.
- The Codex and Cursor manifests carry a version whose patch number goes up
  whenever the published skills change; Codex refreshes an installed plugin
  only when that version changes.
- Codex budgets its initial skill list at 2% of the model's context window
  (8,000 characters only when the window is unknown) and shortens descriptions
  first when over it; only very large sets see skills omitted. `--skill <name>`
  installs a subset if you want to keep the catalog lean.
- Some skills declare a `compatibility` requirement (an external CLI). Those
  degrade gracefully when the tool is absent.

## Skills

{sections}

## License

MIT
"""


def published_digest(skills_dir: Path, readme: str) -> str:
    digest = hashlib.sha256(readme.encode("utf-8"))
    if skills_dir.is_dir():
        for path in sorted(p for p in skills_dir.rglob("*") if p.is_file()):
            digest.update(str(path.relative_to(skills_dir)).encode("utf-8") + b"\0")
            digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def previous_version(out: Path) -> str | None:
    manifest = out / ".codex-plugin" / "plugin.json"
    try:
        version = json.loads(manifest.read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError, AttributeError):
        return None
    return version if isinstance(version, str) else None


def _version_tuple(version: str | None) -> tuple[int, ...] | None:
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version or "")
    return tuple(int(part) for part in match.groups()) if match else None


def next_version(previous: str | None, changed: bool, floor: str = PLUGIN_VERSION) -> str:
    parsed = _version_tuple(previous)
    if previous is None or parsed is None or parsed < (_version_tuple(floor) or ()):
        return floor
    if not changed:
        return previous
    major, minor, patch = parsed
    return f"{major}.{minor}.{patch + 1}"


def write_artifacts(
    out: Path, grouped: list[tuple[str, list[tuple[str, str]]]], version: str
) -> None:
    plugin_dir = out / ".claude-plugin"
    plugin_dir.mkdir(parents=True, exist_ok=True)
    (plugin_dir / "marketplace.json").write_text(
        json.dumps(build_marketplace(), indent=2) + "\n", encoding="utf-8"
    )
    (plugin_dir / "plugin.json").write_text(
        json.dumps(build_plugin(), indent=2) + "\n", encoding="utf-8"
    )
    codex_dir = out / ".codex-plugin"
    codex_dir.mkdir(parents=True, exist_ok=True)
    (codex_dir / "plugin.json").write_text(
        json.dumps(build_codex_plugin(version), indent=2) + "\n", encoding="utf-8"
    )
    cursor_dir = out / ".cursor-plugin"
    cursor_dir.mkdir(parents=True, exist_ok=True)
    (cursor_dir / "plugin.json").write_text(
        json.dumps(build_cursor_plugin(version), indent=2) + "\n", encoding="utf-8"
    )
    agents_dir = out / ".agents" / "plugins"
    agents_dir.mkdir(parents=True, exist_ok=True)
    (agents_dir / "marketplace.json").write_text(
        json.dumps(build_agents_marketplace(), indent=2) + "\n", encoding="utf-8"
    )
    (out / "LICENSE").write_text(LICENSE_TEXT, encoding="utf-8")
    (out / "README.md").write_text(build_readme(grouped), encoding="utf-8")


def source_errors(
    *,
    manifest_path: Path = MANIFEST_PATH,
    skills_roots: Sequence[Path] = SKILL_ROOTS,
    repo_root: Path = REPO_ROOT,
) -> list[str]:
    """Scan skill source files and their referenced partials for personal strings."""
    publish, _, _, _ = load_manifest(manifest_path)
    _, sources, errors = resolve_sources(publish, manifest_path, skills_roots)
    if errors:
        return errors
    errors.extend(
        f"{name}: no such skill directory"
        for name in sorted(set(publish) - set(sources))
    )
    paths = {
        path
        for source in sources.values()
        for path in source.rglob("*")
        if path.is_file() and path.suffix not in (".pyc", ".pyo")
    }
    for source in sources.values():
        text = (source / "SKILL.md").read_text(encoding="utf-8", errors="ignore")
        visible, _ = skill_text.unfenced_lines(skill_text.markdown_body(text))
        folders = skill_text.partial_folders(source.parent, skills_roots)
        paths.update(skill_text.referenced_partials(visible, folders).values())
    for path in sorted(paths):
        content = path.read_text(encoding="utf-8", errors="ignore")
        relative = path.relative_to(repo_root)
        for match in PERSONAL.finditer(content):
            line = _line_of(content, match.start())
            errors.append(f"{relative}:{line}: personal string {match.group(0)!r}")
    return errors


def build(
    out: Path,
    *,
    manifest_path: Path = MANIFEST_PATH,
    skills_roots: Sequence[Path] = SKILL_ROOTS,
    loader: Loader | None = None,
) -> tuple[list[str], list[str]]:
    """Render everything into `out`. Returns (errors, warnings)."""
    publish, private, local, groups = load_manifest(manifest_path)
    available, sources, errors = resolve_sources(publish, manifest_path, skills_roots)
    errors.extend(manifest_errors(sorted(available), publish, private, local))
    unpublished = private + local
    if errors:
        return errors, []
    discover_skills, render_skill = (
        load_loadout(skills_roots) if loader is None else loader()
    )
    readme_path = out / "README.md"
    before = published_digest(
        out / "skills",
        readme_path.read_text(encoding="utf-8") if readme_path.is_file() else "",
    )
    previous = previous_version(out)
    skills = [
        skill
        for root in sorted({source.parent for source in sources.values()})
        for skill in discover_skills(root)
        if sources.get(skill.name) == skill.document.parent
    ]
    try:
        errors = render_tree(out, publish, skills, render_skill)
    except ValueError as error:
        return [str(error)], []
    if errors:
        return errors, []
    descriptions: dict[str, str] = {}
    warnings: list[str] = []
    for name in sorted(publish):
        document = out / "skills" / name / "SKILL.md"
        if not document.is_file():
            errors.append(f"{name}: not rendered (missing from discover_skills output)")
            continue
        text = document.read_text(encoding="utf-8")
        descriptions[name] = parse_frontmatter(text).get("description", "")
        if PROVENANCE not in text:
            errors.append(f"{name}: missing provenance header")
    if errors:
        # do not write a README/manifests that claim a skill set the render
        # did not produce
        return errors, warnings
    grouped = [
        (title, sorted((name, descriptions[name]) for name in names))
        for title, names in groups
    ]
    after = published_digest(out / "skills", build_readme(grouped))
    write_artifacts(out, grouped, next_version(previous, before != after))
    errors.extend(tree_guard_errors(out, unpublished))
    return errors, warnings


def check_render(*, loader: Loader | None = None) -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        errors, _ = build(Path(tmp), loader=loader)
    return errors


def main(argv: list[str] | None = None) -> int:
    import argparse
    import sys

    def out_path(value: str) -> Path:
        if not value:
            raise argparse.ArgumentTypeError("path must not be empty")
        return Path(value)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-manifest",
        action="store_true",
        help="exit 1 if any skill is unclassified",
    )
    parser.add_argument(
        "--check-sources",
        action="store_true",
        help="exit 1 if any source file of a published skill contains a "
        "personal string",
    )
    parser.add_argument(
        "--check-render",
        action="store_true",
        help="exit 1 if rendering into a scratch directory fails any publish "
        "check (needs loadout, see publish/requirements.txt)",
    )
    parser.add_argument(
        "--out",
        type=out_path,
        help="render the published tree into this directory: REPLACES "
        "<dir>/skills/ and overwrites README.md, LICENSE and the plugin and "
        "marketplace manifests",
    )
    args = parser.parse_args(argv)
    checks = args.check_manifest or args.check_sources or args.check_render
    if args.out is not None and checks:
        parser.error(
            "--out cannot be combined with --check-manifest/--check-sources/"
            "--check-render"
        )
    if checks:
        errors: list[str] = []
        if args.check_manifest:
            errors.extend(check_manifest())
        if args.check_sources:
            errors.extend(source_errors())
        if args.check_render:
            errors.extend(check_render())
        for error in dict.fromkeys(errors):
            print(f"publish: {error}", file=sys.stderr)
        return 1 if errors else 0
    if args.out is not None:
        errors, warnings = build(args.out)
        for warning in warnings:
            print(f"publish: warning: {warning}", file=sys.stderr)
        for error in errors:
            print(f"publish: {error}", file=sys.stderr)
        return 1 if errors else 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
