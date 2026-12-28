"""Deterministic trackers: checkboxes and project-context checks become items without a model."""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from nudge.domain import Item, ItemKind, ItemStatus
from nudge.storage import Store
from nudge.tracking import track
from nudge.tracking.reconcile import TITLE_LIMIT, Finding, reconcile
from tests.support import settings, write_note

NOW = datetime(2026, 12, 27, 9, 0, tzinfo=UTC)
NOTE = "Daily/2026-12-27.md"


def finding(key: str, title: str = "t") -> Finding:
    return Finding(key, ItemKind.TASK, title, "d", ("obsidian:n.md",))


class ReconcileTest(unittest.TestCase):
    def setUp(self) -> None:
        self.store = Store(Path(tempfile.mkdtemp()) / "nudge.sqlite3")

    def tearDown(self) -> None:
        self.store.close()

    def item(self, key: str) -> Item:
        item = self.store.item_by_key(key)
        assert item is not None
        return item

    def test_new_finding_is_added_once(self) -> None:
        first = reconcile(self.store, "s:", [finding("s:a"), finding("s:a")], absent_reason="-")
        second = reconcile(self.store, "s:", [finding("s:a")], absent_reason="-")

        self.assertEqual((first.added, second.added), (1, 0))
        self.assertEqual(len(self.store.items()), 1)

    def test_absent_finding_closes_as_likely_done_and_reopens_when_back(self) -> None:
        reconcile(self.store, "s:", [finding("s:a")], absent_reason="-")

        closed = reconcile(self.store, "s:", [], absent_reason="gone")
        self.assertEqual(closed.closed, 1)
        self.assertEqual(
            (self.item("s:a").status, self.item("s:a").resolution),
            (ItemStatus.LIKELY_DONE, "gone"),
        )

        reopened = reconcile(self.store, "s:", [finding("s:a")], absent_reason="-")
        self.assertEqual(reopened.reopened, 1)
        self.assertEqual((self.item("s:a").status, self.item("s:a").resolution), ("open", ""))

    def test_closed_in_the_source_means_done(self) -> None:
        reconcile(self.store, "s:", [finding("s:a")], absent_reason="-")

        reconcile(self.store, "s:", [], absent_reason="-", closed_by_user={"s:a": "ticked"})

        self.assertEqual(self.item("s:a").status, ItemStatus.DONE)

    def test_user_decisions_are_never_overridden(self) -> None:
        for status in (ItemStatus.DONE, ItemStatus.SNOOZED, ItemStatus.DISMISSED):
            key = f"s:{status}"
            reconcile(self.store, "s:", [finding(key)], absent_reason="-")
            self.store.update_item(self.item(key).id, status=status)

            reconcile(self.store, "s:", [finding(key)], absent_reason="-")
            reconcile(self.store, "s:", [], absent_reason="-")

            self.assertEqual(self.item(key).status, status)

    def test_other_scopes_are_left_alone(self) -> None:
        reconcile(self.store, "a:", [finding("a:x")], absent_reason="-")
        agent_item = self.store.add_item(ItemKind.TASK, "agent", "d", ["r"])

        reconcile(self.store, "b:", [], absent_reason="-")

        self.assertEqual(self.item("a:x").status, ItemStatus.OPEN)
        self.assertEqual(self.store.item(agent_item.id).status, ItemStatus.OPEN)  # type: ignore[union-attr]

    def test_finding_outside_its_scope_is_a_bug(self) -> None:
        with self.assertRaises(ValueError):
            reconcile(self.store, "a:", [finding("b:x")], absent_reason="-")


