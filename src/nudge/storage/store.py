"""SQLite store.

The schema is versioned with ``PRAGMA user_version``: each entry of ``_MIGRATIONS`` runs once, in
order, and an applied entry is never edited. A schema change is a new entry at the end. Entries are
split at each semicolon, so none may stand inside a value or a comment.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from nudge.core.trace import EventKind, TraceEvent
from nudge.domain import Item, ItemKind, ItemStatus, MorningRun, SourceEntry, SourceKind

_MIGRATIONS: tuple[str, ...] = (
    """
    CREATE TABLE cursors (
        name       TEXT PRIMARY KEY,
        value      TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE runs (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        agent         TEXT NOT NULL,
        model         TEXT NOT NULL,
        started_at    TEXT NOT NULL,
        finished_at   TEXT,
        stop_reason   TEXT,
        steps         INTEGER NOT NULL DEFAULT 0,
        input_tokens  INTEGER NOT NULL DEFAULT 0,
        output_tokens INTEGER NOT NULL DEFAULT 0,
        final_text    TEXT NOT NULL DEFAULT '',
        error         TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE trace_events (
        run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
        seq    INTEGER NOT NULL,
        kind   TEXT NOT NULL,
        step   INTEGER NOT NULL,
        at     TEXT NOT NULL,
        data   TEXT NOT NULL,
        PRIMARY KEY (run_id, seq)
    );
    CREATE TABLE items (
        id            TEXT PRIMARY KEY,
        kind          TEXT NOT NULL,
        title         TEXT NOT NULL,
        detail        TEXT NOT NULL,
        status        TEXT NOT NULL,
        evidence_refs TEXT NOT NULL,
        first_seen    TEXT NOT NULL,
        last_seen     TEXT NOT NULL,
        resolution    TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX items_status ON items(status);
    """,
    """
    ALTER TABLE items ADD COLUMN key TEXT NOT NULL DEFAULT '';
    CREATE UNIQUE INDEX items_key ON items(key) WHERE key != '';
    """,
    # AUTOINCREMENT: an id is part of item refs, so it is never given to a second source.
    """
    CREATE TABLE sources (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        kind           TEXT NOT NULL,
        name           TEXT NOT NULL,
        path           TEXT NOT NULL,
        enabled        INTEGER NOT NULL,
        is_vault       INTEGER NOT NULL,
        include        TEXT NOT NULL,
        exclude        TEXT NOT NULL,
        first_run_days INTEGER NOT NULL,
        followups_file TEXT NOT NULL,
        is_primary     INTEGER NOT NULL,
        removed        INTEGER NOT NULL DEFAULT 0
    );
    """,
    """
    ALTER TABLE items ADD COLUMN snoozed_until TEXT;
    """,
    """
    ALTER TABLE items ADD COLUMN position INTEGER;
    """,
    # One row: the setting always exists, switched off.
    """
    CREATE TABLE morning_run (
        id       INTEGER PRIMARY KEY CHECK (id = 1),
        enabled  INTEGER NOT NULL,
        at       TEXT NOT NULL,
        next_day TEXT NOT NULL
    );
    INSERT INTO morning_run VALUES (1, 0, '08:00', '0001-01-01');
    ALTER TABLE runs ADD COLUMN automatic INTEGER NOT NULL DEFAULT 0;
    """,
    """
    ALTER TABLE morning_run ADD COLUMN last_day TEXT;
    """,
)


_SOURCE_COLUMNS = (
    "kind",
    "name",
    "path",
    "enabled",
    "is_vault",
    "include",
    "exclude",
    "first_run_days",
    "followups_file",
    "is_primary",
)


@dataclass(frozen=True)
class Run:
    id: int
    agent: str
    model: str
    started_at: datetime
    finished_at: datetime | None
    stop_reason: str | None
    steps: int
    input_tokens: int
    output_tokens: int
    final_text: str
    error: str
    automatic: bool = False
    """Started by the morning run, not by the user."""


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._lock = threading.RLock()
        self._migrate()

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @contextmanager
    def _write(self) -> Iterator[None]:
        """One transaction. It holds the database from its start, so what it reads is still true
        when it writes, for the threads that share this connection and for other processes."""
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            yield

    @property
    def schema_version(self) -> int:
        return int(self._db.execute("PRAGMA user_version").fetchone()[0])

    # -- cursors -------------------------------------------------------------------------------

    def get_cursor(self, name: str) -> datetime | None:
        row = self._db.execute("SELECT value FROM cursors WHERE name = ?", (name,)).fetchone()
        return datetime.fromisoformat(row["value"]) if row else None

    def set_cursor(self, name: str, value: datetime) -> None:
        with self._write():
            self._db.execute(
                "INSERT INTO cursors (name, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(name) DO UPDATE SET value = excluded.value, "
                "updated_at = excluded.updated_at",
                (name, value.isoformat(), _now()),
            )

    # -- sources -------------------------------------------------------------------------------

    def sources(self, *, removed: bool = False) -> list[SourceEntry]:
        """Stored sources in the order they were added; with ``removed``, only the removed ones."""
        rows = self._db.execute("SELECT * FROM sources WHERE removed = ? ORDER BY id", (removed,))
        return [_source_from_row(row) for row in rows]

    def import_sources(self, entries: Iterable[SourceEntry]) -> None:
        """Store ``entries`` unless any source was ever stored, removed ones included."""
        with self._write():
            if self._db.execute("SELECT 1 FROM sources LIMIT 1").fetchone() is None:
                for entry in entries:
                    self._insert_source(entry)

    def save_source(self, entry: SourceEntry) -> SourceEntry:
        """Add an entry whose id is 0, or replace the stored one; a removed one comes back."""
        with self._write():
            if entry.id == 0:
                return replace(entry, id=self._insert_source(entry))
            changed = self._db.execute(
                f"UPDATE sources SET {', '.join(f'{c} = ?' for c in _SOURCE_COLUMNS)}, removed = 0 "
                "WHERE id = ?",
                (*_source_values(entry), entry.id),
            )
        if not changed.rowcount:
            raise KeyError(entry.id)
        return entry

    def remove_source(self, source_id: int) -> None:
        """Hide a source. The row stays, so the same folder added again finds its items."""
        with self._write():
            self._db.execute("UPDATE sources SET removed = 1 WHERE id = ?", (source_id,))

    def _insert_source(self, entry: SourceEntry) -> int:
        cursor = self._db.execute(
            f"INSERT INTO sources ({', '.join(_SOURCE_COLUMNS)}) "
            f"VALUES ({', '.join('?' * len(_SOURCE_COLUMNS))})",
            _source_values(entry),
        )
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    # -- the morning run -----------------------------------------------------------------------

    def morning_run(self) -> MorningRun:
        row = self._db.execute("SELECT * FROM morning_run").fetchone()
        return MorningRun(
            enabled=bool(row["enabled"]),
            at=time.fromisoformat(row["at"]),
            next_day=date.fromisoformat(row["next_day"]),
            last_day=date.fromisoformat(row["last_day"]) if row["last_day"] else None,
        )

    def save_morning_run(self, plan: MorningRun) -> None:
        with self._write():
            self._db.execute(
                "UPDATE morning_run SET enabled = ?, at = ?, next_day = ?",
                (plan.enabled, plan.at.isoformat("minutes"), plan.next_day.isoformat()),
            )

    def claim_morning_run(self, plan: MorningRun, today: date) -> bool:
        """Mark today's run as made. False when the plan was changed or another nudge process took
        this run, so each day is run once."""
        with self._write():
            claimed = self._db.execute(
                "UPDATE morning_run SET next_day = ?, last_day = ? "
                "WHERE enabled = 1 AND next_day = ?",
                (
                    (today + timedelta(days=1)).isoformat(),
                    today.isoformat(),
                    plan.next_day.isoformat(),
                ),
            )
        return claimed.rowcount == 1

    # -- runs and traces -----------------------------------------------------------------------

    def start_run(self, agent: str, model: str, *, automatic: bool = False) -> int:
        with self._write():
            cursor = self._db.execute(
                "INSERT INTO runs (agent, model, started_at, automatic) VALUES (?, ?, ?, ?)",
                (agent, model, _now(), automatic),
            )
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    def append_event(self, run_id: int, event: TraceEvent) -> None:
        with self._write():
            self._db.execute(
                "INSERT INTO trace_events (run_id, seq, kind, step, at, data) "
                "VALUES (?, (SELECT COUNT(*) FROM trace_events WHERE run_id = ?), ?, ?, ?, ?)",
                (
                    run_id,
                    run_id,
                    event.kind.value,
                    event.step,
                    event.at.isoformat(),
                    json.dumps(event.data, ensure_ascii=False, default=str),
                ),
            )

    def finish_run(
        self,
        run_id: int,
        *,
        stop_reason: str,
        steps: int,
        input_tokens: int,
        output_tokens: int,
        final_text: str,
        error: str = "",
    ) -> None:
        with self._write():
            self._db.execute(
                "UPDATE runs SET finished_at = ?, stop_reason = ?, steps = ?, input_tokens = ?, "
                "output_tokens = ?, final_text = ?, error = ? WHERE id = ?",
                (
                    _now(),
                    stop_reason,
                    steps,
                    input_tokens,
                    output_tokens,
                    final_text,
                    error,
                    run_id,
                ),
            )

    def runs(self, limit: int = 50) -> list[Run]:
        rows = self._db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,))
        return [_run_from_row(row) for row in rows]

    def events(self, run_id: int) -> list[TraceEvent]:
        rows = self._db.execute(
            "SELECT kind, step, at, data FROM trace_events WHERE run_id = ? ORDER BY seq",
            (run_id,),
        )
        return [
            TraceEvent(
                kind=EventKind(row["kind"]),
                step=row["step"],
                data=json.loads(row["data"]),
                at=datetime.fromisoformat(row["at"]),
            )
            for row in rows
        ]

    # -- items ---------------------------------------------------------------------------------

    def add_item(
        self,
        kind: ItemKind,
        title: str,
        detail: str,
        evidence_refs: Iterable[str],
        *,
        key: str = "",
    ) -> Item:
        now = datetime.now(UTC)
        item = Item(
            id=uuid.uuid4().hex[:12],
            kind=kind,
            title=title,
            detail=detail,
            status=ItemStatus.OPEN,
            evidence_refs=tuple(dict.fromkeys(evidence_refs)),
            first_seen=now,
            last_seen=now,
            key=key,
        )
        with self._write():
            self._db.execute(
                "INSERT INTO items (id, kind, title, detail, status, evidence_refs, first_seen, "
                "last_seen, key) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    item.id,
                    item.kind.value,
                    item.title,
                    item.detail,
                    item.status.value,
                    json.dumps(list(item.evidence_refs)),
                    now.isoformat(),
                    now.isoformat(),
                    key,
                ),
            )
        return item

    def update_item(
        self,
        item_id: str,
        *,
        title: str | None = None,
        detail: str | None = None,
        add_evidence: Iterable[str] = (),
        status: ItemStatus | None = None,
        resolution: str | None = None,
        snoozed_until: date | None = None,
        position: int | None = None,
        last_seen: datetime | None = None,
        expected: ItemStatus | None = None,
    ) -> Item:
        """Change the given fields. A new ``status`` replaces the day the item was snoozed to, and
        its place in the list unless it was on the open list and stays there. With ``expected``,
        an item whose status is no longer that one is left as it is: the user got there first."""
        with self._write():
            current = self.item(item_id)
            if current is None:
                raise KeyError(item_id)
            if expected is not None and current.status is not expected:
                return current
            refs = tuple(dict.fromkeys((*current.evidence_refs, *add_evidence)))
            until = current.snoozed_until if status is None else snoozed_until
            if status is None or (status.on_the_list and current.status.on_the_list):
                position = current.position
            self._db.execute(
                "UPDATE items SET title = ?, detail = ?, evidence_refs = ?, status = ?, "
                "resolution = ?, last_seen = ?, snoozed_until = ?, "
                "position = ? WHERE id = ?",
                (
                    title if title is not None else current.title,
                    detail if detail is not None else current.detail,
                    json.dumps(list(refs)),
                    (status or current.status).value,
                    resolution if resolution is not None else current.resolution,
                    last_seen.isoformat() if last_seen else _now(),
                    until.isoformat() if until else None,
                    position,
                    item_id,
                ),
            )
        updated = self.item(item_id)
        assert updated is not None
        return updated

    def arrange_items(self, item_ids: Iterable[str]) -> None:
        """Give the items the places they have in ``item_ids``."""
        with self._write():
            self._db.executemany(
                "UPDATE items SET position = ? WHERE id = ?", list(enumerate(item_ids))
            )

    def wake_items(self, today: date) -> int:
        """Reopen the items snoozed until ``today`` or earlier. They count as just seen, so they
        return to the top of the list. Items snoozed without a day stay where they are."""
        with self._write():
            woken = self._db.execute(
                "UPDATE items SET status = ?, snoozed_until = NULL, last_seen = ? "
                "WHERE status = ? AND snoozed_until <= ?",
                (ItemStatus.OPEN.value, _now(), ItemStatus.SNOOZED.value, today.isoformat()),
            )
        return woken.rowcount

    def item(self, item_id: str) -> Item | None:
        row = self._db.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        return _item_from_row(row) if row else None

    def item_by_key(self, key: str) -> Item | None:
        row = self._db.execute("SELECT * FROM items WHERE key = ? AND key != ''", (key,)).fetchone()
        return _item_from_row(row) if row else None

    def items_with_key_prefix(self, prefix: str) -> list[Item]:
        """Tracked items whose key starts with ``prefix``; compared literally, not as a pattern."""
        rows = self._db.execute(
            "SELECT * FROM items WHERE key != '' AND substr(key, 1, ?) = ? ORDER BY first_seen",
            (len(prefix), prefix),
        )
        return [_item_from_row(row) for row in rows]

    def items(self, statuses: Iterable[ItemStatus] | None = None) -> list[Item]:
        if statuses is None:
            rows = self._db.execute("SELECT * FROM items ORDER BY last_seen DESC")
        else:
            wanted = [status.value for status in statuses]
            marks = ",".join("?" * len(wanted))
            rows = self._db.execute(
                f"SELECT * FROM items WHERE status IN ({marks}) ORDER BY last_seen DESC", wanted
            )
        return [_item_from_row(row) for row in rows]

    def _migrate(self) -> None:
        while self.schema_version < len(_MIGRATIONS):
            # An entry and its version number are stored together, or not at all.
            with self._write():
                version = self.schema_version
                if version == len(_MIGRATIONS):
                    return  # another process was faster
                for statement in _MIGRATIONS[version].split(";"):
                    self._db.execute(statement)
                self._db.execute(f"PRAGMA user_version = {version + 1}")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _item_from_row(row: sqlite3.Row) -> Item:
    until = row["snoozed_until"]
    return Item(
        id=row["id"],
        kind=ItemKind(row["kind"]),
        title=row["title"],
        detail=row["detail"],
        status=ItemStatus(row["status"]),
        evidence_refs=tuple(json.loads(row["evidence_refs"])),
        first_seen=datetime.fromisoformat(row["first_seen"]),
        last_seen=datetime.fromisoformat(row["last_seen"]),
        resolution=row["resolution"],
        key=row["key"],
        snoozed_until=date.fromisoformat(until) if until else None,
        position=row["position"],
    )


def _source_values(entry: SourceEntry) -> tuple[object, ...]:
    return (
        entry.kind.value,
        entry.name,
        str(entry.path),
        entry.enabled,
        entry.is_vault,
        json.dumps(entry.include, ensure_ascii=False),
        json.dumps(entry.exclude, ensure_ascii=False),
        entry.first_run_days,
        entry.followups_file,
        entry.primary,
    )


def _source_from_row(row: sqlite3.Row) -> SourceEntry:
    return SourceEntry(
        kind=SourceKind(row["kind"]),
        name=row["name"],
        path=Path(row["path"]),
        enabled=bool(row["enabled"]),
        is_vault=bool(row["is_vault"]),
        include=tuple(json.loads(row["include"])),
        exclude=tuple(json.loads(row["exclude"])),
        first_run_days=row["first_run_days"],
        followups_file=row["followups_file"],
        id=row["id"],
        primary=bool(row["is_primary"]),
    )


def _run_from_row(row: sqlite3.Row) -> Run:
    finished = row["finished_at"]
    return Run(
        id=row["id"],
        agent=row["agent"],
        model=row["model"],
        started_at=datetime.fromisoformat(row["started_at"]),
        finished_at=datetime.fromisoformat(finished) if finished else None,
        stop_reason=row["stop_reason"],
        steps=row["steps"],
        input_tokens=row["input_tokens"],
        output_tokens=row["output_tokens"],
        final_text=row["final_text"],
        error=row["error"],
        automatic=bool(row["automatic"]),
    )
