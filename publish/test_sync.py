import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
import unittest.mock
from dataclasses import dataclass
from pathlib import Path

from publish import sync


@dataclass(frozen=True)
class FakeSkill:
    """Test double matching the shape render_tree needs from loadout's Skill."""

    name: str
    document: Path
    supporting: tuple[Path, ...]


class ManifestTest(unittest.TestCase):
    def test_load_manifest_derives_publish_from_groups(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "skills.toml"
            path.write_text(
                'private = ["c"]\n[groups]\nCore = ["a", "b"]\nExtra = ["d"]\n',
                encoding="utf-8",
            )
            publish, private, local, groups = sync.load_manifest(path)
            self.assertEqual(publish, ["a", "b", "d"])
            self.assertEqual(private, ["c"])
            self.assertEqual(local, [])
            self.assertEqual(groups, [("Core", ["a", "b"]), ("Extra", ["d"])])

    def test_local_skill_may_be_absent_from_the_tree(self):
        errors = sync.manifest_errors(["a"], ["a"], [], ["ghosty"])
        self.assertEqual(errors, [])

    def test_local_skill_present_counts_as_classified(self):
        errors = sync.manifest_errors(["a", "mine"], ["a"], [], ["mine"])
        self.assertEqual(errors, [])

    def test_skill_in_both_publish_and_local_is_an_error(self):
        errors = sync.manifest_errors(["a"], ["a"], [], ["a"])
        self.assertTrue(any("both publish and local" in e for e in errors))

    def test_available_skills_lists_only_directories_with_skill_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "real").mkdir()
            (root / "real" / "SKILL.md").write_text("x", encoding="utf-8")
            (root / "empty").mkdir()
            (root / "README.md").write_text("x", encoding="utf-8")
            self.assertEqual(sync.available_skills(root), ["real"])

    def test_unclassified_skill_is_an_error(self):
        errors = sync.manifest_errors(["a", "b"], ["a"], [])
        self.assertEqual(len(errors), 1)
        self.assertIn("b", errors[0])
        self.assertIn("unclassified", errors[0])

    def test_skill_in_both_lists_is_an_error(self):
        errors = sync.manifest_errors(["a"], ["a"], ["a"])
        self.assertTrue(any("both" in e for e in errors))

    def test_manifest_entry_without_a_skill_is_an_error(self):
        errors = sync.manifest_errors(["a"], ["a", "ghost"], [])
        self.assertTrue(any("no such skill" in e for e in errors))

    def test_fully_classified_manifest_has_no_errors(self):
        self.assertEqual(sync.manifest_errors(["a", "b"], ["a"], ["b"]), [])

    def test_duplicate_publish_entry_is_an_error(self):
        errors = sync.manifest_errors(["a", "b"], ["a", "a"], ["b"])
        self.assertTrue(
            any("a" in e and "more than once" in e and "publish" in e for e in errors)
        )

    def test_duplicate_private_entry_is_an_error(self):
        errors = sync.manifest_errors(["a", "b"], ["a"], ["b", "b"])
        self.assertTrue(
            any("b" in e and "more than once" in e and "private" in e for e in errors)
        )


