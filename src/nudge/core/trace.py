"""Events an agent run emits, so every decision is visible: in the UI, the database and tests."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class EventKind(StrEnum):
    RUN_STARTED = "run_started"
    MODEL_REPLY = "model_reply"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    RUN_FINISHED = "run_finished"


@dataclass(frozen=True)
class TraceEvent:
    kind: EventKind
    step: int
    data: dict[str, Any]
    at: datetime = field(default_factory=lambda: datetime.now(UTC))


TraceSink = Callable[[TraceEvent], None]


class TraceRecorder:
    """A sink that keeps events in memory; useful in tests and for a run summary."""

    def __init__(self) -> None:
        self.events: list[TraceEvent] = []

    def __call__(self, event: TraceEvent) -> None:
        self.events.append(event)

    def of_kind(self, kind: EventKind) -> list[TraceEvent]:
        return [event for event in self.events if event.kind is kind]


def fan_out(*sinks: TraceSink | None) -> TraceSink:
    """One sink that forwards each event to every given sink."""
    active = [sink for sink in sinks if sink is not None]

    def forward(event: TraceEvent) -> None:
        for sink in active:
            sink(event)

    return forward