class ObsidianTrackingTest(unittest.TestCase):
    def test_a_task_ticked_while_snoozed_closes_on_the_day_it_returns(self) -> None:
        write_note(self.vault, NOTE, "- [ ] one", NOW)
        track(self.settings, self.store, NOW)
        [item] = self.store.items()
        day = (NOW + timedelta(days=2)).astimezone().date()
        self.store.update_item(item.id, status=ItemStatus.SNOOZED, snoozed_until=day)
        write_note(self.vault, NOTE, "- [x] one", NOW + timedelta(hours=1))

        track(self.settings, self.store, NOW + timedelta(days=1))
        self.assertEqual([i.status for i in self.store.items()], [ItemStatus.SNOOZED])

        track(self.settings, self.store, NOW + timedelta(days=2))
        self.assertEqual([i.status for i in self.store.items()], [ItemStatus.DONE])

    def setUp(self) -> None:
        root = Path(tempfile.mkdtemp())
        self.vault = root / "vault"
        self.vault.mkdir()
        self.settings = settings(root, vault=self.vault)
        self.store = Store(self.settings.database_path)

    def tearDown(self) -> None:
        self.store.close()

    def note(self, text: str, at: datetime, path: str = NOTE) -> None:
        write_note(self.vault, path, text, at)

    def status(self, text: str, path: str = NOTE) -> ItemStatus:
        item = self.store.item_by_key(f"obsidian-task:{path}#{text}")
        assert item is not None
        return item.status

    def test_open_boxes_become_tasks_citing_their_note(self) -> None:
        self.note("- [ ] Emre'ye geotools'u söyle\n- [x] Zaten bitti", NOW - timedelta(hours=1))

        report = track(self.settings, self.store, NOW)

        [item] = self.store.items()
        self.assertEqual(report.counts.added, 1)
        self.assertEqual((item.kind, item.title), (ItemKind.TASK, "Emre'ye geotools'u söyle"))
        self.assertEqual(item.evidence_refs, (f"obsidian:{NOTE}",))
        self.assertEqual(item.detail, "")  # the ref already names the note
        self.assertTrue(item.tracked)

    def test_ticking_a_box_marks_done_and_removing_it_likely_done(self) -> None:
        self.note("- [ ] one\n- [ ] two", NOW - timedelta(hours=1))
        track(self.settings, self.store, NOW)

        self.note("- [x] one", NOW + timedelta(hours=1))
        track(self.settings, self.store, NOW + timedelta(hours=2))

        self.assertEqual(self.status("one"), ItemStatus.DONE)
        self.assertEqual(self.status("two"), ItemStatus.LIKELY_DONE)

    def test_only_notes_changed_since_the_last_track_are_read(self) -> None:
        self.note("- [ ] old", NOW - timedelta(days=5), "Daily/old.md")
        self.note("- [ ] new", NOW - timedelta(hours=1))
        track(self.settings, self.store, NOW)
        self.assertEqual([i.title for i in self.store.items()], ["new"])

        # Adding a box to an old note changes the note, so the next track sees it.
        self.note("- [ ] old\n- [ ] revived", NOW + timedelta(hours=1), "Daily/old.md")
        track(self.settings, self.store, NOW + timedelta(hours=2))

        self.assertEqual(sorted(i.title for i in self.store.items()), ["new", "old", "revived"])

    def test_unchanged_note_keeps_its_tasks_open(self) -> None:
        self.note("- [ ] one", NOW - timedelta(hours=1))
        track(self.settings, self.store, NOW)

        track(self.settings, self.store, NOW + timedelta(days=1))

        self.assertEqual(self.status("one"), ItemStatus.OPEN)

    def test_tasks_of_a_deleted_note_close_as_likely_done(self) -> None:
        self.note("- [ ] one", NOW - timedelta(hours=1))
        track(self.settings, self.store, NOW)

        (self.vault / NOTE).unlink()
        track(self.settings, self.store, NOW + timedelta(hours=1))

        self.assertEqual(self.status("one"), ItemStatus.LIKELY_DONE)

    @unittest.skipIf(os.geteuid() == 0, "root may read every file")
    def test_a_note_that_could_not_be_opened_is_read_by_a_later_scan(self) -> None:
        self.note("- [ ] locked", NOW - timedelta(hours=1))
        (self.vault / NOTE).chmod(0o000)
        track(self.settings, self.store, NOW)
        self.assertEqual(self.store.items(), [])

        (self.vault / NOTE).chmod(0o600)
        track(self.settings, self.store, NOW + timedelta(days=3))

        self.assertEqual(self.status("locked"), ItemStatus.OPEN)

    def test_title_is_plain_and_indented_lines_are_the_detail(self) -> None:
        self.note("- [ ] **portal-ui:**\n    - `aria-label` yok\n    - i18n eksik", NOW)

        track(self.settings, self.store, NOW + timedelta(hours=1))

        [item] = self.store.items()
        self.assertEqual(item.title, "portal-ui")
        self.assertEqual(item.detail, "- `aria-label` yok\n- i18n eksik")
        self.assertEqual(self.status("**portal-ui:**"), ItemStatus.OPEN)

    def test_long_line_is_kept_whole_in_the_detail(self) -> None:
        line = "uzun " * 40 + "son"
        self.note(f"- [ ] {line}\n    ek", NOW)

        track(self.settings, self.store, NOW + timedelta(hours=1))

        [item] = self.store.items()
        self.assertTrue(item.title.endswith("…"))
        self.assertLessEqual(len(item.title), TITLE_LIMIT)
        self.assertEqual(item.detail, f"{line}\n\nek")

    def test_open_item_of_an_unchanged_note_is_refreshed_in_place(self) -> None:
        self.note("- [ ] ##### one\n    ayrıntı", NOW - timedelta(hours=1))
        track(self.settings, self.store, NOW)
        [item] = self.store.items()
        self.store.update_item(item.id, title="##### one", detail="eski")

        report = track(self.settings, self.store, NOW + timedelta(days=1))

        [refreshed] = self.store.items()
        self.assertEqual(
            (refreshed.id, refreshed.title, refreshed.detail), (item.id, "one", "ayrıntı")
        )
        self.assertEqual((report.counts.added, report.counts.closed), (0, 0))

    def test_box_past_the_evidence_truncation_is_still_tracked(self) -> None:
        self.note("x" * 9000 + "\n- [ ] at the end", NOW - timedelta(hours=1))

        track(self.settings, self.store, NOW)

        self.assertEqual(self.status("at the end"), ItemStatus.OPEN)


