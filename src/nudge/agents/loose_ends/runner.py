"""Runs the loose-ends agent: collect evidence, run the loop, record the run, move the cursors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.resources import files

from nudge.agents.evidence import EvidenceIndex
from nudge.agents.loose_ends.tools import LooseEndsTools
from nudge.catalog import ActiveSources, active_sources, first_reading_start
from nudge.config import Settings
from nudge.core.llm.base import LLMClient
from nudge.core.llm.types import Usage
from nudge.core.loop import Agent, AgentResult, Limits, StopReason
from nudge.core.tools import Effect, ToolRegistry
from nudge.core.trace import TraceSink, fan_out
from nudge.domain import Item, ItemStatus, SourceKind
from nudge.storage import Store

AGENT_NAME = "loose_ends"
NOTHING_NEW = "Son çalıştırmadan beri yeni ya da değişmiş belge yok; model çağrılmadı."


@dataclass(frozen=True)
class Collection:
    index: EvidenceIndex
    collected_at: datetime
    since: dict[str, datetime | None]
    """Start of the period read from each available source, by its tag; None when all of it was
    read."""


def collect_evidence(settings: Settings, store: Store, now: datetime | None = None) -> Collection:
    """Documents changed since each source's cursor.

    A first run looks back only so many days in a folder of notes, which may hold years of them,
    and reads the whole project context, which is small and holds only current records.
    """
    collected_at = now or datetime.now(UTC)
    index = EvidenceIndex()
    since: dict[str, datetime | None] = {}
    sources = active_sources(settings, store)

    for entry, folder in sources.notes:
        if folder.available():
            start = store.get_cursor(_cursor_name(entry.tag)) or first_reading_start(
                entry, collected_at
            )
            since[entry.tag] = start
            index.add_all(folder.collect(start))
    for entry, context in sources.contexts:
        if context.available():
            cursor = store.get_cursor(_cursor_name(entry.tag))
            since[entry.tag] = cursor
            index.add_all(context.documents(cursor))
    return Collection(index, collected_at, since)


def run_loose_ends(
    settings: Settings,
    store: Store,
    llm: LLMClient,
    *,
    sink: TraceSink | None = None,
    now: datetime | None = None,
    automatic: bool = False,
) -> AgentResult:
    collection = collect_evidence(settings, store, now)
    sources = active_sources(settings, store)
    git = sources.git if settings.git.agent_search else None
    tools = LooseEndsTools(collection.index, store, git, _scope(sources))
    registry = ToolRegistry(
        tools.all(),
        allowed_effects=frozenset({Effect.READ, Effect.WRITE_STATE}),
    )
    llm_settings = settings.llm_for(AGENT_NAME)
    run_id = store.start_run(AGENT_NAME, llm.model, automatic=automatic)
    agent = Agent(
        name=AGENT_NAME,
        system_prompt=load_prompt(),
        llm=llm,
        tools=registry,
        limits=Limits(llm_settings.max_steps, llm_settings.max_total_tokens),
        sink=fan_out(lambda event: store.append_event(run_id, event), sink),
    )

    try:
        if len(collection.index):
            result = agent.run(
                _task(collection, tools.visible_items([ItemStatus.OPEN]), tools.repo_names())
            )
        else:
            result = AgentResult(StopReason.COMPLETED, NOTHING_NEW, 0, Usage())
    except BaseException as exc:
        # Ctrl-C included: a run without an end would be listed as still going.
        store.finish_run(
            run_id,
            stop_reason=StopReason.INTERRUPTED.value,
            steps=0,
            input_tokens=0,
            output_tokens=0,
            final_text="",
            error=f"{type(exc).__name__}: {exc}",
        )
        raise

    store.finish_run(
        run_id,
        stop_reason=result.stop_reason.value,
        steps=result.steps,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        final_text=result.final_text,
        error=result.error,
    )
    if result.completed:
        # Only a finished review moves the cursors; an interrupted run restarts from the same point.
        for tag in collection.since:
            store.set_cursor(_cursor_name(tag), collection.collected_at)
    return result


def load_prompt() -> str:
    return files("nudge.agents.loose_ends").joinpath("prompt.md").read_text(encoding="utf-8")


def _scope(sources: ActiveSources) -> Callable[[str], bool]:
    """Whether a ref belongs to an enabled source and to a folder in it that may be read."""
    folders = {entry.tag: folder for entry, folder in sources.notes}
    contexts = {entry.tag for entry, _ in sources.contexts}

    def in_scope(ref: str) -> bool:
        tag, _, locator = ref.partition(":")
        if tag in folders:
            return folders[tag].in_scope(locator)
        return tag in contexts

    return in_scope


def _task(collection: Collection, open_items: list[Item], repos: list[str]) -> str:
    counts = collection.index.counts()
    automatic = sum(item.tracked for item in open_items)
    lines = [
        f"Today is {collection.collected_at:%Y-%m-%d %H:%M} UTC.",
        "Evidence collected for this run:",
    ]
    starts: dict[str, list[datetime | None]] = {}
    for tag, start in collection.since.items():
        starts.setdefault(tag.partition("@")[0], []).append(start)
    for kind, kind_starts in starts.items():
        start = kind_starts[0]
        if len(kind_starts) > 1:
            period = f"from {len(kind_starts)} folders, new since each was last reviewed"
        elif start and start.year > 1:
            period = f"changed since {start:%Y-%m-%d %H:%M}"
        else:
            period = "in total, never reviewed"
        lines.append(f"- {kind}: {counts[SourceKind(kind)]} documents {period}")
    lines.extend(
        (
            f"Tracked open items: {len(open_items)}, of which {automatic} are kept automatically "
            "from checkboxes and project-context checks.",
            "Review the evidence and update the item list.",
        )
    )
    if repos:
        lines.insert(-1, f"Repositories search_commits can look in: {', '.join(repos)}")
    return "\n".join(lines)


def _cursor_name(tag: str) -> str:
    return f"{AGENT_NAME}:{tag}"
