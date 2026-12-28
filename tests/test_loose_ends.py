"""End-to-end runs of the loose-ends agent with a scripted model."""

from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from nudge.agents.evidence import EvidenceIndex
from nudge.agents.loose_ends import AGENT_NAME, collect_evidence, run_loose_ends
from nudge.agents.loose_ends.runner import NOTHING_NEW, load_prompt
from nudge.agents.loose_ends.tools import PAGE_CHARS, LooseEndsTools
from nudge.app import local_today
from nudge.core.llm import LLMResponse, ToolCall
from nudge.core.llm.scripted import ScriptedLLM, call, reply
from nudge.core.loop import StopReason
from nudge.core.tools import Effect, ToolError, ToolRegistry
from nudge.core.trace import EventKind
from nudge.domain import Evidence, ItemKind, ItemStatus, SourceKind
from nudge.storage import Store
from tests.support import make_repo, settings, write_note

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
NOTE_REF = "obsidian:Daily/2026-12-10.md"
WORK_REF = "context:work/active/tiles.md"


class LooseEndsTest(unittest.TestCase):
    def setUp(self) -> None:
        root = Path(tempfile.mkdtemp())
        vault = root / "vault"
        self.context = root / "context"
        write_note(
            vault, "Daily/2026-12-10.md", "- [ ] Commit the logback fix", NOW - timedelta(hours=2)
        )
        write_note(vault, "Daily/2026-12-07.md", "- [ ] Three days old", NOW - timedelta(days=3))
        write_note(vault, "Daily/2026-11-01.md", "- [ ] Too old", NOW - timedelta(days=40))
        write_note(
            self.context,
            "work/active/tiles.md",
            "gis-api has a broken test; not fixed here.",
            NOW - timedelta(days=30),
        )
        repo_root = root / "repos"
        make_repo(repo_root / "service")
        self.settings = settings(
            root,
            vault=vault,
            git_roots=(repo_root,),
            project_context=self.context,
        )
        self.store = Store(self.settings.database_path)

    def tearDown(self) -> None:
        self.store.close()

    def test_first_run_reads_the_last_day_by_default(self) -> None:
        collection = collect_evidence(self.settings, self.store, NOW)

        self.assertIn(NOTE_REF, collection.index)
        self.assertNotIn("obsidian:Daily/2026-12-07.md", collection.index)

    def test_first_run_reads_the_whole_project_context(self) -> None:
        collection = collect_evidence(self.settings, self.store, NOW)

        self.assertIn(WORK_REF, collection.index)
        self.assertIsNone(collection.since[SourceKind.CONTEXT])

    def test_only_notes_and_project_documents_are_read(self) -> None:
        collection = collect_evidence(self.settings, self.store, NOW)

        self.assertEqual(set(collection.since), {SourceKind.OBSIDIAN, SourceKind.CONTEXT})

    def test_no_model_call_when_no_document_changed(self) -> None:
        run_loose_ends(self.settings, self.store, ScriptedLLM([reply("ok")]), now=NOW)
        idle = ScriptedLLM([])

        result = run_loose_ends(self.settings, self.store, idle, now=NOW + timedelta(hours=1))

        self.assertEqual(idle.requests, [])
        self.assertEqual((result.completed, result.usage.total_tokens), (True, 0))
        self.assertEqual(self.store.runs()[0].final_text, NOTHING_NEW)

    def test_first_run_lookback_is_configurable(self) -> None:
        week = replace(self.settings, first_run_days=7)

        collection = collect_evidence(week, self.store, NOW)

        self.assertIn("obsidian:Daily/2026-12-07.md", collection.index)
        self.assertNotIn("obsidian:Daily/2026-11-01.md", collection.index)

    def test_agent_records_items_from_evidence_collected_in_the_run(self) -> None:
        llm = ScriptedLLM(
            [
                call("list_items"),
                call("list_evidence", source="obsidian"),
                call("read_evidence", ref=NOTE_REF),
                call("search_commits", repo="service", text="logback"),
                call(
                    "record_item",
                    kind="task",
                    title="Logback düzeltmesini commit'le",
                    detail="Notta açık görev olarak duruyor.",
                    evidence_refs=[NOTE_REF],
                ),
                call(
                    "record_item",
                    kind="repo_fix",
                    title="gis-api kırık testini düzelt",
                    detail="İş dosyasında bildirildi, düzeltilmedi.",
                    evidence_refs=[WORK_REF],
                ),
                reply("2 iş eklendi."),
            ]
        )

        result = run_loose_ends(self.settings, self.store, llm, now=NOW)

        self.assertEqual(result.stop_reason, StopReason.COMPLETED)
        items = self.store.items([ItemStatus.OPEN])
        self.assertEqual(
            {(item.kind, item.evidence_refs) for item in items},
            {(ItemKind.TASK, (NOTE_REF,)), (ItemKind.REPO_FIX, (WORK_REF,))},
        )
        run = self.store.runs()[0]
        self.assertEqual(
            (run.agent, run.stop_reason, run.final_text), (AGENT_NAME, "completed", "2 iş eklendi.")
        )
        tool_calls = [
            e.data["tool"] for e in self.store.events(run.id) if e.kind is EventKind.TOOL_CALL
        ]
        self.assertEqual(tool_calls[:3], ["list_items", "list_evidence", "read_evidence"])

    def test_a_document_named_without_its_source_is_found(self) -> None:
        bare = NOTE_REF.partition(":")[2]
        llm = ScriptedLLM(
            [
                call("read_evidence", ref=bare),
                call(
                    "record_item",
                    kind="task",
                    title="t",
                    detail="d",
                    evidence_refs=[bare.removesuffix(".md")],
                ),
                reply("ok"),
            ]
        )

        run_loose_ends(self.settings, self.store, llm, now=NOW)

        errors = [
            e.data["content"]
            for e in self.store.events(self.store.runs()[0].id)
            if e.kind is EventKind.TOOL_RESULT and e.data["is_error"]
        ]
        self.assertEqual(errors, [])
        # The item keeps the full ref, so its source can still be opened.
        self.assertEqual(self.store.items()[0].evidence_refs, (NOTE_REF,))

    def test_a_name_that_fits_two_documents_is_not_guessed(self) -> None:
        index = EvidenceIndex(
            Evidence(SourceKind.OBSIDIAN, ref, "t", "x", NOW)
            for ref in ("obsidian:a.md", "obsidian@4:a.md", "obsidian:sub/b.md", "obsidian@4:c.txt")
        )
        tools = LooseEndsTools(index, self.store, None)

        self.assertIn("ref: obsidian@4:c.txt", tools.read_evidence("obsidian:c.txt", 0))
        with self.assertRaisesRegex(ToolError, "Unknown ref"):
            tools.read_evidence("context:c.txt", 0)

        with self.assertRaisesRegex(ToolError, "obsidian:a.md, obsidian@4:a.md"):
            tools.read_evidence("a.md", 0)
        with self.assertRaisesRegex(ToolError, "obsidian:a.md, obsidian@4:a.md"):
            tools.record_item("task", "t", "d", ["a.md"], "")
        with self.assertRaisesRegex(ToolError, "Unknown ref"):
            tools.read_evidence("b.md", 0)
        self.assertEqual(self.store.items(), [])

    def test_task_message_counts_automatic_items(self) -> None:
        self.store.add_item(ItemKind.TASK, "t", "d", [NOTE_REF], key="obsidian-task:n.md#t")
        self.store.add_item(ItemKind.TASK, "agent", "d", [NOTE_REF])
        llm = ScriptedLLM([reply("ok")])

        run_loose_ends(self.settings, self.store, llm, now=NOW)

        _, messages, _ = llm.requests[0]
        self.assertIn(
            "Tracked open items: 2, of which 1 are kept automatically", messages[0].content
        )

    def test_nothing_outside_the_configured_scope_reaches_the_model(self) -> None:
        assert self.settings.obsidian is not None
        narrow = replace(
            self.settings,
            obsidian=replace(self.settings.obsidian, include_folders=("Projects/Portal",)),
            git=replace(self.settings.git, agent_search=False),
            project_context=None,
        )
        write_note(narrow.obsidian.vault, "Projects/Portal/a.md", "allowed", NOW)  # type: ignore[union-attr]
        write_note(narrow.obsidian.vault, "Projects/pass.md", "closed off", NOW)  # type: ignore[union-attr]
        self.store.add_item(ItemKind.TASK, "Old daily task", "d", [NOTE_REF], key="obsidian-task:x")
        self.store.add_item(ItemKind.TASK, "Old work item", "d", [WORK_REF])
        self.store.add_item(ItemKind.TASK, "Portal task", "d", ["obsidian:Projects/Portal/a.md"])
        llm = ScriptedLLM(
            [
                call("list_items", status="all"),
                call("list_evidence", source="obsidian"),
                call("list_evidence", source="context"),
                call("read_evidence", ref="obsidian:Projects/pass.md"),
                reply("ok"),
            ]
        )

        run_loose_ends(narrow, self.store, llm, now=NOW + timedelta(minutes=1))

        _, messages, tools = llm.requests[-1]
        sent = "\n".join(message.content for message in messages)
        self.assertIn("Portal task", sent)
        self.assertIn("allowed", sent)
        self.assertIn("Tracked open items: 1,", sent)
        for closed in ("Old daily task", "Old work item", "closed off", "logback", "broken test"):
            self.assertNotIn(closed, sent)
        self.assertNotIn("search_commits", sent)
        self.assertNotIn("search_commits", [spec.name for spec in tools])

    def test_task_message_gives_counts_not_content(self) -> None:
        llm = ScriptedLLM([reply("nothing to do")])

        run_loose_ends(self.settings, self.store, llm, now=NOW)

        system, messages, tools = llm.requests[0]
        self.assertEqual(system, load_prompt())
        self.assertIn("obsidian: 1 documents", messages[0].content)
        self.assertNotIn("Commit the logback fix", messages[0].content)
        self.assertIn("record_item", [spec.name for spec in tools])
        self.assertIn("search_commits can look in: service", messages[0].content)

    def test_an_item_without_collected_evidence_is_refused(self) -> None:
        llm = ScriptedLLM(
            [
                call(
                    "record_item",
                    kind="task",
                    title="Invented",
                    detail="x",
                    evidence_refs=["obsidian:nope.md"],
                ),
                reply("done"),
            ]
        )

        run_loose_ends(self.settings, self.store, llm, now=NOW)

        self.assertEqual(self.store.items(), [])
        results = [
            e for e in self.store.events(self.store.runs()[0].id) if e.kind is EventKind.TOOL_RESULT
        ]
        self.assertTrue(results[0].data["is_error"])

    def test_existing_item_is_updated_and_can_be_marked_likely_done(self) -> None:
        item = self.store.add_item(ItemKind.TASK, "Commit", "old", ["obsidian:old.md"])
        llm = ScriptedLLM(
            [
                call(
                    "record_item",
                    kind="task",
                    title="Commit",
                    detail="new",
                    evidence_refs=[NOTE_REF],
                    item_id=item.id,
                ),
                call("resolve_item", item_id=item.id, status="likely_done", reason="commit found"),
                reply("done"),
            ]
        )

        run_loose_ends(self.settings, self.store, llm, now=NOW)

        stored = self.store.item(item.id)
        assert stored is not None
        self.assertEqual(stored.evidence_refs, ("obsidian:old.md", NOTE_REF))
        self.assertEqual(
            (stored.status, stored.resolution), (ItemStatus.LIKELY_DONE, "commit found")
        )

    def test_new_evidence_does_not_bring_a_snoozed_item_back_early(self) -> None:
        item = self.store.add_item(ItemKind.TASK, "Commit", "old", ["obsidian:old.md"])
        day = local_today() + timedelta(days=30)
        self.store.update_item(item.id, status=ItemStatus.SNOOZED, snoozed_until=day)
        update = call(
            "record_item",
            kind="task",
            title="Commit",
            detail="new",
            evidence_refs=[NOTE_REF],
            item_id=item.id,
        )

        run_loose_ends(self.settings, self.store, ScriptedLLM([update, reply("ok")]), now=NOW)

        stored = self.store.item(item.id)
        assert stored is not None
        self.assertEqual(
            (stored.detail, stored.status, stored.snoozed_until), ("new", ItemStatus.SNOOZED, day)
        )

    def test_the_agent_cannot_take_back_a_decision_of_the_user(self) -> None:
        day = local_today() + timedelta(days=30)
        for status in (ItemStatus.DONE, ItemStatus.DISMISSED, ItemStatus.SNOOZED):
            with self.subTest(status):
                item = self.store.add_item(ItemKind.TASK, "Commit", "old", ["obsidian:old.md"])
                until = day if status is ItemStatus.SNOOZED else None
                before = self.store.update_item(item.id, status=status, snoozed_until=until)
                steps = [call("resolve_item", item_id=item.id, status="likely_done", reason="r")]
                if status is not ItemStatus.SNOOZED:
                    steps.append(
                        call(
                            "record_item",
                            kind="task",
                            title="x",
                            detail="y",
                            evidence_refs=[NOTE_REF],
                            item_id=item.id,
                        )
                    )

                run_loose_ends(
                    self.settings, self.store, ScriptedLLM([*steps, reply("ok")]), now=NOW
                )

                self.assertEqual(self.store.item(item.id), before)

    def test_an_item_is_not_closed_without_a_reason(self) -> None:
        item = self.store.add_item(ItemKind.TASK, "Commit", "old", ["obsidian:old.md"])
        steps = [call("resolve_item", item_id=item.id, status="likely_done", reason=" ")]

        run_loose_ends(self.settings, self.store, ScriptedLLM([*steps, reply("ok")]), now=NOW)

        self.assertEqual(self.store.item(item.id), item)

    def test_an_updated_title_is_trimmed_like_a_new_one(self) -> None:
        item = self.store.add_item(ItemKind.TASK, "Commit", "old", ["obsidian:old.md"])
        update = call(
            "record_item",
            kind="task",
            title=f" {'x' * 200}",
            detail="d",
            evidence_refs=[NOTE_REF],
            item_id=item.id,
        )

        run_loose_ends(self.settings, self.store, ScriptedLLM([update, reply("ok")]), now=NOW)

        stored = self.store.item(item.id)
        assert stored is not None
        self.assertEqual(stored.title, "x" * 120)

    def test_a_run_that_is_stopped_from_outside_does_not_stay_open(self) -> None:
        def stop(_: object) -> LLMResponse:
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            run_loose_ends(self.settings, self.store, ScriptedLLM([stop]), now=NOW)

        run = self.store.runs()[0]
        self.assertEqual(run.stop_reason, StopReason.INTERRUPTED)
        self.assertIsNone(self.store.get_cursor(f"{AGENT_NAME}:obsidian"))

    def test_completed_run_moves_cursors_and_failed_run_does_not(self) -> None:
        run_loose_ends(self.settings, self.store, ScriptedLLM([]), now=NOW)
        self.assertIsNone(self.store.get_cursor(f"{AGENT_NAME}:obsidian"))

        run_loose_ends(self.settings, self.store, ScriptedLLM([reply("ok")]), now=NOW)
        self.assertEqual(self.store.get_cursor(f"{AGENT_NAME}:obsidian"), NOW)

        next_run = collect_evidence(self.settings, self.store, NOW + timedelta(hours=1))
        self.assertEqual(len(next_run.index), 0)


