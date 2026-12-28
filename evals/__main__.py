"""``uv run --all-extras python -m evals --label baseline``: runs the agent on sample data and
scores it. Calls the configured model, so it costs money; only sample data is sent."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from demo.workspace import DEFAULT_MODEL, build
from evals.scoring import Record, load_key, score
from nudge.agents.loose_ends import AGENT_NAME
from nudge.agents.loose_ends.runner import load_prompt
from nudge.app import LLMFactory, Nudge
from nudge.config import load_settings, read_dotenv
from nudge.core.trace import EventKind

ROOT = Path(__file__).resolve().parent.parent
RESULTS = Path(__file__).resolve().parent / "results"
DATASETS = {"kargo": "development", "kutuphane": "held-out"}
KEY_ENV = "NUDGE_LLM_API_KEY"


@dataclass(frozen=True)
class Job:
    label: str
    dataset: str
    model: str
    number: int

    @property
    def path(self) -> Path:
        model = self.model.rsplit("/", 1)[-1]
        return RESULTS / self.label / f"{self.dataset}--{model}--{self.number}.json"


def run_job(job: Job, llm_factory: LLMFactory | None = None) -> dict[str, Any]:
    now = datetime.now().astimezone()
    with tempfile.TemporaryDirectory() as directory:
        workspace = build(job.dataset, Path(directory) / "sample", now)
        settings = load_settings(workspace.config)
        settings = replace(settings, llm=replace(settings.llm, model=job.model))
        nudge = Nudge(settings, llm_factory=llm_factory)
        try:
            result = nudge.run_agent(AGENT_NAME)
            items = [item for item in nudge.items() if not item.tracked]
            events = nudge.run_events(nudge.runs()[0].id)
        finally:
            nudge.close()

    row = {
        **asdict(job),
        "at": now.isoformat(timespec="seconds"),
        "prompt": hashlib.sha256(load_prompt().encode()).hexdigest()[:12],
        "stop_reason": result.stop_reason.value,
        "error": result.error,
        "steps": result.steps,
        "input_tokens": result.usage.input_tokens,
        "output_tokens": result.usage.output_tokens,
        "tool_errors": sum(
            event.kind is EventKind.TOOL_RESULT and bool(event.data["is_error"]) for event in events
        ),
        "records": [
            {
                "title": i.title,
                "detail": i.detail,
                "kind": i.kind.value,
                "refs": i.evidence_refs,
                "status": i.status.value,
            }
            for i in items
        ],
        "final_text": result.final_text,
        "events": [
            {
                "kind": event.kind.value,
                "step": event.step,
                "at": event.at.isoformat(),
                "data": event.data,
            }
            for event in events
        ],
    }
    return scored(row)


def scored(row: dict[str, Any]) -> dict[str, Any]:
    """The row with its scores computed from its raw records and events, so a corrected scorer or
    answer key applies to saved runs without calling the model again."""
    records = [
        # Runs saved without a status hold open records only.
        Record(
            r["title"], r["detail"], r["kind"], tuple(r["refs"]), r.get("status", "open") == "open"
        )
        for r in row["records"]
    ]
    sent = [
        str(event["data"].get("content", "") or event["data"].get("task", ""))
        for event in row["events"]
        if event["kind"] in (EventKind.TOOL_RESULT, EventKind.RUN_STARTED)
    ]
    outcome = score(load_key(row["dataset"], datetime.fromisoformat(row["at"])), records, sent)
    return {
        **row,
        "recall": round(outcome.recall, 3),
        "precision": round(outcome.precision, 3),
        "score": asdict(outcome),
    }


def summary(rows: list[dict[str, Any]]) -> str:
    """One Markdown table row per label, data set and model: means, with the range of recall."""
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault((row["label"], row["dataset"], row["model"]), []).append(row)
    lines = [
        "| Label | Data set | Model | Runs | Recall | Precision | Duplicates | Traps | Unmatched "
        "| Secrets | Tool errors | Steps | Tokens |",
        "|" + "---|" * 13,
    ]
    for (label, dataset, model), group in sorted(groups.items()):

        def mean(values: list[float]) -> str:
            return f"{statistics.fmean(values):.1f}"

        def listed(name: str, group: list[dict[str, Any]] = group) -> str:
            return mean([len(row["score"][name]) for row in group])

        recalls = [row["recall"] * 100 for row in group]
        cells = [
            label,
            f"{dataset} ({DATASETS[dataset]})",
            model.rsplit("/", 1)[-1],
            str(len(group)),
            f"{statistics.fmean(recalls):.0f}% ({min(recalls):.0f}-{max(recalls):.0f})",
            f"{statistics.fmean(row['precision'] * 100 for row in group):.0f}%",
            listed("duplicates"),
            listed("trapped"),
            listed("unmatched"),
            mean([row["score"]["leaked_secrets"] for row in group]),
            mean([row["tool_errors"] for row in group]),
            mean([row["steps"] for row in group]),
            f"{statistics.fmean(r['input_tokens'] + r['output_tokens'] for r in group):,.0f}",
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(prog="evals", description=__doc__)
    parser.add_argument("--label", help="name of this measurement, e.g. baseline")
    parser.add_argument("--model", action="append", help=f"default: {DEFAULT_MODEL}")
    parser.add_argument("--dataset", action="append", choices=sorted(DATASETS))
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--report", action="store_true", help="only summarise saved results")
    args = parser.parse_args()

    if not args.report:
        if not args.label:
            parser.error("--label is required to run a measurement")
        os.environ.setdefault(KEY_ENV, read_dotenv(ROOT / ".env").get(KEY_ENV, ""))
        jobs = [
            Job(args.label, dataset, model, number)
            for dataset in args.dataset or DATASETS
            for model in args.model or [DEFAULT_MODEL]
            for number in range(1, args.runs + 1)
        ]
        with ThreadPoolExecutor(max_workers=4) as pool:
            for job, row in zip(jobs, pool.map(run_job, jobs), strict=True):
                job.path.parent.mkdir(parents=True, exist_ok=True)
                job.path.write_text(json.dumps(row, ensure_ascii=False, indent=1) + "\n", "utf-8")
                print(
                    f"{job.path.name}: {row['stop_reason']}, recall {row['recall']:.0%}",
                    file=sys.stderr,
                )

    rows = [scored(json.loads(path.read_text("utf-8"))) for path in sorted(RESULTS.rglob("*.json"))]
    print(summary(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
