import re
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent / "loadout/studio-agents/skills"
OPERATOR_KEYS = re.compile(r"""\b(hooks|allowed-tools)["']?\s*:""")


def operator_keys(text):
    frontmatter = text.split("\n---", 1)[0]
    return OPERATOR_KEYS.findall(frontmatter)


class FleetSkillFrontmatterTest(unittest.TestCase):
    def test_skills_without_an_owner_set_no_hooks_or_tool_permissions(self):
        skills = sorted(SKILLS.glob("*/SKILL.md"))
        self.assertTrue(skills)
        for skill in skills:
            with self.subTest(skill=skill.parent.name):
                self.assertEqual(operator_keys(skill.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