class ListEvidencePagingTest(unittest.TestCase):
    def setUp(self) -> None:
        start = datetime(2026, 12, 1, tzinfo=UTC)
        self.evidence = [
            Evidence(
                source=SourceKind.OBSIDIAN,
                ref=f"obsidian:{'s' * 36}/{n:036d}.md",
                title="A long session title " * 3,
                text="word " * 200,
                timestamp=start + timedelta(minutes=n),
            )
            for n in range(237)
        ]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = Store(Path(tmp.name) / "nudge.sqlite3")
        self.tools = LooseEndsTools(EvidenceIndex(self.evidence), store, None)
        self.registry = ToolRegistry(
            self.tools.all(), allowed_effects=frozenset({Effect.READ, Effect.WRITE_STATE})
        )

    def test_a_full_page_fits_the_tool_output_limit(self) -> None:
        outcome = self.registry.execute(
            ToolCall("c", "list_evidence", {"source": "obsidian", "limit": 50})
        )

        self.assertFalse(outcome.is_error)
        self.assertNotIn("characters omitted", outcome.content)
        self.assertLessEqual(len(outcome.content), PAGE_CHARS + 200)

    def test_following_next_offset_lists_every_entry_once(self) -> None:
        seen: list[str] = []
        offset = 0
        while True:
            page = self.tools.list_evidence("obsidian", offset, 50)
            header, *rows = page.splitlines()
            seen += [row.split(" | ", 1)[0] for row in rows]
            if header.endswith("last page"):
                break
            offset = int(header.rsplit("next offset ", 1)[1])

        self.assertEqual(seen, [item.ref for item in self.evidence])

    def test_a_long_document_is_read_in_pages_without_loss(self) -> None:
        text = "".join(f"{n:05d}\n" for n in range(4_000))
        document = Evidence(SourceKind.CONTEXT, "context:work/long.md", "long", text, NOW)
        tools = LooseEndsTools(EvidenceIndex([document]), self.tools._store, None)
        registry = ToolRegistry(
            tools.all(), allowed_effects=frozenset({Effect.READ, Effect.WRITE_STATE})
        )
        seen, offset = "", 0
        while True:
            outcome = registry.execute(
                ToolCall("c", "read_evidence", {"ref": document.ref, "offset": offset})
            )
            self.assertNotIn("characters omitted", outcome.content)
            body = outcome.content.split("\n\n", 1)[1]
            page, marker, rest = body.partition("\n…[")
            seen += page
            if not marker:
                break
            offset = int(rest.rsplit("next offset ", 1)[1].rstrip("]"))

        self.assertEqual(seen, text)


