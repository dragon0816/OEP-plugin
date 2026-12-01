import shutil
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401 - sets sys.path
from kd_skills import SkillError, load_skill_text, load_skills, parse_yaml, split_frontmatter
from kd_units import Dictionary

VALID = """---
name: meter-like
description: A fictional meter-like line.
productLine: meter-like
version: "1.0.0"
parameters:
  - requirement: current
    spec: current_range
    unit: A
    rule: range-contains
    margin: 1.1
---

Guidance for the model.
"""


class YamlSubsetTest(unittest.TestCase):
    def test_nested_mappings_lists_and_scalars(self):
        value = parse_yaml(
            "name: x\n"
            "flag: true\n"
            "none: null\n"
            "count: 3\n"
            "ratio: 1.25\n"
            "rule: \">=\"\n"
            "tags: [a, 'b c', \"d\"]\n"
            "# a comment\n"
            "items:\n"
            "  - key: one  # trailing comment\n"
            "    nested:\n"
            "      deep: yes\n"
            "  - plain\n"
            "text: >\n"
            "  folded\n"
            "  line\n"
            "block: |\n"
            "  first\n"
            "  second\n")
        self.assertEqual(value["count"], 3)
        self.assertEqual(value["ratio"], 1.25)
        self.assertIs(value["flag"], True)
        self.assertIsNone(value["none"])
        self.assertEqual(value["rule"], ">=")
        self.assertEqual(value["tags"], ["a", "b c", "d"])
        self.assertEqual(value["items"][0], {"key": "one", "nested": {"deep": "yes"}})
        self.assertEqual(value["items"][1], "plain")
        self.assertEqual(value["text"], "folded line")
        self.assertEqual(value["block"], "first\nsecond")

    def test_rejects_ambiguous_yaml(self):
        for text in ("rule: >=\nx: 1\n", "a: {b: 1}\n", "a: 1\na: 2\n", "a:\n\tb: 1\n", "a: 1\n   b: 2\n"):
            with self.subTest(text=text), self.assertRaises(SkillError):
                parse_yaml(text)

    def test_frontmatter_must_be_closed(self):
        with self.assertRaises(SkillError):
            split_frontmatter("---\nname: x\n")
        with self.assertRaises(SkillError):
            split_frontmatter("name: x\n")


class SkillValidationTest(unittest.TestCase):
    def setUp(self):
        self.dictionary = Dictionary.load()

    def test_sample_skills_are_valid(self):
        skills, problems = load_skills(self.dictionary)
        self.assertEqual(problems, [])
        self.assertEqual(sorted(skills), ["probe-like", "scope-like"])
        scope = skills["scope-like"]
        self.assertEqual(scope.rule_for("bandwidth"), {"requirement": "bandwidth", "spec": "analog_bandwidth", "unit": "MHz",
                                                       "rule": ">=", "margin": 1.25, "partialFloor": 1.0})
        self.assertIn("Channel count", scope.body)

    def test_valid_skill(self):
        skill = load_skill_text(VALID, "meter-like", self.dictionary)
        self.assertEqual(skill.product_types, ["instrument", "option", "software", "solution"])
        self.assertEqual(skill.max_cases, 24)

    def problems(self, text, folder="meter-like"):
        with self.assertRaises(SkillError) as caught:
            load_skill_text(text, folder, self.dictionary)
        return str(caught.exception)

    def test_reports_each_problem(self):
        self.assertIn("must equal the folder name", self.problems(VALID, folder="other-line"))
        self.assertIn("rule must be one of", self.problems(VALID.replace("range-contains", "approx")))
        self.assertIn("parameter dictionary", self.problems(VALID.replace("requirement: current", "requirement: torque")))
        self.assertIn("is a voltage unit", self.problems(VALID.replace("unit: A", "unit: V")))
        self.assertIn("margin must be", self.problems(VALID.replace("margin: 1.1", "margin: 0.5")))
        self.assertIn("body must give", self.problems(VALID.replace("Guidance for the model.", "")))
        self.assertIn("unknown keys", self.problems(VALID.replace("version:", "colour: red\nversion:")))
        self.assertIn("includes or equals", self.problems(VALID.replace("requirement: current", "requirement: protocol_decode")))
        self.assertIn("quote the value", self.problems(VALID.replace('rule: range-contains', 'rule: >=')))

    def test_adding_a_product_line_is_adding_a_folder(self):
        folder = Path(tempfile.mkdtemp(prefix="kd-skills-"))
        try:
            shutil.copytree(support.PAYLOAD / "matching-skills", folder / "skills")
            (folder / "skills" / "meter-like").mkdir()
            (folder / "skills" / "meter-like" / "SKILL.md").write_text(VALID, encoding="utf-8")
            (folder / "skills" / "broken-line").mkdir()
            (folder / "skills" / "broken-line" / "SKILL.md").write_text(VALID, encoding="utf-8")
            skills, problems = load_skills(self.dictionary, folder / "skills")
            self.assertIn("meter-like", skills)
            self.assertEqual(len(problems), 1)
            self.assertIn("broken-line", problems[0])
        finally:
            shutil.rmtree(folder)


if __name__ == "__main__":
    unittest.main()
