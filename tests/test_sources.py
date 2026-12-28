"""Managing sources: what can be added, what it reads, and what happens to its items."""

from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from nudge.app import Nudge
from nudge.catalog import SourceError, outermost
from nudge.config import ConfigError, Settings
from nudge.core.llm.scripted import ScriptedLLM, call, reply
from nudge.domain import ItemStatus, SourceEntry, SourceKind
from nudge.sources.text import decode
from tests.support import make_repo, settings, write_note

NOW = datetime.now(UTC)


def notes(path: Path, **options: object) -> SourceEntry:
    return replace(SourceEntry(SourceKind.OBSIDIAN, "", path), **options)  # type: ignore[arg-type]


class SourcesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.desktop = self.root / "Desktop notes"
        write_note(self.desktop, "calls.txt", "- [ ] Call the bank", NOW)

    def app(self, configured: Settings | None = None, llm: ScriptedLLM | None = None) -> Nudge:
        app = Nudge(configured or settings(self.root), llm_factory=lambda _: llm or ScriptedLLM([]))
        self.addCleanup(app.close)
        return app

    def open_titles(self, app: Nudge) -> list[str]:
        return sorted(item.title for item in app.items([ItemStatus.OPEN]))


class ImportTest(SourcesTest):
    def test_configured_sources_are_taken_over_with_their_limits(self) -> None:
        vault = self.root / "Vault"
        write_note(vault, "Work/a.md", "x")
        base = settings(self.root, vault=vault, git_roots=(self.root / "repos",))
        assert base.obsidian is not None
        limited = replace(base, obsidian=replace(base.obsidian, include_folders=("Work",)))

        entries = self.app(limited).sources()

        self.assertEqual((entries[0].name, entries[0].path), ("Vault", vault))
        self.assertEqual((entries[0].include, entries[0].tag), (("Work",), "obsidian"))
        self.assertEqual(entries[1].kind, SourceKind.GIT)

    def test_the_file_is_read_once_so_a_removed_source_does_not_come_back(self) -> None:
        configured = settings(self.root, vault=self.desktop)
        app = self.app(configured)
        app.remove_source(app.sources()[0])

        self.assertEqual(self.app(configured).sources(), [])

    def test_a_stored_source_may_not_hold_the_data_directory(self) -> None:
        app = self.app()
        app.save_source(notes(self.desktop))
        app.store.save_source(replace(app.sources()[0], path=self.root))

        with self.assertRaises(ConfigError):
            self.app()