class ProjectContextTrackingTest(unittest.TestCase):
    def setUp(self) -> None:
        root = Path(tempfile.mkdtemp())
        self.context = root / "project-context"
        write_note(self.context, "decisions/0001-a.md", "---\nid: 0001\nstatus: active\n---\n")
        write_note(self.context, "decisions/0002-b.md", "---\nid: 0002\nstatus: active\n---\n")
        self.index = "| No | Karar | Durum |\n|---|---|---|\n| [0001](0001-a.md) | A | active |\n"
        write_note(self.context, "decisions/README.md", self.index)
        self.settings = settings(root, project_context=self.context)
        self.store = Store(self.settings.database_path)

    def tearDown(self) -> None:
        self.store.close()

    def open_titles(self) -> list[str]:
        return sorted(item.title for item in self.store.items([ItemStatus.OPEN]))

    def test_problem_is_tracked_until_fixed(self) -> None:
        report = track(self.settings, self.store, NOW)
        self.assertEqual(self.open_titles(), ["Karar 0002 index'te yok"])
        self.assertIn("takip listesi yok", report.scanned[0])

        write_note(
            self.context,
            "decisions/README.md",
            self.index + "| [0002](0002-b.md) | B | active |\n",
        )
        track(self.settings, self.store, NOW + timedelta(hours=1))

        self.assertEqual(self.open_titles(), [])

    def test_followups_are_tracked_once_the_list_exists(self) -> None:
        track(self.settings, self.store, NOW)
        write_note(self.context, "followups.md", "- [ ] Rate limit testi\n- [ ] Sonar bulgusu\n")

        track(self.settings, self.store, NOW + timedelta(hours=1))
        self.assertIn("Rate limit testi", self.open_titles())

        write_note(self.context, "followups.md", "- [x] Rate limit testi\n")
        track(self.settings, self.store, NOW + timedelta(hours=2))

        statuses = {item.title: item.status for item in self.store.items()}
        self.assertEqual(statuses["Rate limit testi"], ItemStatus.DONE)
        self.assertEqual(statuses["Sonar bulgusu"], ItemStatus.LIKELY_DONE)

    def test_a_short_index_row_and_a_broken_link_do_not_stop_the_scan(self) -> None:
        write_note(self.context, "decisions/README.md", self.index + "| [0002](0002-b.md) | B |\n")
        (self.context / "decisions" / "0003-c.md").symlink_to(self.context / "absent.md")
        write_note(self.context, "work/active/a.md", "x")
        (self.context / "work" / "b.md").symlink_to(self.context / "absent.md")

        report = track(self.settings, self.store, NOW)

        self.assertEqual((len(report.scanned), report.missing), (1, []))

    @unittest.skipIf(os.geteuid() == 0, "root may read every file")
    def test_a_locked_document_leaves_the_items_of_its_folder_as_they_are(self) -> None:
        track(self.settings, self.store, NOW)
        before = self.open_titles()
        (self.context / "decisions" / "0002-b.md").chmod(0o000)

        report = track(self.settings, self.store, NOW + timedelta(hours=1))

        self.assertEqual((report.scanned, len(report.missing)), ([], 1))
        self.assertEqual(self.open_titles(), before)

    def test_unavailable_repository_closes_nothing(self) -> None:
        track(self.settings, self.store, NOW)
        self.context.rename(self.context.with_name("moved"))

        report = track(self.settings, self.store, NOW + timedelta(hours=1))

        self.assertEqual(report.scanned, [])
        self.assertEqual(self.open_titles(), ["Karar 0002 index'te yok"])


if __name__ == "__main__":
    unittest.main()
