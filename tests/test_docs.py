"""The documents stay consistent: links lead somewhere and every decision is indexed."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECISIONS = ROOT / "docs" / "decisions"
_LINK = re.compile(r"\[[^\]]*\]\((?P<target>[^)\s]+)\)")
_CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)


def broken_links(text: str, folder: Path) -> list[str]:
    targets = [match["target"] for match in _LINK.finditer(_CODE.sub("", text))]
    return [
        target
        for target in targets
        if not target.startswith(("http://", "https://", "#"))
        and not (folder / target.partition("#")[0]).exists()
    ]


class DocumentsTest(unittest.TestCase):
    def test_every_relative_link_leads_to_a_file(self) -> None:
        documents = [
            *ROOT.glob("*.md"),
            *(ROOT / "docs").rglob("*.md"),
            *(ROOT / ".claude").rglob("*.md"),
        ]
        self.assertGreater(len(documents), 10)
        for path in documents:
            with self.subTest(path.relative_to(ROOT)):
                self.assertEqual(broken_links(path.read_text("utf-8"), path.parent), [])

    def test_a_broken_link_is_noticed(self) -> None:
        text = "[a](absent.md) [b](README.md) [c](https://example.com) `[d](code.md)`"

        self.assertEqual(broken_links(text, ROOT), ["absent.md"])

    def test_every_decision_is_indexed_once(self) -> None:
        index = (DECISIONS / "README.md").read_text("utf-8")

        for path in DECISIONS.glob("[0-9]*.md"):
            with self.subTest(path.name):
                self.assertEqual(index.count(f"[{path.name[:4]}]({path.name})"), 1)

    def test_claude_code_loads_the_shared_rules(self) -> None:
        self.assertIn("@AGENTS.md", (ROOT / "CLAUDE.md").read_text("utf-8").splitlines())


if __name__ == "__main__":
    unittest.main()