class AddingTest(SourcesTest):
    def assert_refused(self, draft: SourceEntry, message: str) -> None:
        app = self.app()
        with self.assertRaisesRegex(SourceError, message):
            app.save_source(draft)
        self.assertEqual(app.sources(), [])

    def test_unusable_folders_are_refused_with_a_reason(self) -> None:
        empty = self.root / "empty"
        empty.mkdir()
        cases = [
            (notes(self.root / "absent"), "Klasör bulunamadı"),
            (notes(Path("relative")), "tam yolunu"),
            (notes(self.desktop / "calls.txt"), "Klasör bulunamadı"),
            (notes(empty), "dosyası yok"),
            (notes(self.desktop, include=("../secret",)), "içinde bir yol değil"),
            (notes(self.root), "veri klasörü"),
            (SourceEntry(SourceKind.CONTEXT, "", self.desktop), "decisions/"),
            (SourceEntry(SourceKind.GIT, "", self.desktop), "git reposu bulunamadı"),
        ]
        for draft, message in cases:
            with self.subTest(path=draft.path, kind=draft.kind):
                self.assert_refused(draft, message)

    def test_the_same_folder_is_not_added_twice(self) -> None:
        app = self.app()
        app.save_source(notes(self.desktop))

        with self.assertRaisesRegex(SourceError, "zaten ekli"):
            app.save_source(notes(self.desktop / ".." / self.desktop.name))

    def test_preview_tells_what_would_be_read(self) -> None:
        write_note(self.desktop, "old.md", "x", NOW - timedelta(days=90))
        write_note(self.desktop, "photo.png", "x")
        write_note(self.desktop, "log.txt", "x" * 2_000_001)
        write_note(self.desktop, "node_modules/readme.md", "x")

        preview = self.app().check_source(
            notes(self.desktop, first_run_days=7, exclude=("node_modules",))
        )

        self.assertEqual((preview.count, preview.first_reading), (2, 1))
        self.assertEqual(preview.examples, ["calls.txt", "old.md"])
        self.assertEqual((preview.entry.name, preview.entry.is_vault), ("Desktop notes", False))
        self.assertIn("2 MB", preview.warnings[0])

    def test_overlapping_folders_are_reported(self) -> None:
        write_note(self.desktop, "inner/a.md", "x")
        app = self.app()
        app.save_source(notes(self.desktop))

        self.assertIn("iç içe", app.check_source(notes(self.desktop / "inner")).warnings[0])
        app.save_source(replace(app.sources()[0], include=("calls.txt",)))
        self.assertEqual(app.check_source(notes(self.desktop / "inner")).warnings, [])

    def test_a_vault_is_recognised_and_only_its_notes_open_in_obsidian(self) -> None:
        vault = self.root / "Vault"
        write_note(vault, ".obsidian/app.json", "{}")
        write_note(vault, "a.md", "x")
        app = self.app()

        opened = app.save_source(notes(vault))
        plain = app.save_source(notes(self.desktop))

        self.assertEqual(
            app.evidence_link(f"{opened.tag}:a.md"), "obsidian://open?vault=Vault&file=a"
        )
        self.assertIsNone(app.evidence_link(f"{plain.tag}:calls.txt"))

    def test_tree_lists_folders_that_hold_notes(self) -> None:
        write_note(self.desktop, "Work/Plans/a.md", "x")
        write_note(self.desktop, "Pictures/a.png", "x")

        tree = self.app().note_tree(self.desktop)

        self.assertEqual(
            [(n.path, n.is_note) for n in tree], [("Work", False), ("calls.txt", True)]
        )
        self.assertEqual(tree[0].children[0].children[0].path, "Work/Plans/a.md")

    def test_browsing_starts_at_the_nearest_folder_and_marks_what_it_finds(self) -> None:
        write_note(self.root, "Vault/.obsidian/app.json", "{}")
        write_note(self.root, "docs/decisions/0001-a.md", "x")
        write_note(self.root, ".hidden/a.md", "x")
        make_repo(self.root / "repo")

        listing = self.app().browse_folders(str(self.root / "absent" / "deeper"))

        self.assertEqual((listing.path, listing.parent), (self.root, self.root.parent))
        found = {folder.path.name: folder.holds for folder in listing.folders}
        self.assertNotIn(".hidden", found)
        self.assertEqual(found["Desktop notes"], ())
        self.assertEqual(found["Vault"], (SourceKind.OBSIDIAN,))
        self.assertEqual(found["docs"], (SourceKind.CONTEXT,))
        self.assertEqual(found["repo"], (SourceKind.GIT,))

    def test_a_folder_that_may_not_be_entered_is_refused_not_an_error(self) -> None:
        locked = self.root / "locked"
        (locked / "inner").mkdir(parents=True)
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o700)
        app = self.app()

        self.assertFalse(app.browse_folders(str(locked / "inner")).readable)
        self.assertIn(
            locked, [folder.path for folder in app.browse_folders(str(self.root)).folders]
        )
        with self.assertRaisesRegex(SourceError, "açılamıyor"):
            app.check_source(notes(locked / "inner"))

    def test_browsing_without_a_path_starts_at_home_and_stops_at_the_root(self) -> None:
        app = self.app()

        self.assertEqual(app.browse_folders().path, Path.home())
        self.assertEqual(app.browse_folders("relative").path, Path.home())
        self.assertIsNone(app.browse_folders("/").parent)

    def test_follow_up_lists_are_found_by_their_open_lines(self) -> None:
        folder = self.root / "project"
        write_note(folder, "decisions/0001-a.md", "text only")
        write_note(folder, "backlog.md", "- [ ] One\n- [ ] Two\n- [x] Three")
        write_note(folder, "done.md", "- [x] Only closed")
        write_note(folder, "_template.md", "- [ ] Template")
        app = self.app()

        self.assertEqual(app.followup_lists(folder), {"backlog.md": 2})
        write_note(folder, "followups.md", "- [x] Closed")
        self.assertEqual(next(iter(app.followup_lists(folder).items())), ("followups.md", 0))

    def test_a_project_folder_may_use_any_follow_up_list_or_none(self) -> None:
        folder = self.root / "project"
        write_note(folder, "decisions/README.md", "| No | Karar | Durum |\n|---|---|---|\n")
        write_note(folder, "backlog.md", "- [ ] One")
        app = self.app()
        draft = SourceEntry(SourceKind.CONTEXT, "", folder, followups_file="")

        self.assertIsNone(app.check_source(draft).open_followups)
        app.save_source(draft)
        app.track()
        self.assertEqual(self.open_titles(app), [])

        chosen = replace(app.sources()[0], followups_file="backlog.md")
        self.assertEqual(app.check_source(chosen).open_followups, 1)
        app.save_source(chosen)
        app.track()
        self.assertEqual(self.open_titles(app), ["One"])
        with self.assertRaisesRegex(SourceError, "içindeki bir dosya"):
            app.check_source(replace(chosen, followups_file="../outside.md"))

    def test_a_chosen_folder_covers_what_is_inside_it(self) -> None:
        self.assertEqual(outermost(["Work/a.md", "Work", "Work 2/b.md"]), ("Work", "Work 2/b.md"))


