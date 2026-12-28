"""Command line: ``nudge ui``, ``nudge collect``, ``nudge repos``, ``nudge track``,
``nudge run <agent>``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from nudge.app import AGENTS, Nudge, describe_repo
from nudge.config import ConfigError, load_settings
from nudge.core.llm import LLMNotConfiguredError
from nudge.core.trace import EventKind, TraceEvent


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        settings = load_settings(args.config)
    except ConfigError as exc:
        print(f"nudge: {exc}", file=sys.stderr)
        return 2

    if args.command == "ui":
        from nudge.ui.main import serve  # imported here: NiceGUI is only needed for the UI

        serve(settings, host=args.host, port=args.port)
        return 0

    try:
        app = Nudge(settings)
    except ConfigError as exc:
        print(f"nudge: {exc}", file=sys.stderr)
        return 2
    try:
        handler = {"collect": _collect, "repos": _repos, "track": _track, "run": _run}[args.command]
        return handler(app, args)
    finally:
        app.close()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nudge", description=__doc__)
    parser.add_argument(
        "--config", type=Path, help="configuration file (default: config/nudge.toml)"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    ui = commands.add_parser("ui", help="start the web interface")
    ui.add_argument("--host", default="127.0.0.1")
    ui.add_argument("--port", type=int, default=8080)

    commands.add_parser("collect", help="show the evidence the next run would read")
    commands.add_parser(
        "repos", help="list repositories with uncommitted, unpushed or stashed work"
    )

    commands.add_parser(
        "track", help="update items from checkboxes and project-context checks (no model)"
    )

    run = commands.add_parser("run", help="run an agent")
    run.add_argument("agent", choices=sorted(AGENTS))
    return parser


def _collect(app: Nudge, _: argparse.Namespace) -> int:
    collection = app.preview_evidence()
    for tag, since in collection.since.items():
        documents = collection.index.of_tag(tag)
        written = f"since {since:%Y-%m-%d %H:%M}" if since and since.year > 1 else "in total"
        print(f"{tag}: {len(documents)} {written}")
        for item in documents[-5:]:
            print(f"  {item.timestamp:%m-%d %H:%M}  {item.title[:60]:60}  {item.preview(60)}")
    if not collection.since:
        print("No source is configured or available.")
    return 0


def _repos(app: Nudge, _: argparse.Namespace) -> int:
    report = app.repo_report()
    for status in report.needing_attention:
        print(describe_repo(status))
    for name, error in report.errors.items():
        print(f"{name}: {error}", file=sys.stderr)
    print(f"{len(report.needing_attention)} of {len(report.statuses)} repositories need attention.")
    return 0


def _track(app: Nudge, _: argparse.Namespace) -> int:
    report = app.track()
    for line in report.scanned:
        print(line)
    for name in report.missing:
        print(f"{name}: folder not found", file=sys.stderr)
    if not report.scanned:
        print("No tracker is configured or available.")
    counts = report.counts
    print(f"{counts.added} added, {counts.reopened} reopened, {counts.closed} closed.")
    return 0


def _run(app: Nudge, args: argparse.Namespace) -> int:
    try:
        result = app.run_agent(args.agent, sink=_print_event)
    except LLMNotConfiguredError as exc:
        print(f"nudge: {exc}", file=sys.stderr)
        return 2
    print(f"\n{result.stop_reason.value}: {result.steps} steps, {result.usage.total_tokens} tokens")
    if result.final_text:
        print(result.final_text)
    return 0 if result.completed else 1


def _print_event(event: TraceEvent) -> None:
    if event.kind is EventKind.TOOL_CALL:
        print(f"[{event.step}] → {event.data['tool']}({event.data['arguments']})")
    elif event.kind is EventKind.TOOL_RESULT and event.data["is_error"]:
        print(f"[{event.step}] ✗ {event.data['content']}")


if __name__ == "__main__":
    raise SystemExit(main())
