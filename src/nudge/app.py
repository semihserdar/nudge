"""Application service: the one entry point the CLI and the UI use.

The interfaces never reach into sources, agents or storage directly, so both stay thin and the
behaviour they share is tested once, here.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from nudge import catalog
from nudge.agents import loose_ends
from nudge.agents.loose_ends.runner import Collection
from nudge.config import Settings
from nudge.core.llm import LLMClient, LLMNotConfiguredError, create_llm
from nudge.core.loop import AgentResult
from nudge.core.trace import TraceEvent, TraceSink
from nudge.domain import Item, ItemStatus, MorningRun, SourceEntry
from nudge.sources.git_repos import GitError, RepoStatus
from nudge.sources.obsidian import obsidian_url
from nudge.storage import Run, Store
from nudge.tracking import TrackReport, track

LLMFactory = Callable[[str], LLMClient]

AGENT_NAME = loose_ends.AGENT_NAME
AGENTS: dict[str, str] = {
    AGENT_NAME: "Açık işler: notlar ve proje belgeleri",
}


class AgentBusyError(RuntimeError):
    """The agent is already running; a second run would read and record the same work."""


@dataclass(frozen=True)
class RepoReport:
    statuses: list[RepoStatus]
    errors: dict[str, str]

    @property
    def needing_attention(self) -> list[RepoStatus]:
        return [status for status in self.statuses if status.needs_attention]


@dataclass(frozen=True)
class LLMStatus:
    agent: str
    provider: str
    model: str
    has_api_key: bool


class Nudge:
    def __init__(self, settings: Settings, *, llm_factory: LLMFactory | None = None) -> None:
        self.settings = settings
        self.store = Store(settings.database_path)
        self._llm_factory = llm_factory or self._configured_llm
        self._running = threading.Lock()
        self._tracking = threading.Lock()
        catalog.import_configured(settings, self.store)
        catalog.ensure_data_dir_outside(settings, self.store)

    def close(self) -> None:
        self.store.close()

    # -- managing sources ----------------------------------------------------------------------

    def sources(self) -> list[SourceEntry]:
        return self.store.sources()

    def source_available(self, entry: SourceEntry) -> bool:
        return catalog.is_available(self.settings, entry)

    def check_source(self, draft: SourceEntry) -> catalog.SourcePreview:
        """What ``draft`` would read. Raises SourceError when it cannot be saved."""
        return catalog.check(self.settings, self.store, draft)

    def save_source(self, draft: SourceEntry) -> SourceEntry:
        return catalog.save(self.settings, self.store, draft)

    def set_source_enabled(self, entry: SourceEntry, enabled: bool) -> None:
        self.store.save_source(replace(entry, enabled=enabled))

    def remove_source(self, entry: SourceEntry) -> None:
        """Stop reading a source. Its files and the items found in it stay."""
        self.store.remove_source(entry.id)

    def note_tree(self, path: Path) -> tuple[catalog.FolderNode, ...]:
        return catalog.note_tree(path)

    def followup_lists(self, path: Path) -> dict[str, int]:
        return catalog.followup_lists(path)

    def browse_folders(self, start: str = "") -> catalog.FolderListing:
        return catalog.browse(start)

    def source_of(self, ref: str) -> SourceEntry | None:
        """The source a ref points into, a removed one included."""
        tag = ref.partition(":")[0]
        known = [*self.store.sources(), *self.store.sources(removed=True)]
        return next((entry for entry in known if entry.tag == tag), None)

    # -- sources, no model needed --------------------------------------------------------------

    def preview_evidence(self) -> Collection:
        """What the next loose-ends run would read. Cursors are not moved."""
        return loose_ends.collect_evidence(self.settings, self.store)

    def repo_report(self) -> RepoReport:
        git = catalog.active_sources(self.settings, self.store).git
        if git is None:
            return RepoReport([], {})
        statuses, errors = [], {}
        for path in git.repositories():
            try:
                statuses.append(git.status(path))
            except GitError as exc:
                errors[git.display_name(path)] = str(exc)
        return RepoReport(statuses, errors)

    def track(self) -> TrackReport:
        """Update the items that need no model: checkboxes and project-context checks."""
        # Two scans at once would both add the item of a new checkbox.
        with self._tracking:
            return track(self.settings, self.store)

    # -- items and runs ------------------------------------------------------------------------

    def items(self, statuses: list[ItemStatus] | None = None) -> list[Item]:
        """Items the user has not placed first, latest on top; then the rest in the user's order."""
        self.wake_items()
        return sorted(
            self.store.items(statuses),
            key=lambda item: -1 if item.position is None else item.position,
        )

    def item(self, item_id: str) -> Item | None:
        return self.store.item(item_id)

    def arrange_items(self, item_ids: list[str]) -> None:
        """Keep the order the user gave the open list."""
        self.store.arrange_items(item_ids)

    def set_item_status(self, item_id: str, status: ItemStatus) -> Item:
        if status is ItemStatus.SNOOZED:
            raise ValueError("Snoozing needs a day: use snooze_item")
        return self.store.update_item(item_id, status=status)

    def snooze_item(self, item_id: str, until: date) -> Item:
        """Take an item off the list until the day ``until``. Raises ValueError unless that day is
        in the future."""
        if until <= local_today():
            raise ValueError("The day must be in the future")
        return self.store.update_item(item_id, status=ItemStatus.SNOOZED, snoozed_until=until)

    def restore_item(self, before: Item) -> Item:
        """Undo a status change: put back the status, day and place ``before`` had. The place
        of an item the user never moved follows from when it was last seen."""
        return self.store.update_item(
            before.id,
            status=before.status,
            snoozed_until=before.snoozed_until,
            position=before.position,
            last_seen=before.last_seen,
        )

    def wake_items(self) -> int:
        """Return the items whose day has come to the open list; how many there were."""
        return self.store.wake_items(local_today())

    def evidence_link(self, ref: str) -> str | None:
        """An ``obsidian://`` link for a note in a vault; other sources have no link to open."""
        source = self.source_of(ref)
        if source is None or not source.is_vault:
            return None
        return obsidian_url(source.path.expanduser().resolve().name, ref.partition(":")[2])

    def runs(self, limit: int = 50) -> list[Run]:
        return self.store.runs(limit)

    def run_events(self, run_id: int) -> list[TraceEvent]:
        return self.store.events(run_id)

    # -- agents ---------------------------------------------------------------------------------

    def llm_status(self, agent: str) -> LLMStatus:
        llm = self.settings.llm_for(agent)
        has_key = bool(self.settings.api_key_for(llm)) if llm.configured else False
        return LLMStatus(agent, llm.provider, llm.model or "-", has_key)

    def run_agent(self, agent: str, *, sink: TraceSink | None = None) -> AgentResult:
        """Run one agent. Raises LLMNotConfiguredError when no model is configured for it, and
        AgentBusyError while a run is in progress.

        The trackers run first, so the agent sees the tracked items and does not record them again.
        """
        if agent != loose_ends.AGENT_NAME:
            raise KeyError(f"Unknown agent '{agent}'. Known: {', '.join(AGENTS)}")
        llm = self._llm_factory(agent)
        if not self._running.acquire(blocking=False):
            raise AgentBusyError(agent)
        try:
            return self._run_loose_ends(llm, sink=sink)
        finally:
            self._running.release()

    def model_ready(self, agent: str) -> bool:
        """Whether a model is configured for ``agent`` with the key it needs. No call is made."""
        try:
            self._llm_factory(agent)
        except LLMNotConfiguredError:
            return False
        return True

    def morning_run(self) -> MorningRun:
        return self.store.morning_run()

    def save_morning_run(
        self, *, enabled: bool, at: time, now: datetime | None = None
    ) -> MorningRun:
        """Switch the morning run on or off. When the time has passed or today's run was made it
        starts tomorrow, so changing the setting never spends money at once."""
        now = now or local_now()
        last_day = self.store.morning_run().last_day
        today_is_open = at > now.time() and last_day != now.date()
        next_day = now.date() if today_is_open else now.date() + timedelta(days=1)
        plan = MorningRun(enabled, at, next_day, last_day)
        self.store.save_morning_run(plan)
        return plan

    def run_if_morning(self, *, now: datetime | None = None) -> AgentResult | None:
        """Run the agent if the user turned the morning run on and today's is due. A run that
        fails is not repeated until the next day, so a fault cannot spend money again and again."""
        now = now or local_now()
        plan = self.store.morning_run()
        if not plan.due(now) or not self._running.acquire(blocking=False):
            return None
        try:
            llm = self._llm_factory(loose_ends.AGENT_NAME)
            if not self.store.claim_morning_run(plan, now.date()):
                return None
            return self._run_loose_ends(llm, automatic=True)
        except LLMNotConfiguredError:
            return None
        finally:
            self._running.release()

    def _run_loose_ends(
        self, llm: LLMClient, *, sink: TraceSink | None = None, automatic: bool = False
    ) -> AgentResult:
        self.track()
        return loose_ends.run_loose_ends(
            self.settings,
            self.store,
            llm,
            sink=sink,
            now=datetime.now(UTC),
            automatic=automatic,
        )

    def _configured_llm(self, agent: str) -> LLMClient:
        llm = self.settings.llm_for(agent)
        return create_llm(llm, api_key=self.settings.api_key_for(llm))


def local_now() -> datetime:
    return datetime.now().astimezone()


def local_today() -> date:
    return local_now().date()


def describe_repo(status: RepoStatus) -> str:
    """One line: name, branch and whatever is left uncommitted, unpushed or stashed."""
    parts = [f"{status.name} [{status.branch}]"]
    if not status.has_remote:
        parts.append("no remote")
    if status.changed_files:
        shown = ", ".join(status.changed_files[:5])
        parts.append(f"{len(status.changed_files)} changed: {shown}")
    if status.unpushed:
        parts.append(f"unpushed: {'; '.join(status.unpushed[:5])}")
    if status.stashes:
        parts.append(
            "stashes: " + "; ".join(f"{s.ref} ({s.age}) {s.subject}" for s in status.stashes)
        )
    return " | ".join(parts)