class GuardTest(unittest.TestCase):
    def test_parse_frontmatter_reads_keys(self):
        text = "---\nname: demo\ndescription: A demo skill.\n---\n\nbody\n"
        self.assertEqual(
            sync.parse_frontmatter(text),
            {"name": "demo", "description": "A demo skill."},
        )

    def test_parse_frontmatter_returns_empty_without_frontmatter(self):
        self.assertEqual(sync.parse_frontmatter("# no frontmatter\n"), {})

    def test_reference_pattern_matches_backticked_name(self):
        pattern = sync.reference_pattern("aiconf")
        self.assertTrue(pattern.search("Claude Code and `aiconf` put project skills"))

    def test_reference_pattern_matches_slash_command(self):
        pattern = sync.reference_pattern("permission")
        self.assertTrue(pattern.search("Use /permission to change permissions."))

    def test_reference_pattern_ignores_path_like_prose(self):
        pattern = sync.reference_pattern("permission")
        self.assertIsNone(pattern.search("Setup/permission/config friction"))

    def test_reference_pattern_ignores_the_bare_word(self):
        pattern = sync.reference_pattern("permission")
        self.assertIsNone(pattern.search("the permission model is fine"))

    def test_personal_path_is_an_error(self):
        text = "---\nname: demo\ndescription: d\n---\nSee ~/ac/nono for details.\n"
        errors = sync.guard_errors("demo", text, [])
        self.assertTrue(any("personal string" in e for e in errors))

    def test_name_must_match_directory(self):
        text = "---\nname: other\ndescription: d\n---\nbody\n"
        errors = sync.guard_errors("demo", text, [])
        self.assertTrue(any("does not match" in e for e in errors))

    def test_description_over_1024_chars_is_an_error(self):
        text = "---\nname: demo\ndescription: " + ("x" * 1025) + "\n---\nbody\n"
        errors = sync.guard_errors("demo", text, [])
        self.assertTrue(any("description" in e for e in errors))

    def test_description_with_pipe_is_an_error(self):
        text = "---\nname: demo\ndescription: grep | head examples\n---\nbody\n"
        errors = sync.guard_errors("demo", text, [])
        self.assertTrue(any("README table" in e for e in errors))

    def test_reference_to_private_skill_is_an_error(self):
        text = "---\nname: demo\ndescription: d\n---\nRun `aiconf` first.\n"
        errors = sync.guard_errors("demo", text, ["aiconf"])
        self.assertTrue(any("aiconf" in e for e in errors))

    def test_private_reference_reports_line_and_every_occurrence(self):
        text = (
            "---\nname: demo\ndescription: d\n---\n"
            "Run `aiconf` first.\nThen `aiconf` again.\n"
        )
        errors = sync.guard_errors("demo", text, ["aiconf"])
        hits = [e for e in errors if "references unpublished skill 'aiconf'" in e]
        self.assertEqual(len(hits), 2)
        self.assertIn("(SKILL.md:5)", hits[0])
        self.assertIn("(SKILL.md:6)", hits[1])

    def test_home_variable_personal_path_is_an_error(self):
        text = "---\nname: demo\ndescription: d\n---\nRun $HOME/rc/bin/tool now.\n"
        errors = sync.guard_errors("demo", text, [])
        self.assertTrue(any("personal string" in e for e in errors))

    def test_clean_skill_has_no_errors(self):
        text = "---\nname: demo\ndescription: A clean skill.\n---\nbody\n"
        self.assertEqual(sync.guard_errors("demo", text, ["aiconf"]), [])

    def test_generic_users_path_in_an_example_is_not_an_error(self):
        # doc/references/principles.md legitimately shows /Users/name/... as a
        # path NOT to write. Only the real identity is a leak.
        text = (
            "---\nname: demo\ndescription: d\n---\n"
            "Bad: `/Users/name/projects/app`. Check for `/Users/` in docs.\n"
        )
        self.assertEqual(sync.guard_errors("demo", text, []), [])

    def test_marker_is_reported_by_marker_errors_not_guard_errors(self):
        text = "---\nname: demo\ndescription: d\n---\n::: claude\nx\n:::\n"
        self.assertEqual(sync.guard_errors("demo", text, []), [])
        self.assertTrue(sync.marker_errors("demo", text))

    def test_parse_frontmatter_folded_scalar_reads_full_value(self):
        text = (
            "---\n"
            "name: demo\n"
            "description: >\n"
            "  First folded line.\n"
            "  Second folded line.\n"
            "---\nbody\n"
        )
        self.assertEqual(
            sync.parse_frontmatter(text)["description"],
            "First folded line. Second folded line.",
        )

    def test_parse_frontmatter_literal_scalar_reads_full_value(self):
        text = "---\nname: demo\ndescription: |-\n  one\n  two\n---\nbody\n"
        self.assertEqual(sync.parse_frontmatter(text)["description"], "one two")

    def test_folded_description_over_1024_chars_is_an_error(self):
        folded = "".join(f"  {'x' * 80}\n" for _ in range(14))
        text = "---\nname: demo\ndescription: >\n" + folded + "---\nbody\n"
        errors = sync.guard_errors("demo", text, [])
        self.assertTrue(any("max 1024" in e for e in errors))

    def test_parse_frontmatter_plain_multiline_value_joined(self):
        text = (
            "---\n"
            "name: demo\n"
            "description: starts here\n"
            "  and continues\n"
            "  across lines\n"
            "---\nbody\n"
        )
        self.assertEqual(
            sync.parse_frontmatter(text)["description"],
            "starts here and continues across lines",
        )

    def test_parse_frontmatter_fence_with_trailing_whitespace_terminates(self):
        text = "---\nname: demo\n--- \nname: hijack\n"
        self.assertEqual(sync.parse_frontmatter(text), {"name": "demo"})

    def test_parse_frontmatter_without_closing_fence_returns_empty(self):
        self.assertEqual(sync.parse_frontmatter("---\nname: demo\n"), {})

    def test_parse_frontmatter_does_not_absorb_body_keys(self):
        text = "---\nname: demo\n---\nbody\nstatus: hijacked\n"
        self.assertEqual(sync.parse_frontmatter(text), {"name": "demo"})

    def test_parse_frontmatter_strips_only_balanced_quotes(self):
        text = "---\nname: \"demo\"\ndescription: don't do 'this'\n---\nbody\n"
        parsed = sync.parse_frontmatter(text)
        self.assertEqual(parsed["name"], "demo")
        self.assertEqual(parsed["description"], "don't do 'this'")

    def test_personal_string_error_includes_line_number(self):
        text = "---\nname: demo\ndescription: d\n---\nbody\nSee ~/ac/nono here.\n"
        errors = sync.guard_errors("demo", text, [])
        self.assertTrue(any("SKILL.md:6" in e for e in errors))

    def test_parse_frontmatter_folded_scalar_with_chomping(self):
        text = "---\nname: demo\ndescription: >-\n  one\n  two\n---\nbody\n"
        self.assertEqual(sync.parse_frontmatter(text)["description"], "one two")

    def test_parse_frontmatter_folded_scalar_with_indentation_indicator(self):
        text = "---\nname: demo\ndescription: >2\n  one\n  two\n---\nbody\n"
        self.assertEqual(sync.parse_frontmatter(text)["description"], "one two")

    def test_parse_frontmatter_empty_value_does_not_swallow_next_key(self):
        text = "---\nname: demo\ndescription:\nversion: 3\n---\nbody\n"
        parsed = sync.parse_frontmatter(text)
        self.assertEqual(parsed["description"], "")
        self.assertEqual(parsed["version"], "3")

    def test_parse_frontmatter_indented_mapping_leaves_other_keys_intact(self):
        text = (
            "---\n"
            "name: demo\n"
            "metadata:\n"
            "  author: x\n"
            "  tags: a\n"
            "description: real one\n"
            "---\nbody\n"
        )
        parsed = sync.parse_frontmatter(text)
        self.assertEqual(parsed["name"], "demo")
        self.assertEqual(parsed["description"], "real one")


class MarkerTest(unittest.TestCase):
    def test_marker_inside_backtick_fence_is_not_an_error(self):
        text = "body\n```markdown\n::: claude\ncontent\n:::\n```\nafter\n"
        self.assertEqual(sync.marker_errors("demo", text), [])

    def test_marker_outside_fence_is_an_error(self):
        text = "body\n::: claude\ncontent\n:::\n"
        errors = sync.marker_errors("demo", text)
        self.assertTrue(any("demo" in e and ":::" in e for e in errors))

    def test_marker_inside_tilde_fence_is_not_an_error(self):
        text = "body\n~~~\n::: claude\n~~~\nafter\n"
        self.assertEqual(sync.marker_errors("demo", text), [])

    def test_indented_fence_lines_still_open_and_close(self):
        text = "body\n  ```\n::: claude\n  ```\nafter\n"
        self.assertEqual(sync.marker_errors("demo", text), [])

    def test_marker_after_a_closed_fence_is_an_error(self):
        text = "```\nsafe\n```\n::: claude\n"
        self.assertTrue(sync.marker_errors("demo", text))

    def test_partial_include_example_inside_a_fence_is_allowed(self):
        text = '````markdown\n```markdown\n--8<-- "example.md"\n```\n````\n'
        self.assertEqual(sync.marker_errors("demo", text), [])

    def test_partial_include_after_a_closed_fence_is_an_error(self):
        text = '```markdown\n--8<-- "example.md"\n```\n\n--8<-- "unresolved.md"\n'
        self.assertEqual(
            sync.marker_errors("demo", text),
            ["demo: still contains a partial include after rendering"],
        )