class RecordItemCallTest(unittest.TestCase):
    """A model wrote ``evidence_refs`` as markup at the end of ``detail`` and repeated the call
    until the token budget was gone."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "nudge.sqlite3")
        self.addCleanup(self.store.close)
        note = Evidence(SourceKind.OBSIDIAN, NOTE_REF, "n", "Commit", NOW)
        self.registry = ToolRegistry(
            LooseEndsTools(EvidenceIndex([note]), self.store, None).all(),
            allowed_effects=frozenset({Effect.READ, Effect.WRITE_STATE}),
        )

    def test_no_argument_follows_the_long_text(self) -> None:
        spec = next(spec for spec in self.registry.specs() if spec.name == "record_item")

        self.assertEqual(list(spec.parameters["properties"])[-1], "detail")

    def test_a_leaked_argument_is_named_in_the_error(self) -> None:
        detail = f'Notta duruyor.</detail>\n<parameter name="evidence_refs">["{NOTE_REF}"]'

        outcome = self.registry.execute(
            ToolCall("c", "record_item", {"kind": "task", "title": "t", "detail": detail})
        )

        self.assertTrue(outcome.is_error)
        self.assertIn("'evidence_refs' was written inside the text of 'detail'", outcome.content)
        self.assertEqual(self.store.items(), [])


class TrackedItemsTest(unittest.TestCase):
    """Items a tracker owns close when their source line does; the agent may not change them."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "nudge.sqlite3")
        self.addCleanup(self.store.close)
        note = Evidence(SourceKind.OBSIDIAN, NOTE_REF, "n", "- [ ] Commit", NOW)
        self.tracked = self.store.add_item(
            ItemKind.TASK, "Commit", "d", [NOTE_REF], key="obsidian-task:n.md#Commit"
        )
        self.registry = ToolRegistry(
            LooseEndsTools(EvidenceIndex([note]), self.store, None).all(),
            allowed_effects=frozenset({Effect.READ, Effect.WRITE_STATE}),
        )

    def execute(self, name: str, **arguments: object) -> tuple[bool, str]:
        outcome = self.registry.execute(ToolCall("c", name, dict(arguments)))
        return outcome.is_error, outcome.content

    def test_list_items_gives_only_the_title_of_tracked_items(self) -> None:
        _, listing = self.execute("list_items", status="open")

        self.assertEqual(listing, "auto | Commit")

    def test_tracked_item_cannot_be_resolved_or_updated(self) -> None:
        resolved = self.execute(
            "resolve_item", item_id=self.tracked.id, status="likely_done", reason="x"
        )
        updated = self.execute(
            "record_item",
            kind="task",
            title="t",
            detail="d",
            evidence_refs=[NOTE_REF],
            item_id=self.tracked.id,
        )

        self.assertTrue(resolved[0])
        self.assertIn("closes on its own", resolved[1])
        self.assertTrue(updated[0])
        self.assertEqual(self.store.item(self.tracked.id), self.tracked)


if __name__ == "__main__":
    unittest.main()
