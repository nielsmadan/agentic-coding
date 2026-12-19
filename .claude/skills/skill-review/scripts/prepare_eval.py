from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from importlib import import_module
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
publisher = import_module("publish.sync")


def prepare_eval(source: Path, dataset: Path, harness: str, work_root: Path) -> Path:
    source = source.resolve()
    dataset = dataset.resolve()
    if not (source / "SKILL.md").is_file():
        raise ValueError(f"{source}: missing SKILL.md")
    if not (dataset / "evals.json").is_file():
        raise ValueError(f"{dataset}: missing evals.json")

    discover, render = publisher.load_loadout()
    skill = next(
        (candidate for candidate in discover(source.parent) if candidate.document.parent == source),
        None,
    )
    if skill is None:
        raise ValueError(f"{source}: could not discover the skill")
    document = (
        render(skill, harness)
        if source.parent in publisher.SKILL_ROOTS
        else skill.document.read_text(encoding="utf-8")
    )

    work_root.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix=f"{skill.name}-", dir=work_root))
    staged = workspace / skill.name
    try:
        staged.mkdir()
        (staged / "SKILL.md").write_text(document, encoding="utf-8")
        for relative in skill.supporting:
            if relative.parts[0] == "evals":
                continue
            original = source / relative
            if not original.resolve().is_relative_to(source):
                raise ValueError(f"{original}: supporting file escapes the skill directory")
            target = staged / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(original, target)
        shutil.copytree(
            dataset,
            staged / "evals",
            symlinks=True,
            ignore=lambda directory, _: ["results"] if Path(directory) == dataset else [],
        )
    except (OSError, ValueError):
        shutil.rmtree(workspace, ignore_errors=True)
        raise
    return staged


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare an isolated skill evaluation.")
    parser.add_argument("skill_dir", type=Path)
    parser.add_argument("dataset_dir", type=Path, nargs="?")
    parser.add_argument("--harness", choices=("claude", "codex", "opencode"), default="opencode")
    args = parser.parse_args()
    dataset = args.dataset_dir or REPO / "benchmark/skill-evals" / args.skill_dir.name
    try:
        staged = prepare_eval(
            args.skill_dir, dataset, args.harness, REPO / "tmp/skill-evals"
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(staged)


if __name__ == "__main__":
    main()
