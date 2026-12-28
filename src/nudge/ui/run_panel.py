"""Starts an agent in a worker thread and streams its trace into the page.

The agent loop is blocking, so it runs in :func:`nicegui.run.io_bound`. Trace events arrive on
that worker thread; they are queued and drained by a UI timer on the event loop, because page
elements must only be changed from the event loop.
"""

from __future__ import annotations

import queue
from collections.abc import Callable, Iterable

from nicegui import run, ui

from nudge.app import AgentBusyError, Nudge
from nudge.core.llm import LLMNotConfiguredError
from nudge.core.trace import EventKind, TraceEvent
from nudge.ui.layout import STOP_LABELS, box, button, heading

_ICONS = {
    EventKind.RUN_STARTED: ("play_circle", "accent"),
    EventKind.MODEL_REPLY: ("psychology", "accent"),
    EventKind.TOOL_CALL: ("build", "amber"),
    EventKind.TOOL_RESULT: ("subdirectory_arrow_right", ""),
    EventKind.RUN_FINISHED: ("flag", "accent"),
}


class RunPanel:
    def __init__(self, nudge: Nudge, agent: str, on_finished: Callable[[], None]) -> None:
        self._nudge = nudge
        self._agent = agent
        self._on_finished = on_finished
        self._events: queue.SimpleQueue[TraceEvent] = queue.SimpleQueue()

        self._button = button("Agent'ı çalıştır", "bolt", self.start).tooltip(
            "İşaretlemediğiniz açık işleri değişen notlarda ve proje belgelerinde arar. "
            "Model kullanır, token harcar."
        )

    def log_card(self) -> None:
        """The live trace, placed by the page; it stays hidden until the agent is started."""
        with box("n-card n-pad flex flex-col gap-3") as self._card:
            with ui.row().classes("items-center gap-3"):
                heading("Çalıştırma günlüğü")
                self._spinner = ui.spinner(size="sm")
            self._log = box("n-trace")
        self._card.visible = False

    async def start(self) -> None:
        self._log.clear()
        self._card.visible = True
        self._button.disable()
        self._spinner.visible = True
        timer = ui.timer(0.25, self._drain)
        try:
            result = await run.io_bound(self._nudge.run_agent, self._agent, sink=self._events.put)
        except LLMNotConfiguredError as exc:
            self._card.visible = False
            ui.notify(str(exc), type="warning", multi_line=True, timeout=8000)
        except AgentBusyError:
            self._card.visible = False
            ui.notify("Agent şu an zaten çalışıyor. Bitince yeniden deneyin.", type="warning")
        else:
            message = f"{STOP_LABELS[result.stop_reason][0]}: {result.steps} adım"
            if result.completed:
                ui.notify(message, type="positive")
            else:
                ui.notify(message, type="warning")
        finally:
            timer.active = False
            self._drain()
            self._spinner.visible = False
            self._button.enable()
            self._on_finished()

    def _drain(self) -> None:
        while True:
            try:
                event = self._events.get_nowait()
            except queue.Empty:
                return
            with self._log:
                render_event(event)


def trace_log(events: Iterable[TraceEvent]) -> None:
    with box("n-trace"):
        for event in events:
            render_event(event)


def render_event(event: TraceEvent) -> None:
    icon, colour = _ICONS[event.kind]
    with box("n-event"):
        ui.icon(icon).classes(colour)
        ui.label(f"#{event.step}").classes("n-faint n-mono")
        ui.label(describe_event(event)).classes("n-text n-mono")


def describe_event(event: TraceEvent) -> str:
    data = event.data
    match event.kind:
        case EventKind.RUN_STARTED:
            return f"başladı · model {data.get('model')}"
        case EventKind.MODEL_REPLY:
            calls = ", ".join(data.get("tool_calls", [])) or "yanıt"
            tokens = f"{data.get('input_tokens', 0)}+{data.get('output_tokens', 0)} token"
            text = str(data.get("text", "")).strip()
            return f"{calls} · {tokens}" + (f"\n{text[:400]}" if text else "")
        case EventKind.TOOL_CALL:
            return f"{data.get('tool')}({data.get('arguments')})"
        case EventKind.TOOL_RESULT:
            prefix = "HATA: " if data.get("is_error") else ""
            return prefix + str(data.get("content", ""))[:300]
        case EventKind.RUN_FINISHED:
            return f"bitti · {data.get('stop_reason')} {data.get('error') or ''}".strip()
    return ""
