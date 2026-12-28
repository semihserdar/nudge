"""A real agent run on the demo workspace, recorded once and shown in every demo, so the agent's
steps can be followed without an API key.

Dates are stored relative to the day of the recording, like those of the sample notes, so the refs
in the run match the notes of the day the demo is opened.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from demo.workspace import resolve_days
from nudge.agents.loose_ends import AGENT_NAME
from nudge.app import Nudge
from nudge.core.llm import LLMError
from nudge.core.trace import EventKind, TraceEvent
from nudge.domain import ItemKind, ItemStatus

RECORDING = Path(__file__).resolve().parent / "recorded_run.json"
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


def record(nudge: Nudge, now: datetime, path: Path = RECORDING) -> dict[str, Any]:
    """Run the agent with the configured model and save the run. Costs money; sends sample data."""
    result = nudge.run_agent(AGENT_NAME)
    if not result.completed:
        raise LLMError(f"The run did not complete: {result.stop_reason.value} {result.error}")
    run = nudge.runs(1)[0]
    row = {
        "recorded_on": f"{now:%d.%m.%Y}",
        "model": run.model,
        "steps": run.steps,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "final_text": run.final_text,
        "events": [
            {"kind": e.kind.value, "step": e.step, "at": e.at.isoformat(), "data": e.data}
            for e in nudge.run_events(run.id)
        ],
        "items": [
            {
                "kind": i.kind.value,
                "title": i.title,
                "detail": i.detail,
                "status": i.status.value,
                "resolution": i.resolution,
                "refs": i.evidence_refs,
            }
            for i in reversed(nudge.items())
            if not i.tracked
        ],
    }
    # The moments of the events only matter relative to each other, so they stay as they are.
    text = json.dumps(row, ensure_ascii=False, indent=1)
    path.write_text(_with_relative_days(text, now) + "\n", encoding="utf-8")
    return row


def replay(nudge: Nudge, now: datetime, path: Path = RECORDING) -> None:
    """Put the recorded run and the items it found into the demo's database, marked as recorded."""
    row = json.loads(resolve_days(path.read_text(encoding="utf-8"), now))
    store = nudge.store
    run_id = store.start_run(AGENT_NAME, row["model"])
    moments = [datetime.fromisoformat(event["at"]) for event in row["events"]]
    for event, moment in zip(row["events"], moments, strict=True):
        at = now.astimezone(UTC) - timedelta(minutes=1) - (max(moments) - moment)
        store.append_event(
            run_id, TraceEvent(EventKind(event["kind"]), event["step"], event["data"], at)
        )
    store.finish_run(
        run_id,
        stop_reason="completed",
        steps=row["steps"],
        input_tokens=row["input_tokens"],
        output_tokens=row["output_tokens"],
        final_text=(
            f"**Kayıtlı çalıştırma.** Bu örnek verilerle {row['recorded_on']} tarihinde gerçek "
            f"modelle yapıldı; demo açılırken model çağrılmadı.\n\n{row['final_text']}"
        ),
    )
    for item in row["items"]:
        added = store.add_item(ItemKind(item["kind"]), item["title"], item["detail"], item["refs"])
        if item["status"] != ItemStatus.OPEN:
            store.update_item(
                added.id, status=ItemStatus(item["status"]), resolution=item["resolution"]
            )


def _with_relative_days(text: str, now: datetime) -> str:
    def relative(match: re.Match[str]) -> str:
        try:
            day = datetime.fromisoformat(match.group()).date()
        except ValueError:
            return match.group()
        return f"{{{{{(day - now.date()).days}}}}}"

    return _DATE.sub(relative, text)
