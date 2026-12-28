from __future__ import annotations

import sqlite3
import tempfile
import threading
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import patch

from nudge.core.trace import EventKind, TraceEvent
from nudge.domain import ItemKind, ItemStatus
from nudge.storage import Store
from nudge.storage.store import _MIGRATIONS


class StoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(tempfile.mkdtemp()) / "data" / "nudge.sqlite3"
        self.store = Store(self.path)

    def tearDown(self) -> None:
        self.store.close()

    def test_schema_is_migrated_once(self) -> None:
        self.store.close()
        self.store = Store(self.path)

        self.assertEqual(self.store.schema_version, 7)

    def test_cursor_round_trip(self) -> None:
        moment = datetime(2026, 12, 10, 8, 30, tzinfo=UTC)

        self.assertIsNone(self.store.get_cursor("x"))
        self.store.set_cursor("x", moment)
        self.store.set_cursor("x", moment.replace(hour=9))

        self.assertEqual(self.store.get_cursor("x"), moment.replace(hour=9))

    def test_items_are_added_updated_and_filtered(self) -> None:
        item = self.store.add_item(ItemKind.TASK, "Commit the fix", "Because.", ["r1", "r1", "r2"])
        self.assertEqual(item.evidence_refs, ("r1", "r2"))

        updated = self.store.update_item(
            item.id, add_evidence=["r2", "r3"], status=ItemStatus.LIKELY_DONE, resolution="pushed"
        )

        self.assertEqual(updated.evidence_refs, ("r1", "r2", "r3"))
        self.assertEqual(updated.status, ItemStatus.LIKELY_DONE)
        self.assertEqual(updated.title, "Commit the fix")
        self.assertEqual(self.store.items([ItemStatus.OPEN]), [])
        self.assertEqual([i.id for i in self.store.items([ItemStatus.LIKELY_DONE])], [item.id])

    def test_tracked_items_are_found_by_key_and_literal_prefix(self) -> None:
        plain = self.store.add_item(ItemKind.TASK, "agent", "d", ["r"])
        under = self.store.add_item(ItemKind.TASK, "a", "d", ["r"], key="obsidian-task:a_b.md#x")
        self.store.add_item(ItemKind.TASK, "b", "d", ["r"], key="obsidian-task:axb.md#x")

        self.assertFalse(plain.tracked)
        self.assertEqual(self.store.item_by_key("obsidian-task:a_b.md#x"), under)
        self.assertIsNone(self.store.item_by_key(""))
        self.assertEqual(
            [i.title for i in self.store.items_with_key_prefix("obsidian-task:a_b.md#")], ["a"]
        )
        self.assertEqual(len(self.store.items_with_key_prefix("obsidian-task:")), 2)

    def test_a_key_is_used_by_one_item_only(self) -> None:
        self.store.add_item(ItemKind.TASK, "a", "d", ["r"], key="k")

        with self.assertRaises(sqlite3.IntegrityError):
            self.store.add_item(ItemKind.TASK, "b", "d", ["r"], key="k")

    def test_a_database_of_the_first_schema_keeps_its_items(self) -> None:
        path = self.path.with_name("old.sqlite3")
        old = sqlite3.connect(path)
        old.executescript(_MIGRATIONS[0])
        old.execute(
            "INSERT INTO items VALUES ('i1', 'task', 't', 'd', 'open', '[]', "
            "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00', '')"
        )
        old.execute("PRAGMA user_version = 1")
        old.commit()
        old.close()

        with Store(path) as store:
            [item] = store.items()

        self.assertEqual((item.id, item.key, item.tracked), ("i1", "", False))

    def test_a_failed_migration_leaves_nothing_behind(self) -> None:
        path = self.path.with_name("half.sqlite3")
        broken = (_MIGRATIONS[0], f"{_MIGRATIONS[1]}; CREATE nonsense")
        with (
            patch("nudge.storage.store._MIGRATIONS", broken),
            self.assertRaises(sqlite3.OperationalError),
        ):
            Store(path)

        with Store(path) as store:
            self.assertEqual(store.schema_version, len(_MIGRATIONS))

    def test_two_programs_can_open_an_old_database_at_once(self) -> None:
        path = self.path.with_name("shared.sqlite3")
        start = threading.Barrier(4)
        errors: list[Exception] = []

        def open_store() -> None:
            start.wait()
            try:
                Store(path).close()
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=open_store) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(errors, [])

    def test_a_change_meant_for_another_status_is_not_made(self) -> None:
        item = self.store.add_item(ItemKind.TASK, "t", "d", ["r"])
        self.store.update_item(item.id, status=ItemStatus.DONE)

        kept = self.store.update_item(
            item.id, status=ItemStatus.LIKELY_DONE, expected=ItemStatus.OPEN
        )

        self.assertEqual(kept.status, ItemStatus.DONE)

    def test_a_snoozed_item_returns_on_its_day_and_not_before(self) -> None:
        item = self.store.add_item(ItemKind.TASK, "t", "d", ["r"])
        day = date(2026, 12, 30)
        self.store.update_item(item.id, status=ItemStatus.SNOOZED, snoozed_until=day)

        self.assertEqual(self.store.wake_items(date(2026, 12, 29)), 0)
        self.assertEqual([i.snoozed_until for i in self.store.items([ItemStatus.SNOOZED])], [day])

        self.assertEqual(self.store.wake_items(day), 1)
        [returned] = self.store.items([ItemStatus.OPEN])
        self.assertIsNone(returned.snoozed_until)

    def test_a_missed_day_still_brings_the_item_back(self) -> None:
        item = self.store.add_item(ItemKind.TASK, "t", "d", ["r"])
        self.store.update_item(item.id, status=ItemStatus.SNOOZED, snoozed_until=date(2026, 12, 30))

        self.assertEqual(self.store.wake_items(date(2027, 1, 4)), 1)

    def test_an_item_snoozed_without_a_day_stays_snoozed(self) -> None:
        item = self.store.add_item(ItemKind.TASK, "t", "d", ["r"])
        self.store.update_item(item.id, status=ItemStatus.SNOOZED)

        self.assertEqual(self.store.wake_items(date(2030, 1, 1)), 0)

    def test_the_day_survives_an_edit_and_goes_with_the_status(self) -> None:
        item = self.store.add_item(ItemKind.TASK, "t", "d", ["r"])
        day = date(2026, 12, 30)
        self.store.update_item(item.id, status=ItemStatus.SNOOZED, snoozed_until=day)

        self.assertEqual(self.store.update_item(item.id, title="x").snoozed_until, day)
        done = self.store.update_item(item.id, status=ItemStatus.DONE)
        self.assertIsNone(done.snoozed_until)

    def test_updating_a_missing_item_fails(self) -> None:
        with self.assertRaises(KeyError):
            self.store.update_item("missing", title="x")

    def test_runs_keep_their_trace(self) -> None:
        run_id = self.store.start_run("loose_ends", "model-x")
        self.store.append_event(run_id, TraceEvent(EventKind.RUN_STARTED, 0, {"task": "t"}))
        self.store.append_event(run_id, TraceEvent(EventKind.TOOL_CALL, 1, {"tool": "list_items"}))
        self.store.finish_run(
            run_id,
            stop_reason="completed",
            steps=1,
            input_tokens=5,
            output_tokens=2,
            final_text="ok",
        )

        run = self.store.runs()[0]
        events = self.store.events(run_id)

        self.assertEqual((run.stop_reason, run.steps, run.final_text), ("completed", 1, "ok"))
        self.assertIsNotNone(run.finished_at)
        self.assertEqual([e.kind for e in events], [EventKind.RUN_STARTED, EventKind.TOOL_CALL])
        self.assertEqual(events[1].data, {"tool": "list_items"})


if __name__ == "__main__":
    unittest.main()
