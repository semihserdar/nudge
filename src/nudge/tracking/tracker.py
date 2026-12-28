"""Deterministic trackers: items that need no model to find (docs/decisions/0010).

* Checkboxes: every unchecked ``- [ ]`` line of a note changed since the last track is an open
  task; ticking it closes the task as done, removing it closes it as likely done.
* Project context: consistency checks of the decision record and the work files, and the open lines
  of the follow-up list. The repository is small, so it is checked in full every time.

Each source has a scope of its own, so one source never closes the items of another.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from nudge.catalog import active_sources, first_reading_start, tracking_cursor
from nudge.config import Settings
from nudge.domain import Item, ItemKind, ItemStatus, SourceEntry
from nudge.sources.obsidian import NoteTasks, ObsidianSource
from nudge.storage import Store
from nudge.tracking.context_checks import (
    CHECK_SCOPE,
    FOLLOWUP_SCOPE,
    check_decisions,
    check_work_files,
    followup_findings,
)
from nudge.tracking.reconcile import Finding, TrackCounts, checkbox_texts, reconcile

TASK_SCOPE = "obsidian-task:"


@dataclass(frozen=True)
class TrackReport:
    counts: TrackCounts
    scanned: list[str] = field(default_factory=list)
    """Which trackers ran, as short Turkish phrases for the interfaces."""
    missing: list[str] = field(default_factory=list)
    """Names of the sources that could not be read; their items stay as they were."""


def track(settings: Settings, store: Store, now: datetime | None = None) -> TrackReport:
    started = now or datetime.now(UTC)
    # First, so a returned item is compared with its source in this same scan.
    store.wake_items(started.astimezone().date())
    sources = active_sources(settings, store)
    counts = TrackCounts()
    scanned: list[str] = []
    missing: list[str] = []

    for entry, folder in sources.notes:
        if not folder.available():
            missing.append(entry.name)
            continue
        cursor = tracking_cursor(entry)
        since = store.get_cursor(cursor) or first_reading_start(entry, started)
        # Notes that hold open tasks are read even when unchanged, so an item always shows what
        # its note says under the current rules for titles and details.
        notes = folder.tasks(since, also=_notes_with_open_tasks(store, entry))
        counts += _track_notes(store, entry, notes)
        counts += _close_tasks_of_missing_notes(store, entry, folder)
        # The cursor takes the time the scan started, so a note saved during it is read again. It
        # stays where it was while a changed note cannot be opened, so that note is not passed over.
        unread = sum(not note.readable for note in notes)
        store.set_cursor(cursor, since if unread else started)
        scanned.append(f"{entry.name}: {len(notes) - unread} not okundu")

    for entry, context in sources.contexts:
        if not context.available():
            missing.append(entry.name)
            continue
        try:
            checks = [
                *check_decisions(context.decision_files(), context.decision_index()),
                *check_work_files(context.work_files()),
            ]
            boxes = context.followups()
        except OSError:
            # A half-read record would look like a list of problems, so none of it is used.
            missing.append(entry.name)
            continue
        counts += reconcile(
            store,
            _numbered(CHECK_SCOPE, entry),
            _of_source(checks, entry),
            absent_reason="Kontrol artık bu sorunu bulmuyor.",
        )
        open_followups, ticked = followup_findings(boxes or [], context.followups_ref)
        counts += reconcile(
            store,
            _numbered(FOLLOWUP_SCOPE, entry),
            _of_source(open_followups, entry),
            absent_reason="Takip listesinde artık yok.",
            closed_by_user={_numbered(key, entry): reason for key, reason in ticked.items()},
        )
        followups = "takip listesi yok" if boxes is None else "takip listesi okundu"
        scanned.append(f"{entry.name}: kararlar, iş dosyaları, {followups}")

    return TrackReport(counts, scanned, missing)


def _numbered(text: str, entry: SourceEntry) -> str:
    """``scope:rest`` as ``scope@3:rest``: a key or ref that belongs to this source alone."""
    scope, _, rest = text.partition(":")
    return f"{scope}{entry.suffix}:{rest}"


def _of_source(findings: Iterable[Finding], entry: SourceEntry) -> list[Finding]:
    return [
        replace(
            finding,
            key=_numbered(finding.key, entry),
            refs=tuple(_numbered(ref, entry) for ref in finding.refs),
        )
        for finding in findings
    ]


def _task_key(entry: SourceEntry, note_path: str, text: str) -> str:
    return f"{_numbered(TASK_SCOPE, entry)}{note_path}#{text}"


def _tasks(store: Store, entry: SourceEntry) -> list[tuple[Item, str]]:
    """Open tasks of a folder, each with the path of its note."""
    return [
        (item, item.evidence_refs[0].partition(":")[2])
        for item in store.items_with_key_prefix(_numbered(TASK_SCOPE, entry))
        if item.status is ItemStatus.OPEN
    ]


def _notes_with_open_tasks(store: Store, entry: SourceEntry) -> set[str]:
    return {path for _, path in _tasks(store, entry)}


def _track_notes(store: Store, entry: SourceEntry, notes: list[NoteTasks]) -> TrackCounts:
    counts = TrackCounts()
    for note in notes:
        if not note.readable:
            continue
        ref = f"{entry.tag}:{note.path}"
        findings = []
        for box in note.tasks:
            if box.checked:
                continue
            title, detail = checkbox_texts(box, "")
            key = _task_key(entry, note.path, box.text)
            findings.append(Finding(key, ItemKind.TASK, title, detail, (ref,)))
        ticked = {
            _task_key(entry, note.path, box.text): "Notta işaretlendi."
            for box in note.tasks
            if box.checked
        }
        counts += reconcile(
            store,
            _task_key(entry, note.path, ""),
            findings,
            absent_reason="Satır notta artık yok.",
            closed_by_user=ticked,
        )
    return counts


def _close_tasks_of_missing_notes(
    store: Store, entry: SourceEntry, folder: ObsidianSource
) -> TrackCounts:
    """A deleted or moved note changes no file the cursor can see, so look for it directly."""
    counts = TrackCounts()
    for item, path in _tasks(store, entry):
        if not folder.has_note(path):
            store.update_item(
                item.id,
                status=ItemStatus.LIKELY_DONE,
                resolution="Not silinmiş ya da taşınmış.",
                expected=ItemStatus.OPEN,
            )
            counts.closed += 1
    return counts
