from __future__ import annotations

import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from nudge.config import ObsidianSettings
from nudge.domain import Evidence
from nudge.redact import MASK
from nudge.sources.obsidian import ObsidianSource, obsidian_url, open_tasks
from tests.support import write_note

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


class ObsidianSourceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.vault = Path(tempfile.mkdtemp()) / "My Vault"
        old = NOW - timedelta(days=30)
        write_note(self.vault, "Daily/2026-12-09.md", "- [ ] Commit the fix\n- [x] Done", NOW)
        write_note(self.vault, "Daily/2026-11-01.md", "- [ ] Old task", old)
        write_note(self.vault, "Docker/commands.md", "docker system prune", NOW)
        write_note(self.vault, ".obsidian/workspace.md", "internal", NOW)
        write_note(self.vault, "Daily/secret.md", "token: abcdefgh1234", NOW)

    def source(self, **overrides: object) -> ObsidianSource:
        return ObsidianSource(ObsidianSettings(vault=self.vault, **overrides))  # type: ignore[arg-type]

    def note(self, path: str, **overrides: object) -> Evidence:
        collected = self.source(**overrides).collect(NOW - timedelta(days=1))
        return next(item for item in collected if item.ref == f"obsidian:{path}")

    def test_collects_notes_changed_since_the_cursor(self) -> None:
        refs = {item.ref for item in self.source().collect(NOW - timedelta(days=1))}

        self.assertEqual(
            refs,
            {
                "obsidian:Daily/2026-12-09.md",
                "obsidian:Docker/commands.md",
                "obsidian:Daily/secret.md",
            },
        )

    def test_include_folders_limit_the_scan(self) -> None:
        source = self.source(include_folders=("Daily",))

        refs = {item.ref for item in source.collect(NOW - timedelta(days=60))}

        self.assertEqual(
            refs,
            {
                "obsidian:Daily/2026-12-09.md",
                "obsidian:Daily/2026-11-01.md",
                "obsidian:Daily/secret.md",
            },
        )

    def test_include_folders_accept_nested_folders_and_single_notes(self) -> None:
        # The folder name is stored decomposed on disk and written composed in the settings.
        write_note(self.vault, "Projects/A\u0063\u0327\u0131k/in.md", "x", NOW)
        write_note(self.vault, "Projects/A\u0063\u0327\u0131k/sub/deep.md", "x", NOW)
        write_note(self.vault, "Projects/A\u0063\u0327\u0131k 2/similar.md", "x", NOW)
        write_note(self.vault, "Projects/pass.md", "x", NOW)
        source = self.source(include_folders=("Projects/A\u00e7\u0131k", "Docker/commands.md"))

        names = {item.title.rsplit("/", 1)[-1] for item in source.collect(NOW - timedelta(days=1))}

        self.assertEqual(names, {"in", "deep", "commands"})

    def test_evidence_carries_open_task_count_and_app_link(self) -> None:
        note = self.note("Daily/2026-12-09.md")

        self.assertEqual(note.meta["open_tasks"], "1")
        self.assertEqual(note.url, "obsidian://open?vault=My%20Vault&file=Daily/2026-12-09")
        self.assertEqual(note.timestamp, NOW)

    def test_secrets_are_masked(self) -> None:
        self.assertEqual(self.note("Daily/secret.md").text, f"token: {MASK}")

    def test_long_notes_are_truncated(self) -> None:
        write_note(self.vault, "Daily/long.md", "x" * 50, NOW)

        note = self.note("Daily/long.md", max_note_chars=10)

        self.assertTrue(note.text.startswith("x" * 10))
        self.assertIn("40 characters omitted", note.text)

    def test_a_link_that_leads_out_of_the_folder_is_not_read(self) -> None:
        outside = self.vault.parent / "outside.md"
        outside.write_text("- [ ] private", encoding="utf-8")
        (self.vault / "Daily" / "link.md").symlink_to(outside)
        (self.vault / "Daily" / "inner.md").symlink_to(self.vault / "Docker" / "commands.md")

        paths = {note.path for note in self.source().tasks(NOW - timedelta(days=1))}

        self.assertNotIn("Daily/link.md", paths)
        self.assertIn("Daily/inner.md", paths)

    def test_tasks_of_changed_notes_include_notes_without_boxes(self) -> None:
        notes = {note.path: note.tasks for note in self.source().tasks(NOW - timedelta(days=1))}

        self.assertEqual(
            [(box.text, box.checked) for box in notes["Daily/2026-12-09.md"]],
            [("Commit the fix", False), ("Done", True)],
        )
        self.assertEqual(notes["Docker/commands.md"], ())
        self.assertNotIn("Daily/2026-11-01.md", notes)

    def test_has_note_stays_inside_the_vault(self) -> None:
        source = self.source()

        self.assertTrue(source.has_note("Daily/2026-12-09.md"))
        self.assertFalse(source.has_note("Daily/absent.md"))
        self.assertFalse(source.has_note("../outside.md"))

    def test_missing_vault_is_unavailable_and_empty(self) -> None:
        source = ObsidianSource(ObsidianSettings(vault=self.vault / "nope"))

        self.assertFalse(source.available())
        self.assertEqual(source.collect(NOW - timedelta(days=365)), [])


class HelpersTest(unittest.TestCase):
    def test_open_tasks_finds_unchecked_boxes_only(self) -> None:
        text = "- [ ] one\n  * [ ] two\n- [x] done\n- [ ]\n+ [ ] three  "
        self.assertEqual(open_tasks(text), ["one", "two", "three"])

    def test_obsidian_url_encodes_names(self) -> None:
        self.assertEqual(
            obsidian_url("Work Vault", "Team/Ayşe notes.md"),
            "obsidian://open?vault=Work%20Vault&file=Team/Ay%C5%9Fe%20notes",
        )


if __name__ == "__main__":
    unittest.main()
