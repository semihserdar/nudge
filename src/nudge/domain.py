"""Domain types shared by sources, agents, storage and the UI."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time
from enum import StrEnum
from pathlib import Path


class SourceKind(StrEnum):
    OBSIDIAN = "obsidian"
    CONTEXT = "context"
    GIT = "git"


@dataclass(frozen=True)
class SourceEntry:
    """A folder the user lets nudge read. ``OBSIDIAN`` stands for every folder of notes, a vault or
    not: the stored items and saved measurements carry that name in their refs."""

    kind: SourceKind
    name: str
    path: Path
    enabled: bool = True
    is_vault: bool = False
    include: tuple[str, ...] = ()
    """Folders or single notes inside ``path``; empty means all of it."""
    exclude: tuple[str, ...] = ()
    first_run_days: int = 1
    """How far back the first reading of a notes folder goes; 0 reads every note."""
    followups_file: str = "followups.md"
    """The list of deferred work in a project folder; empty when there is none."""
    id: int = 0
    """0 until the entry is stored."""
    primary: bool = False
    """Taken over from the configuration file: its refs carry no number."""

    @property
    def suffix(self) -> str:
        """Tells the refs, item keys and cursors of several sources of one kind apart."""
        return "" if self.primary else f"@{self.id}"

    @property
    def tag(self) -> str:
        return self.kind.value + self.suffix


@dataclass(frozen=True)
class Evidence:
    """A piece of raw text taken from a source, the input an agent reasons over.

    ``ref`` is stable across runs, so an item can point back to the evidence it came from.
    """

    source: SourceKind
    ref: str
    title: str
    text: str
    timestamp: datetime
    url: str | None = None
    meta: Mapping[str, str] = field(default_factory=dict)

    @property
    def tag(self) -> str:
        """The :attr:`SourceEntry.tag` of the source this came from."""
        return self.ref.partition(":")[0]

    def preview(self, length: int = 200) -> str:
        flat = " ".join(self.text.split())
        return flat if len(flat) <= length else flat[: length - 1] + "…"


class ItemKind(StrEnum):
    TASK = "task"
    WAITING_ON_ME = "waiting_on_me"
    REPO_FIX = "repo_fix"
    DECISION_CANDIDATE = "decision_candidate"


class ItemStatus(StrEnum):
    OPEN = "open"
    LIKELY_DONE = "likely_done"
    DONE = "done"
    SNOOZED = "snoozed"
    DISMISSED = "dismissed"

    @property
    def on_the_list(self) -> bool:
        """Whether an item with this status still waits for the user."""
        return self in (ItemStatus.OPEN, ItemStatus.LIKELY_DONE)


@dataclass(frozen=True)
class Item:
    """An open end found by an agent: something to do, answer, fix or decide."""

    id: str
    kind: ItemKind
    title: str
    detail: str
    status: ItemStatus
    evidence_refs: tuple[str, ...]
    first_seen: datetime
    last_seen: datetime
    resolution: str = ""
    key: str = ""
    """Set on items a tracker owns: names the source line or check, so a later run updates the
    same item, and closes it when the line or the problem is gone."""
    snoozed_until: date | None = None
    """The day a snoozed item returns to the list; None on one snoozed without a day."""
    position: int | None = None
    """Its place in the order the user gave the open list; None until the user has placed it."""

    @property
    def tracked(self) -> bool:
        return bool(self.key)


@dataclass(frozen=True)
class MorningRun:
    """When the agent starts by itself. Off until the user turns it on."""

    enabled: bool
    at: time
    next_day: date
    """The first day on which it may run; it moves on when a run starts."""
    last_day: date | None = None
    """The day of its latest run."""

    def due(self, now: datetime) -> bool:
        return self.enabled and now.date() >= self.next_day and now.time() >= self.at