class ReadingTest(SourcesTest):
    def test_several_folders_are_tracked_side_by_side(self) -> None:
        other = self.root / "Other"
        write_note(other, "calls.txt", "- [ ] Call the bank\n- [ ] Second", NOW)
        app = self.app()
        first = app.save_source(notes(self.desktop))
        app.save_source(notes(other))

        app.track()
        self.assertEqual(self.open_titles(app), ["Call the bank", "Call the bank", "Second"])

        write_note(self.desktop, "calls.txt", "- [x] Call the bank")
        app.track()

        done = app.items([ItemStatus.DONE])
        self.assertEqual([item.evidence_refs for item in done], [(f"{first.tag}:calls.txt",)])
        self.assertEqual(self.open_titles(app), ["Call the bank", "Second"])

    def test_two_project_folders_do_not_close_each_others_items(self) -> None:
        app = self.app()
        for name in ("one", "two"):
            folder = self.root / name
            write_note(folder, "decisions/0001-a.md", "---\nid: 0001\nstatus: active\n---\n")
            write_note(folder, "followups.md", f"- [ ] Follow {name}\n")
            app.save_source(SourceEntry(SourceKind.CONTEXT, "", folder))

        app.track()
        again = app.track()

        self.assertEqual(
            self.open_titles(app),
            ["Follow one", "Follow two", "Karar index'i yok", "Karar index'i yok"],
        )
        self.assertEqual(again.counts.closed, 0)

    def test_file_names_with_a_hash_keep_their_task_open(self) -> None:
        write_note(self.desktop, "C# notes.txt", "- [ ] Read the C# guide", NOW)
        app = self.app()
        app.save_source(notes(self.desktop))

        app.track()
        app.track()

        self.assertIn("Read the C# guide", self.open_titles(app))

    def test_a_switched_off_source_is_not_read_and_keeps_its_items(self) -> None:
        app = self.app()
        entry = app.save_source(notes(self.desktop))
        app.track()
        app.set_source_enabled(entry, False)
        write_note(self.desktop, "calls.txt", "- [ ] Something else")

        report = app.track()

        self.assertEqual(report.scanned, [])
        self.assertEqual(self.open_titles(app), ["Call the bank"])

    def test_a_removed_folder_added_again_continues_its_items(self) -> None:
        app = self.app()
        entry = app.save_source(notes(self.desktop))
        app.track()
        app.remove_source(entry)
        self.assertEqual(self.open_titles(app), ["Call the bank"])

        app.save_source(notes(self.desktop))
        app.track()

        self.assertEqual(self.open_titles(app), ["Call the bank"])

    def test_a_missing_folder_is_reported_and_closes_nothing(self) -> None:
        app = self.app()
        app.save_source(notes(self.desktop))
        app.track()
        self.desktop.rename(self.root / "moved")

        report = app.track()

        self.assertEqual(report.missing, ["Desktop notes"])
        self.assertEqual(self.open_titles(app), ["Call the bank"])

    def test_first_reading_goes_back_as_far_as_chosen(self) -> None:
        write_note(self.desktop, "old.txt", "- [ ] Old task", NOW - timedelta(days=900))
        for days, titles in ((1, ["Call the bank"]), (0, ["Call the bank", "Old task"])):
            with self.subTest(days=days):
                app = self.app(settings(self.root / str(days)))
                app.save_source(notes(self.desktop, first_run_days=days))
                app.track()
                self.assertEqual(self.open_titles(app), titles)

    def test_agent_reads_every_enabled_folder_and_masks_its_secrets(self) -> None:
        write_note(self.desktop, "plan.txt", "Bakup denenmedi. Parola: Uydurma-123", NOW)
        closed = self.root / "Closed"
        write_note(closed, "private.txt", "closed off", NOW)
        llm = ScriptedLLM([call("list_evidence", source="obsidian"), reply("ok")])
        app = self.app(llm=llm)
        entry = app.save_source(notes(self.desktop))
        app.set_source_enabled(app.save_source(notes(closed)), False)

        app.run_agent("loose_ends")

        sent = str(llm.requests)
        self.assertIn(f"{entry.tag}:plan.txt", sent)
        self.assertNotIn("Uydurma-123", sent)
        self.assertNotIn("closed off", sent)

    def test_repositories_with_the_same_name_are_told_apart(self) -> None:
        app = self.app()
        for root in ("a", "b"):
            make_repo(self.root / root / "api")
            app.save_source(SourceEntry(SourceKind.GIT, "", self.root / root))
        make_repo(self.root / "single")
        app.save_source(SourceEntry(SourceKind.GIT, "", self.root / "single"))

        names = {status.name for status in app.repo_report().statuses}

        self.assertEqual(
            names, {str(self.root / "a" / "api"), str(self.root / "b" / "api"), "single"}
        )


class DecodeTest(unittest.TestCase):
    TEXT = "Şifre değişti, ığüöçİ\n"

    def test_turkish_letters_survive_every_common_encoding(self) -> None:
        for encoding in ("utf-8", "utf-8-sig", "utf-16", "cp1254"):
            with self.subTest(encoding=encoding):
                windows_file = self.TEXT.replace("\n", "\r\n").encode(encoding)
                self.assertEqual(decode(windows_file), self.TEXT)

    def test_one_damaged_byte_does_not_change_the_other_letters(self) -> None:
        self.assertEqual(decode("çığ ".encode() + b"\xff"), "çığ \ufffd")


if __name__ == "__main__":
    unittest.main()
