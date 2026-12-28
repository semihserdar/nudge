from __future__ import annotations

import unittest

from nudge.sources.markdown import Checkbox, checkboxes, frontmatter, plain_line, section


class CheckboxesTest(unittest.TestCase):
    def test_open_and_closed_boxes_in_order(self) -> None:
        text = "- [ ] one\n  * [x] two\n+ [X] three\n- [-] dropped\n- [ ]\n- not a box"

        self.assertEqual(
            checkboxes(text),
            [
                Checkbox("one", checked=False),
                Checkbox("two", checked=True),
                Checkbox("three", checked=True),
                Checkbox("dropped", checked=True),
            ],
        )

    def test_boxes_inside_fenced_code_are_examples_not_tasks(self) -> None:
        text = "```markdown\n- [ ] example\n```\n- [ ] real\n~~~\n- [ ] also example\n~~~"

        self.assertEqual(checkboxes(text), [Checkbox("real", checked=False)])

    def test_indented_lines_belong_to_their_box(self) -> None:
        text = (
            "- [ ] **portal-ui:**\n    - first\n      - nested\n\n\n\n    - second\n\n"
            "- [ ] spaced\n\n\tafter a blank line\n\nNot indented\n    not part of it\n"
            "- [ ] bare\n# Heading\n    code"
        )

        self.assertEqual(
            [box.body for box in checkboxes(text)],
            ["- first\n  - nested\n\n- second", "after a blank line", ""],
        )

    def test_nested_box_is_its_own_task(self) -> None:
        text = "- [ ] parent\n    note\n    - [ ] child\n        about child"

        self.assertEqual(
            checkboxes(text),
            [
                Checkbox("parent", checked=False, body="note"),
                Checkbox("child", checked=False, body="about child"),
            ],
        )

    def test_fenced_code_under_a_box_stays_in_its_body(self) -> None:
        text = "- [ ] run\n  ```sh\nmake\n  - [ ] example\n  ```\n- [ ] next"

        self.assertEqual([box.text for box in checkboxes(text)], ["run", "next"])
        self.assertIn("make", checkboxes(text)[0].body)


class PlainLineTest(unittest.TestCase):
    def test_removes_markdown_marks(self) -> None:
        cases = {
            "##### xlsx memory": "xlsx memory",
            "- **parameter-api:**\xa0`getX()` yok": "parameter-api: getX() yok",
            "##### --threads değeri": "--threads değeri",
            "C# ve __init__.py, 2 * 3": "C# ve __init__.py, 2 * 3",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(plain_line(text), expected)


class FrontmatterTest(unittest.TestCase):
    def test_reads_flat_keys(self) -> None:
        text = "---\nid: 0004\nstatus: active\nrepos: [a, b]\n  nested: no\n---\n# Title"

        self.assertEqual(frontmatter(text), {"id": "0004", "status": "active", "repos": "[a, b]"})

    def test_missing_or_unclosed_block_is_empty(self) -> None:
        self.assertEqual(frontmatter("# Title\nid: 1"), {})
        self.assertEqual(frontmatter("---\nid: 1\n# never closed"), {})


class SectionTest(unittest.TestCase):
    TEXT = "# Doc\n\n## Kararlar\n\n- one\n\n### Detail\nmore\n\n## Rapor\nreport\n"

    def test_body_runs_to_the_next_heading_of_the_same_level(self) -> None:
        self.assertEqual(section(self.TEXT, "Kararlar"), "- one\n\n### Detail\nmore")
        self.assertEqual(section(self.TEXT, "Rapor"), "report")

    def test_absent_heading_is_empty(self) -> None:
        self.assertEqual(section(self.TEXT, "Plan"), "")


if __name__ == "__main__":
    unittest.main()
