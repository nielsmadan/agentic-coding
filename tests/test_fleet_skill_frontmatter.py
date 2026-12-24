import re
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent / "loadout/studio-agents/skills"
OPERATOR_KEYS = re.compile(r"""\b(hooks|allowed-tools)["']?\s*:""")


def operator_keys(text):
    lines = text.split("\n")
    end = lines.index("---", 1) if "---" in lines[1:] else len(lines)
    return OPERATOR_KEYS.findall("\n".join(lines[1:end]))


class FleetSkillFrontmatterTest(unittest.TestCase):
    def test_frontmatter_ends_only_at_a_bare_delimiter(self):
        text = "---\nname: a\n---x: 1\nhooks:\n  Stop: []\n---\nallowed-tools: prose\n"
        self.assertEqual(operator_keys(text), ["hooks"])

    def test_skills_without_an_owner_set_no_hooks_or_tool_permissions(self):
        skills = sorted(SKILLS.glob("*/SKILL.md"))
        self.assertTrue(skills)
        for skill in skills:
            with self.subTest(skill=skill.parent.name):
                self.assertEqual(operator_keys(skill.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