class TreeGuardTest(unittest.TestCase):
    def _write_skill(self, skills_dir, name):
        skill_dir = skills_dir / name
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: A clean skill.\n---\nbody\n",
            encoding="utf-8",
        )
        return skill_dir

    def test_supporting_file_referencing_private_skill_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            skill_dir = self._write_skill(tree / "skills", "demo")
            (skill_dir / "reference.md").write_text(
                "Intro line.\nRun `aiconf` first.\n", encoding="utf-8"
            )
            errors = sync.tree_guard_errors(tree, ["aiconf"])
            self.assertTrue(
                any(
                    "demo/reference.md:2: references unpublished skill 'aiconf'" in e
                    for e in errors
                )
            )

    def test_line_start_reference_gets_the_right_line_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            skill_dir = self._write_skill(tree / "skills", "demo")
            (skill_dir / "reference.md").write_text(
                "Intro line.\nSecond line.\n/aiconf is here.\n", encoding="utf-8"
            )
            errors = sync.tree_guard_errors(tree, ["aiconf"])
            self.assertTrue(
                any(
                    "demo/reference.md:3: references unpublished skill 'aiconf'" in e
                    for e in errors
                )
            )

    def test_every_reference_occurrence_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            skill_dir = self._write_skill(tree / "skills", "demo")
            (skill_dir / "reference.md").write_text(
                "Run `aiconf` first.\nThen `aiconf` again.\n", encoding="utf-8"
            )
            errors = sync.tree_guard_errors(tree, ["aiconf"])
            hits = [e for e in errors if "references unpublished skill" in e]
            self.assertEqual(len(hits), 2)

    def test_supporting_file_personal_string_error_includes_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            skill_dir = self._write_skill(tree / "skills", "demo")
            (skill_dir / "notes.md").write_text(
                "clean line\nsee /Users/nielsmadan/x\n", encoding="utf-8"
            )
            errors = sync.tree_guard_errors(tree, [])
            self.assertTrue(
                any("demo/notes.md:2: personal string" in e for e in errors)
            )

    def test_skill_directory_without_skill_md_is_an_error_not_an_exception(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            skills_dir = tree / "skills"
            self._write_skill(skills_dir, "good")
            (skills_dir / "broken").mkdir()
            errors = sync.tree_guard_errors(tree, [])
            self.assertTrue(any("broken" in e and "SKILL.md" in e for e in errors))
            self.assertFalse(any("good" in e for e in errors))

    def test_missing_skills_directory_is_a_single_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            errors = sync.tree_guard_errors(Path(tmp), [])
            self.assertEqual(len(errors), 1)


class RenderTest(unittest.TestCase):
    def test_swap_banner_replaces_loadout_banner(self):
        text = (
            "---\nname: demo\n---\n\n"
            "<!-- Generated by loadout from skills/demo/. Edits here are replaced"
            " on the next sync. -->\n\nbody\n"
        )
        result = sync.swap_banner(text)
        self.assertNotIn("loadout", result)
        self.assertIn("github.com/nielsmadan/agentic-coding", result)

    def test_swap_banner_leaves_text_without_a_banner_alone(self):
        text = "---\nname: demo\n---\n\nbody\n"
        self.assertEqual(sync.swap_banner(text), text)

    def test_render_tree_writes_selected_skills_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src"
            (source / "keep").mkdir(parents=True)
            (source / "keep" / "SKILL.md").write_text("KEEP", encoding="utf-8")
            (source / "drop").mkdir(parents=True)
            (source / "drop" / "SKILL.md").write_text("DROP", encoding="utf-8")
            skills = [
                FakeSkill("keep", source / "keep" / "SKILL.md", ()),
                FakeSkill("drop", source / "drop" / "SKILL.md", ()),
            ]
            out = root / "out"
            out.mkdir()
            sync.render_tree(out, ["keep"], skills, lambda s, h: f"rendered:{s.name}")
            self.assertTrue((out / "skills" / "keep" / "SKILL.md").is_file())
            self.assertFalse((out / "skills" / "drop").exists())
            self.assertEqual(
                (out / "skills" / "keep" / "SKILL.md").read_text(encoding="utf-8"),
                "rendered:keep",
            )

    def test_render_tree_copies_supporting_files_preserving_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = root / "src" / "demo"
            (skill_dir / "scripts").mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("x", encoding="utf-8")
            script = skill_dir / "scripts" / "run.sh"
            script.write_text("#!/bin/sh\n", encoding="utf-8")
            script.chmod(0o755)
            out = root / "out"
            out.mkdir()
            skills = [
                FakeSkill("demo", skill_dir / "SKILL.md", (Path("scripts/run.sh"),))
            ]
            sync.render_tree(out, ["demo"], skills, lambda s, h: "x")
            copied = out / "skills" / "demo" / "scripts" / "run.sh"
            self.assertTrue(copied.is_file())
            self.assertTrue(copied.stat().st_mode & 0o111)

    def test_render_failure_preserves_the_previous_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            previous = out / "skills" / "demo" / "SKILL.md"
            previous.parent.mkdir(parents=True)
            previous.write_text("Previous render\n", encoding="utf-8")
            skill = FakeSkill("demo", Path(tmp) / "src" / "demo" / "SKILL.md", ())
            render = unittest.mock.Mock(side_effect=ValueError("missing partial"))

            with self.assertRaisesRegex(ValueError, "missing partial"):
                sync.render_tree(out, ["demo"], [skill], render)

            self.assertEqual(previous.read_text(encoding="utf-8"), "Previous render\n")

    def test_unresolved_partial_preserves_the_previous_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            previous = out / "skills" / "demo" / "SKILL.md"
            previous.parent.mkdir(parents=True)
            previous.write_text("Previous render\n", encoding="utf-8")
            skill = FakeSkill("demo", Path(tmp) / "src" / "demo" / "SKILL.md", ())

            errors = sync.render_tree(
                out, ["demo"], [skill], lambda s, h: '--8<-- "unresolved.md"\n'
            )

            self.assertEqual(
                errors, ["demo: still contains a partial include after rendering"]
            )
            self.assertEqual(previous.read_text(encoding="utf-8"), "Previous render\n")

    def test_load_loadout_reports_shadowed_package_as_guidance(self):
        # The namespace-package shadow raises plain ImportError ("cannot import
        # name ... (unknown location)"), not ModuleNotFoundError — the handler
        # must turn that into guidance, not a traceback.
        shadow = ImportError(
            "cannot import name 'discover_skills' from 'loadout.skills' "
            "(unknown location)"
        )
        with unittest.mock.patch("builtins.__import__", side_effect=shadow):
            with self.assertRaises(SystemExit) as ctx:
                sync.load_loadout()
        self.assertIn("not importable", str(ctx.exception))

    def test_render_tree_preserves_github_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = root / "src" / "demo"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("x", encoding="utf-8")
            out = root / "out"
            (out / ".github" / "workflows").mkdir(parents=True)
            keeper = out / ".github" / "workflows" / "sync.yml"
            keeper.write_text("name: sync\n", encoding="utf-8")
            (out / "skills" / "stale").mkdir(parents=True)
            skills = [FakeSkill("demo", skill_dir / "SKILL.md", ())]
            sync.render_tree(out, ["demo"], skills, lambda s, h: "x")
            self.assertTrue(keeper.is_file())
            self.assertFalse((out / "skills" / "stale").exists())

    def test_render_tree_rejects_absolute_supporting_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = root / "src" / "demo"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("x", encoding="utf-8")
            out = root / "out"
            out.mkdir()
            skills = [FakeSkill("demo", skill_dir / "SKILL.md", (Path("/etc/passwd"),))]
            with self.assertRaises(ValueError) as ctx:
                sync.render_tree(out, ["demo"], skills, lambda s, h: "x")
            self.assertIn("escapes the skill directory", str(ctx.exception))

    def test_render_tree_rejects_parent_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = root / "src" / "demo"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("x", encoding="utf-8")
            (root / "src" / "secret.md").write_text("s", encoding="utf-8")
            out = root / "out"
            out.mkdir()
            skills = [
                FakeSkill("demo", skill_dir / "SKILL.md", (Path("../secret.md"),))
            ]
            with self.assertRaises(ValueError) as ctx:
                sync.render_tree(out, ["demo"], skills, lambda s, h: "x")
            self.assertIn("escapes the skill directory", str(ctx.exception))

    def test_render_tree_rejects_symlinked_supporting_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = root / "src" / "demo"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("x", encoding="utf-8")
            real = root / "outside.md"
            real.write_text("real", encoding="utf-8")
            (skill_dir / "link.md").symlink_to(real)
            out = root / "out"
            out.mkdir()
            skills = [FakeSkill("demo", skill_dir / "SKILL.md", (Path("link.md"),))]
            with self.assertRaises(ValueError) as ctx:
                sync.render_tree(out, ["demo"], skills, lambda s, h: "x")
            self.assertIn("symlinked supporting file refused", str(ctx.exception))


def _banner_render(skill, harness):
    return (
        f"---\nname: {skill.name}\ndescription: A clean skill.\n---\n\n"
        f"<!-- Generated by loadout from skills/{skill.name}/. Edits here are "
        "replaced on the next sync. -->\n\nbody\n"
    )


class BuildTest(unittest.TestCase):
    def _setup(self, tmp, publish, skill_names):
        root = Path(tmp)
        manifest = root / "skills.toml"
        listed = ", ".join(f'"{name}"' for name in publish)
        manifest.write_text(
            f"private = []\n[groups]\nAll = [{listed}]\n", encoding="utf-8"
        )
        skills_root = root / "src"
        for name in skill_names:
            skill_dir = skills_root / name
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("source", encoding="utf-8")
        out = root / "out"
        out.mkdir()
        return manifest, skills_root, out

    def _loader(self, skills_root, names, render=_banner_render):
        def discover(root):
            return [
                FakeSkill(name, skills_root / name / "SKILL.md", ()) for name in names
            ]

        return lambda: (discover, render)

    def test_manifest_error_returns_early_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, skills_root, out = self._setup(tmp, ["alpha", "ghost"], ["alpha"])
            called = []

            def loader():
                called.append(True)
                return (lambda root: [], _banner_render)

            errors, warnings = sync.build(
                out, manifest_path=manifest, skills_roots=[skills_root], loader=loader
            )
            self.assertTrue(any("no such skill" in e for e in errors))
            self.assertEqual(warnings, [])
            self.assertEqual(called, [])
            self.assertFalse((out / "skills").exists())
            self.assertFalse((out / "README.md").exists())

    def test_happy_path_writes_sorted_artifacts_without_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, skills_root, out = self._setup(
                tmp, ["beta", "alpha"], ["alpha", "beta"]
            )
            errors, warnings = sync.build(
                out,
                manifest_path=manifest,
                skills_roots=[skills_root],
                loader=self._loader(skills_root, ["alpha", "beta"]),
            )
            self.assertEqual(errors, [])
            self.assertEqual(warnings, [])
            for name in ("alpha", "beta"):
                document = out / "skills" / name / "SKILL.md"
                self.assertTrue(document.is_file())
                self.assertIn(sync.PROVENANCE, document.read_text(encoding="utf-8"))
            for relative in (
                "README.md",
                "LICENSE",
                ".claude-plugin/marketplace.json",
                ".claude-plugin/plugin.json",
            ):
                self.assertTrue((out / relative).is_file(), relative)
            readme = (out / "README.md").read_text(encoding="utf-8")
            self.assertLess(readme.index("`alpha`"), readme.index("`beta`"))

    def _codex_version(self, out):
        manifest = out / ".codex-plugin" / "plugin.json"
        return json.loads(manifest.read_text(encoding="utf-8"))["version"]

    def test_version_bumps_only_when_the_published_tree_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, skills_root, out = self._setup(tmp, ["alpha"], ["alpha"])

            def render_with(body):
                return sync.build(
                    out,
                    manifest_path=manifest,
                    skills_roots=[skills_root],
                    loader=self._loader(
                        skills_root,
                        ["alpha"],
                        lambda skill, harness: _banner_render(skill, harness) + body,
                    ),
                )

            self.assertEqual(render_with("one"), ([], []))
            self.assertEqual(self._codex_version(out), sync.PLUGIN_VERSION)
            render_with("one")
            self.assertEqual(self._codex_version(out), sync.PLUGIN_VERSION)
            render_with("two")
            major, minor, patch = sync.PLUGIN_VERSION.split(".")
            self.assertEqual(
                self._codex_version(out), f"{major}.{minor}.{int(patch) + 1}"
            )

    def test_check_render_reports_errors_from_a_scratch_render(self):
        with unittest.mock.patch.object(
            sync, "build", return_value=(["alpha: broken"], [])
        ) as build:
            self.assertEqual(sync.check_render(), ["alpha: broken"])
        rendered_into = build.call_args.args[0]
        self.assertFalse(rendered_into.exists())

    def test_skill_missing_from_discover_is_an_error_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, skills_root, out = self._setup(
                tmp, ["alpha", "ghost"], ["alpha", "ghost"]
            )
            errors, _ = sync.build(
                out,
                manifest_path=manifest,
                skills_roots=[skills_root],
                loader=self._loader(skills_root, ["alpha"]),
            )
            self.assertIn(
                "ghost: not rendered (missing from discover_skills output)", errors
            )

    def test_render_without_banner_is_a_provenance_error(self):
        def render(skill, harness):
            return f"---\nname: {skill.name}\ndescription: d\n---\n\nbody\n"

        with tempfile.TemporaryDirectory() as tmp:
            manifest, skills_root, out = self._setup(tmp, ["alpha"], ["alpha"])
            errors, _ = sync.build(
                out,
                manifest_path=manifest,
                skills_roots=[skills_root],
                loader=self._loader(skills_root, ["alpha"], render),
            )
            self.assertIn("alpha: missing provenance header", errors)

    def test_out_of_fence_marker_in_render_is_an_error(self):
        def render(skill, harness):
            return _banner_render(skill, harness) + "::: claude\nx\n:::\n"

        with tempfile.TemporaryDirectory() as tmp:
            manifest, skills_root, out = self._setup(tmp, ["alpha"], ["alpha"])
            errors, warnings = sync.build(
                out,
                manifest_path=manifest,
                skills_roots=[skills_root],
                loader=self._loader(skills_root, ["alpha"], render),
            )
            self.assertTrue(
                any("still contains ::: harness markers" in e for e in errors)
            )
            self.assertEqual(warnings, [])


class SourceErrorsTest(unittest.TestCase):
    def _setup(self, tmp, publish):
        root = Path(tmp)
        manifest = root / "skills.toml"
        listed = ", ".join(f'"{name}"' for name in publish)
        manifest.write_text(
            f"private = []\n[groups]\nAll = [{listed}]\n", encoding="utf-8"
        )
        skills_root = root / "src"
        skills_root.mkdir()
        return manifest, skills_root

    def test_personal_string_in_source_skill_md_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, skills_root = self._setup(tmp, ["demo"])
            skill_dir = skills_root / "demo"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(
                "line one\nsee ~/ac/nono here\n", encoding="utf-8"
            )
            errors = sync.source_errors(
                manifest_path=manifest,
                skills_roots=[skills_root],
                repo_root=manifest.parent,
            )
            self.assertTrue(
                any("demo/SKILL.md:2: personal string" in e for e in errors)
            )

    def test_personal_string_in_supporting_file_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, skills_root = self._setup(tmp, ["demo"])
            skill_dir = skills_root / "demo" / "refs"
            skill_dir.mkdir(parents=True)
            (skills_root / "demo" / "SKILL.md").write_text("clean\n", encoding="utf-8")
            (skill_dir / "notes.md").write_text(
                "a\nb\n/Users/nielsmadan/x\n", encoding="utf-8"
            )
            errors = sync.source_errors(
                manifest_path=manifest,
                skills_roots=[skills_root],
                repo_root=manifest.parent,
            )
            self.assertTrue(
                any("demo/refs/notes.md:3: personal string" in e for e in errors)
            )

    def test_compiled_bytecode_does_not_trip_the_source_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, skills_root = self._setup(tmp, ["demo"])
            skill_dir = skills_root / "demo"
            cache = skill_dir / "scripts" / "__pycache__"
            cache.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("clean\n", encoding="utf-8")
            (cache / "demo.cpython-313.pyc").write_bytes(b"/Users/nielsmadan/x\x00")

            self.assertEqual(
                sync.source_errors(
                    manifest_path=manifest,
                    skills_roots=[skills_root],
                    repo_root=manifest.parent,
                ),
                [],
            )

    def test_source_scan_checks_the_resolved_partial_and_skips_fenced_examples(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, skills_root = self._setup(tmp, ["demo"])
            skill_dir = skills_root / "demo"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(
                '````markdown\n```markdown\n--8<-- "example.md"\n```\n````\n\n'
                '--8<-- "scope.md"\n',
                encoding="utf-8",
            )
            partials = manifest.parent / "kits" / "partials"
            partials.mkdir(parents=True)
            (partials / "scope.md").write_text(
                "::: codex\nUse ~/ac.\n:::\n", encoding="utf-8"
            )
            (partials / "example.md").write_text("Use ~/wrksp.\n", encoding="utf-8")

            self.assertEqual(
                sync.source_errors(
                    manifest_path=manifest,
                    skills_roots=[skills_root],
                    repo_root=manifest.parent,
                ),
                ["kits/partials/scope.md:2: personal string '~/ac'"],
            )

    def test_source_scan_skips_partials_loadout_would_refuse(self):
        for obstruction in ("symlinked kit root", "invalid first choice"):
            with (
                self.subTest(obstruction=obstruction),
                tempfile.TemporaryDirectory() as tmp,
            ):
                manifest, skills_root = self._setup(tmp, ["demo"])
                skill_dir = skills_root / "demo"
                skill_dir.mkdir()
                (skill_dir / "SKILL.md").write_text(
                    '--8<-- "scope.md"\n', encoding="utf-8"
                )
                kit_root = manifest.parent / "kits"
                if obstruction == "symlinked kit root":
                    target = manifest.parent / "linked"
                    target.mkdir()
                    kit_root.symlink_to(target)
                else:
                    (manifest.parent / "partials" / "scope.md").mkdir(parents=True)
                partial = kit_root / "partials" / "scope.md"
                partial.parent.mkdir(parents=True)
                partial.write_text("Use ~/ac.\n", encoding="utf-8")

                self.assertEqual(
                    sync.source_errors(
                        manifest_path=manifest,
                        skills_roots=[skills_root],
                        repo_root=manifest.parent,
                    ),
                    [],
                )

    def test_markers_and_private_references_in_source_are_not_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest, skills_root = self._setup(tmp, ["demo"])
            skill_dir = skills_root / "demo"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(
                "---\nname: other\n---\n::: claude\nRun `aiconf` first.\n:::\n",
                encoding="utf-8",
            )
            self.assertEqual(
                sync.source_errors(
                    manifest_path=manifest,
                    skills_roots=[skills_root],
                    repo_root=manifest.parent,
                ),
                [],
            )


class OverrideTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manifest = self.root / "skills.toml"
        self.manifest.write_text(
            'private = ["hidden"]\nlocal = ["local-only"]\n'
            '[groups]\nCore = ["demo", "other"]\n',
            encoding="utf-8",
        )
        self.sources = self.root / "src"
        self.overrides = self.root / "overrides"
        self.out = self.root / "out"
        self.out.mkdir()
        for name in ("demo", "other", "hidden"):
            self._write_skill(
                self.sources, name, f"Default {name}.", "Default workflow."
            )

    def _write_skill(self, root, name, description, body):
        directory = root / name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: {description}\n---\n\n{body}\n",
            encoding="utf-8",
        )
        return directory

    def _discover(self, root):
        return [
            FakeSkill(
                directory.name,
                directory / "SKILL.md",
                tuple(
                    path.relative_to(directory)
                    for path in sorted(directory.rglob("*"))
                    if path.is_file() and path.name != "SKILL.md"
                ),
            )
            for directory in sorted(root.iterdir())
            if directory.is_dir() and (directory / "SKILL.md").is_file()
        ]

    def _render(self, skill, harness):
        banner = f"<!-- Generated by loadout from skills/{skill.name}/. -->\n"
        return skill.document.read_text(encoding="utf-8").replace(
            "\n---\n", f"\n---\n\n{banner}", 1
        )

    def _build(self):
        return sync.build(
            self.out,
            manifest_path=self.manifest,
            skills_roots=[self.sources],
            loader=lambda: (self._discover, self._render),
        )

    def _assert_rejected(self, message):
        self.assertIn(
            message,
            sync.check_manifest(
                manifest_path=self.manifest, skills_roots=[self.sources]
            ),
        )
        self.assertIn(
            message,
            sync.source_errors(
                manifest_path=self.manifest,
                skills_roots=[self.sources],
                repo_root=self.manifest.parent,
            ),
        )
        sentinel = self.out / "keep.txt"
        sentinel.write_text("Previous output", encoding="utf-8")
        loader = unittest.mock.Mock()
        errors, warnings = sync.build(
            self.out,
            manifest_path=self.manifest,
            skills_roots=[self.sources],
            loader=loader,
        )
        self.assertIn(message, errors)
        self.assertEqual(warnings, [])
        loader.assert_not_called()
        self.assertEqual(list(self.out.iterdir()), [sentinel])
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "Previous output")

    def test_override_replaces_whole_directory_and_removal_restores_default(self):
        default = self.sources / "demo"
        (default / "notes.md").write_text("Default notes", encoding="utf-8")
        (default / "personal.md").write_text("Personal workflow", encoding="utf-8")
        self.assertEqual(self._build(), ([], []))
        other = (self.out / "skills/other/SKILL.md").read_bytes()
        source_files = {path.name: path.read_bytes() for path in default.iterdir()}

        override = self._write_skill(
            self.overrides, "demo", "Public demo.", "Public workflow."
        )
        (self.overrides / "README.md").write_text("Public variants", encoding="utf-8")
        (override / "notes.md").write_text("Public notes", encoding="utf-8")
        (override / "THIRD_PARTY.md").write_text("Upstream notice", encoding="utf-8")
        script = override / "scripts/run.sh"
        script.parent.mkdir()
        script.write_text("#!/bin/sh\nprintf 'public\\n'\n", encoding="utf-8")
        script.chmod(0o755)

        self.assertEqual(self._build(), ([], []))
        published = self.out / "skills/demo"
        self.assertEqual(
            sorted(
                str(path.relative_to(published))
                for path in published.rglob("*")
                if path.is_file()
            ),
            ["SKILL.md", "THIRD_PARTY.md", "notes.md", "scripts/run.sh"],
        )
        for relative in ("notes.md", "THIRD_PARTY.md", "scripts/run.sh"):
            self.assertEqual(
                (published / relative).read_bytes(),
                (override / relative).read_bytes(),
            )
        self.assertEqual((published / "scripts/run.sh").stat().st_mode & 0o777, 0o755)
        document = (published / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(
            sync.parse_frontmatter(document)["description"], "Public demo."
        )
        self.assertTrue(document.endswith("Public workflow.\n"))
        self.assertIn(
            "| `demo` | Public demo. |",
            (self.out / "README.md").read_text(encoding="utf-8"),
        )
        self.assertEqual((self.out / "skills/other/SKILL.md").read_bytes(), other)
        self.assertEqual(
            {path.name: path.read_bytes() for path in default.iterdir()}, source_files
        )

        shutil.rmtree(override)
        self.assertEqual(self._build(), ([], []))
        self.assertEqual(
            sorted(path.name for path in published.iterdir()), sorted(source_files)
        )
        self.assertEqual(
            (published / "notes.md").read_text(encoding="utf-8"), "Default notes"
        )
        self.assertIn(
            "| `demo` | Default demo. |",
            (self.out / "README.md").read_text(encoding="utf-8"),
        )

    def test_source_checks_use_public_version_and_keep_checking_other_skills(self):
        self._write_skill(self.sources, "demo", "Personal demo.", "Use ~/ac.")
        (self.sources / "demo/notes.md").write_text("~/wrksp", encoding="utf-8")
        self._write_skill(
            self.overrides, "demo", "Public demo.", "Use the project root."
        )
        self.assertEqual(
            sync.source_errors(
                manifest_path=self.manifest,
                skills_roots=[self.sources],
                repo_root=self.manifest.parent,
            ),
            [],
        )
        self.assertEqual(self._build(), ([], []))
        (self.sources / "other/notes.md").write_text("~/ac", encoding="utf-8")
        self.assertEqual(
            sync.source_errors(
                manifest_path=self.manifest,
                skills_roots=[self.sources],
                repo_root=self.manifest.parent,
            ),
            ["src/other/notes.md:1: personal string '~/ac'"],
        )

    def test_override_publishes_when_local_source_is_absent(self):
        self._write_skill(self.overrides, "demo", "Public demo.", "Public workflow.")
        shutil.rmtree(self.sources / "demo")
        self.assertEqual(
            sync.check_manifest(
                manifest_path=self.manifest, skills_roots=[self.sources]
            ),
            [],
        )
        self.assertEqual(
            sync.source_errors(
                manifest_path=self.manifest,
                skills_roots=[self.sources],
                repo_root=self.manifest.parent,
            ),
            [],
        )
        self.assertEqual(self._build(), ([], []))
        document = (self.out / "skills/demo/SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(document.endswith("Public workflow.\n"))

    def test_source_checks_report_personal_strings_in_override_files(self):
        override = self._write_skill(
            self.overrides, "demo", "Public demo.", "Public workflow."
        )
        for relative in ("SKILL.md", "references/notes.md", "scripts/run.sh"):
            with self.subTest(relative=relative):
                path = override / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                original = path.read_bytes() if path.exists() else None
                path.write_text("Use ~/ac\n", encoding="utf-8")
                self.assertEqual(
                    sync.source_errors(
                        manifest_path=self.manifest,
                        skills_roots=[self.sources],
                        repo_root=self.manifest.parent,
                    ),
                    [f"overrides/demo/{relative}:1: personal string '~/ac'"],
                )
                if original is None:
                    path.unlink()
                else:
                    path.write_bytes(original)

    def test_unpublished_overrides_are_rejected(self):
        for name in ("unknown", "hidden", "local-only"):
            with self.subTest(name=name):
                directory = self._write_skill(
                    self.overrides, name, "An override.", "Body."
                )
                self._assert_rejected(
                    f"overrides/{name}: skill is not listed in a publish group"
                )
                shutil.rmtree(directory)

    def test_incomplete_override_is_rejected_without_falling_back(self):
        (self.overrides / "demo").mkdir(parents=True)
        self._assert_rejected("overrides/demo: missing SKILL.md")

    def test_file_in_place_of_override_is_rejected(self):
        self.overrides.mkdir()
        (self.overrides / "demo").write_text("Incomplete override", encoding="utf-8")
        self._assert_rejected("overrides/demo: expected a skill directory")

    def test_file_in_place_of_overrides_root_is_rejected(self):
        self.overrides.write_text("Wrong path", encoding="utf-8")
        self._assert_rejected("overrides: expected a directory")

    def test_symlinked_override_is_rejected(self):
        self.overrides.mkdir()
        (self.overrides / "demo").symlink_to(self.sources / "demo")
        self._assert_rejected("overrides/demo: symlinked directory refused")

    def test_symlinked_override_document_is_rejected(self):
        directory = self.overrides / "demo"
        directory.mkdir(parents=True)
        (directory / "SKILL.md").symlink_to(self.sources / "demo/SKILL.md")
        self._assert_rejected("overrides/demo: symlinked SKILL.md refused")

    def test_symlinked_overrides_root_is_rejected(self):
        self.overrides.symlink_to(self.sources)
        self._assert_rejected("overrides: symlinked directory refused")

    def test_rendered_override_passes_through_existing_guards(self):
        cases = [
            (
                "---\nname: wrong\ndescription: Public demo.\n---\n",
                "frontmatter name 'wrong'",
            ),
            ("---\nname: demo\n---\n", "description is empty"),
            (
                "---\nname: demo\ndescription: Public demo.\n---\nUse `hidden`.",
                "references unpublished skill 'hidden'",
            ),
        ]
        directory = self._write_skill(self.overrides, "demo", "Public demo.", "Body.")
        for content, message in cases:
            with self.subTest(message=message):
                (directory / "SKILL.md").write_text(content, encoding="utf-8")
                errors, _ = self._build()
                self.assertTrue(any(message in error for error in errors), errors)

    def test_undiscovered_override_is_an_error_without_falling_back(self):
        self._write_skill(self.overrides, "demo", "Public demo.", "Body.")
        errors, _ = sync.build(
            self.out,
            manifest_path=self.manifest,
            skills_roots=[self.sources],
            loader=lambda: (
                lambda root: [] if root == self.overrides else self._discover(root),
                self._render,
            ),
        )
        self.assertIn(
            "demo: not rendered (missing from discover_skills output)", errors
        )


class KitRootTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manifest = self.root / "skills.toml"
        self.manifest.write_text(
            'private = ["hidden"]\n[groups]\nCore = ["demo"]\nLanguage = ["review-x"]\n',
            encoding="utf-8",
        )
        self.globals = self.root / "skills"
        self.kits = self.root / "kits"
        self.roots = [self.globals, self.kits]
        self.out = self.root / "out"
        self.out.mkdir()
        self._write_skill(self.globals, "demo", "Demo.")
        self._write_skill(self.kits, "review-x", "Review X.")
        self._write_skill(self.kits, "hidden", "Hidden.")

    def _write_skill(self, root, name, description):
        directory = root / name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: {description}\n---\n\nBody.\n",
            encoding="utf-8",
        )
        return directory

    def _discover(self, root):
        return [
            FakeSkill(directory.name, directory / "SKILL.md", ())
            for directory in sorted(root.iterdir())
            if (directory / "SKILL.md").is_file()
        ]

    def _render(self, skill, harness):
        banner = f"<!-- Generated by loadout from skills/{skill.name}/. -->\n"
        return skill.document.read_text(encoding="utf-8").replace(
            "\n---\n", f"\n---\n\n{banner}", 1
        )

    def _build(self):
        return sync.build(
            self.out,
            manifest_path=self.manifest,
            skills_roots=self.roots,
            loader=lambda: (self._discover, self._render),
        )

    def test_skills_from_both_roots_are_published(self):
        errors, _ = self._build()
        self.assertEqual(errors, [])
        self.assertEqual(
            sorted(p.name for p in (self.out / "skills").iterdir()),
            ["demo", "review-x"],
        )
        self.assertIn(
            "| `review-x` | Review X. |", (self.out / "README.md").read_text()
        )

    def test_unclassified_kit_skill_is_an_error(self):
        self._write_skill(self.kits, "stray", "Stray.")
        self.assertIn(
            "stray: unclassified — add it to a group, private, or local "
            "in publish/skills.toml",
            sync.check_manifest(manifest_path=self.manifest, skills_roots=self.roots),
        )

    def test_name_defined_in_both_roots_is_an_error(self):
        self._write_skill(self.kits, "demo", "Shadow demo.")
        message = f"demo: defined in both {self.globals} and {self.kits}"
        self.assertIn(
            message,
            sync.check_manifest(manifest_path=self.manifest, skills_roots=self.roots),
        )
        self.assertIn(
            message,
            sync.source_errors(
                manifest_path=self.manifest,
                skills_roots=self.roots,
                repo_root=self.manifest.parent,
            ),
        )
        errors, _ = self._build()
        self.assertIn(message, errors)

    def test_personal_string_in_kit_source_is_reported(self):
        (self.kits / "review-x" / "notes.md").write_text("see ~/ac\n", encoding="utf-8")
        self.assertEqual(
            sync.source_errors(
                manifest_path=self.manifest,
                skills_roots=self.roots,
                repo_root=self.manifest.parent,
            ),
            ["kits/review-x/notes.md:1: personal string '~/ac'"],
        )

    def test_kit_skill_may_override_publicly(self):
        overrides = self.root / "overrides"
        (overrides / "review-x").mkdir(parents=True)
        (overrides / "review-x" / "SKILL.md").write_text(
            "---\nname: review-x\ndescription: Public review X.\n---\n\nBody.\n",
            encoding="utf-8",
        )
        errors, _ = self._build()
        self.assertEqual(errors, [])
        self.assertIn(
            "Public review X.",
            (self.out / "skills" / "review-x" / "SKILL.md").read_text(),
        )


class MainTest(unittest.TestCase):
    def _run_main(self, argv):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                sync.main(argv)
        return ctx.exception.code

    def test_empty_out_does_not_render_into_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = os.getcwd()
            os.chdir(tmp)
            try:
                code = self._run_main(["--out", ""])
            finally:
                os.chdir(cwd)
            self.assertEqual(code, 2)
            self.assertFalse((Path(tmp) / "skills").exists())

    def test_out_and_check_manifest_are_mutually_exclusive(self):
        code = self._run_main(["--check-manifest", "--out", "somewhere"])
        self.assertEqual(code, 2)

    def test_out_and_check_sources_are_mutually_exclusive(self):
        code = self._run_main(["--check-sources", "--out", "somewhere"])
        self.assertEqual(code, 2)

    def test_out_and_check_render_are_mutually_exclusive(self):
        code = self._run_main(["--check-render", "--out", "somewhere"])
        self.assertEqual(code, 2)

    def test_check_render_failure_exits_1_and_reports_each_error_once(self):
        stderr = io.StringIO()
        with unittest.mock.patch.object(
            sync, "check_render", return_value=["alpha: broken"]
        ), unittest.mock.patch.object(
            sync, "check_manifest", return_value=["alpha: broken"]
        ), contextlib.redirect_stderr(stderr):
            code = sync.main(["--check-manifest", "--check-render"])
        self.assertEqual(code, 1)
        self.assertEqual(stderr.getvalue(), "publish: alpha: broken\n")


class VersionTest(unittest.TestCase):
    def test_unchanged_tree_keeps_the_previous_version(self):
        self.assertEqual(sync.next_version("1.0.7", changed=False), "1.0.7")

    def test_changed_tree_bumps_the_patch(self):
        self.assertEqual(sync.next_version("1.0.7", changed=True), "1.0.8")

    def test_first_render_starts_at_the_floor(self):
        self.assertEqual(sync.next_version(None, changed=True, floor="1.0.0"), "1.0.0")

    def test_raised_floor_wins_over_an_older_version(self):
        self.assertEqual(sync.next_version("1.0.7", changed=True, floor="2.0.0"), "2.0.0")

    def test_unparseable_previous_version_falls_back_to_the_floor(self):
        self.assertEqual(sync.next_version("v1", changed=False, floor="1.0.0"), "1.0.0")


class ArtifactTest(unittest.TestCase):
    def test_marketplace_has_no_version_and_root_source(self):
        market = sync.build_marketplace()
        self.assertEqual(market["name"], "nlsmdn")
        self.assertEqual(len(market["plugins"]), 1)
        plugin = market["plugins"][0]
        self.assertEqual(plugin["name"], "nlsmdn")
        self.assertEqual(plugin["source"], "./")
        self.assertNotIn("version", plugin)

    def test_owner_carries_url_not_email(self):
        market = sync.build_marketplace()
        self.assertEqual(market["owner"]["url"], "https://github.com/nielsmadan")
        self.assertNotIn("email", market["owner"])

    def test_plugin_manifest_omits_version(self):
        plugin = sync.build_plugin()
        self.assertEqual(plugin["name"], "nlsmdn")
        self.assertEqual(plugin["license"], "MIT")
        self.assertNotIn("version", plugin)

    def test_readme_lists_every_skill(self):
        readme = sync.build_readme(
            [("Core", [("alpha", "Does alpha."), ("beta", "Does beta.")])]
        )
        self.assertIn("alpha", readme)
        self.assertIn("Does beta.", readme)
        self.assertIn("claude plugin marketplace add nielsmadan/skills", readme)
        self.assertIn("npx skills add nielsmadan/skills", readme)

    def test_readme_states_the_auto_update_caveat(self):
        readme = sync.build_readme([("Core", [("alpha", "Does alpha.")])])
        self.assertIn("auto-update", readme.lower())

    def test_codex_plugin_carries_required_fields_and_a_version(self):
        plugin = sync.build_codex_plugin("1.2.3")
        self.assertEqual(plugin["name"], "nlsmdn")
        self.assertEqual(plugin["version"], "1.2.3")
        self.assertTrue(plugin["description"])
        self.assertEqual(plugin["skills"], "./skills/")
        self.assertEqual(
            plugin["author"],
            {"name": "Niels Madan", "url": "https://github.com/nielsmadan"},
        )
        self.assertEqual(plugin["interface"]["category"], "Developer Tools")

    def test_cursor_plugin_carries_required_fields(self):
        plugin = sync.build_cursor_plugin("1.2.3")
        self.assertEqual(plugin["name"], "nlsmdn")
        self.assertEqual(plugin["version"], "1.2.3")
        self.assertEqual(plugin["skills"], "./skills/")
        self.assertEqual(
            plugin["author"],
            {"name": "Niels Madan", "url": "https://github.com/nielsmadan"},
        )

    def test_agents_marketplace_points_at_the_repo_root(self):
        market = sync.build_agents_marketplace()
        self.assertEqual(market["name"], "nlsmdn")
        entry = market["plugins"][0]
        self.assertEqual(entry["name"], "nlsmdn")
        self.assertEqual(entry["source"], {"source": "local", "path": "./"})

    def test_readme_carries_the_codex_install_command(self):
        readme = sync.build_readme([("Core", [("alpha", "Does alpha.")])])
        self.assertIn("codex plugin marketplace add nielsmadan/skills", readme)

    def test_readme_renders_one_section_per_group(self):
        readme = sync.build_readme(
            [
                ("Code review", [("alpha", "Does alpha.")]),
                ("Docs & writing", [("beta", "Does beta."), ("gamma", "Does gamma.")]),
            ]
        )
        self.assertIn("### Code review", readme)
        self.assertIn("### Docs & writing", readme)
        self.assertIn("| `alpha` | Does alpha. |", readme)
        self.assertIn("3 skills", readme)

    def test_write_artifacts_creates_all_four_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            sync.write_artifacts(out, [("Core", [("alpha", "Does alpha.")])], "1.0.0")
            for relative in (
                ".claude-plugin/marketplace.json",
                ".claude-plugin/plugin.json",
                ".codex-plugin/plugin.json",
                ".cursor-plugin/plugin.json",
                ".agents/plugins/marketplace.json",
                "LICENSE",
                "README.md",
            ):
                self.assertTrue((out / relative).is_file(), relative)


class MarkerFenceTest(unittest.TestCase):
    def test_unbalanced_fence_is_an_error(self):
        text = "# doc\n\n```\nunterminated\n"
        errors = sync.marker_errors("demo", text)
        self.assertIn("unbalanced code fence", errors[0])

    def test_marker_after_unclosed_fence_still_fails(self):
        text = "```\nopen\n\n::: claude\nleaked\n:::\n"
        self.assertTrue(sync.marker_errors("demo", text))


class RenderEscapeTest(unittest.TestCase):
    def test_directory_symlink_escape_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside"
            outside.mkdir()
            (outside / "secret.md").write_text("s", encoding="utf-8")
            skill_dir = root / "src" / "demo"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("x", encoding="utf-8")
            (skill_dir / "references").symlink_to(outside)
            out = root / "out"
            out.mkdir()
            skills = [
                FakeSkill(
                    "demo",
                    skill_dir / "SKILL.md",
                    (Path("references/secret.md"),),
                )
            ]
            with self.assertRaises(ValueError) as ctx:
                sync.render_tree(out, ["demo"], skills, lambda s, h: "x")
            self.assertIn("escapes the skill directory", str(ctx.exception))

    def test_build_reports_render_escape_as_error_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "skills.toml"
            manifest.write_text(
                'private = []\n[groups]\nAll = ["demo"]\n', encoding="utf-8"
            )
            src = root / "skills"
            skill_dir = src / "demo"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "---\nname: demo\ndescription: d\n---\nbody\n", encoding="utf-8"
            )
            skills = [FakeSkill("demo", skill_dir / "SKILL.md", (Path("/etc/passwd"),))]
            loader = lambda: (lambda r: skills, lambda s, h: "x")
            out = root / "out"
            out.mkdir()
            errors, warnings = sync.build(
                out, manifest_path=manifest, skills_roots=[src], loader=loader
            )
            self.assertTrue(any("escapes the skill directory" in e for e in errors))

    def test_failed_build_does_not_write_readme(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "skills.toml"
            manifest.write_text(
                'private = []\n[groups]\nAll = ["demo", "ghostless"]\n',
                encoding="utf-8",
            )
            src = root / "skills"
            for name in ("demo", "ghostless"):
                d = src / name
                d.mkdir(parents=True)
                (d / "SKILL.md").write_text(
                    f"---\nname: {name}\ndescription: d\n---\nbody\n",
                    encoding="utf-8",
                )
            rendered = sync.swap_banner(
                "---\nname: demo\ndescription: d\n---\n\n"
                "<!-- Generated by loadout from skills/demo/. Edits here are"
                " replaced on the next sync. -->\n\nbody\n"
            )
            skills = [FakeSkill("demo", src / "demo" / "SKILL.md", ())]
            loader = lambda: (lambda r: skills, lambda s, h: rendered)
            out = root / "out"
            out.mkdir()
            errors, _ = sync.build(
                out, manifest_path=manifest, skills_roots=[src], loader=loader
            )
            self.assertTrue(any("ghostless: not rendered" in e for e in errors))
            self.assertFalse((out / "README.md").exists())


class SourceErrorsMissingDirTest(unittest.TestCase):
    def test_missing_skill_directory_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "skills.toml"
            manifest.write_text(
                'private = []\n[groups]\nAll = ["ghost"]\n', encoding="utf-8"
            )
            errors = sync.source_errors(
                manifest_path=manifest,
                skills_roots=[root / "skills"],
                repo_root=manifest.parent,
            )
            self.assertTrue(any("ghost: no such skill directory" in e for e in errors))


class RealTreeTest(unittest.TestCase):
    def test_live_tree_is_fully_classified(self):
        self.assertEqual(sync.check_manifest(), [])

    def test_live_publish_sources_carry_no_personal_strings(self):
        self.assertEqual(sync.source_errors(), [])

    def test_check_flags_compose(self):
        self.assertEqual(sync.main(["--check-manifest", "--check-sources"]), 0)

    def test_public_crew_ships_the_local_scripts(self):
        root = Path(__file__).resolve().parent.parent
        for script in ("crew.py", "test_crew.py"):
            with self.subTest(script=script):
                self.assertEqual(
                    (root / "publish/overrides/crew/scripts" / script).read_bytes(),
                    (root / "loadout/skills/crew/scripts" / script).read_bytes(),
                )


if __name__ == "__main__":
    unittest.main()
