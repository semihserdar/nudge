"""``uv run --all-extras python -m demo``: opens nudge on sample data, separate from real items."""

from __future__ import annotations

import argparse
import os
import socket
import tempfile
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from demo.recording import RECORDING, record, replay
from demo.workspace import DEMO_DATASET, add_desktop_notes, build
from nudge.app import LLMFactory, Nudge
from nudge.config import load_settings, read_dotenv
from nudge.domain import SourceEntry, SourceKind
from nudge.ui.main import serve

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = Path(__file__).resolve().parent / ".workspace"


def prepare(target: Path, now: datetime, llm_factory: LLMFactory | None = None) -> Nudge:
    """Build the workspace in ``target`` and open nudge on it, its checkboxes already tracked."""
    workspace = build(DEMO_DATASET, target, now)
    nudge = Nudge(load_settings(workspace.config), llm_factory=llm_factory)
    names = {SourceKind.OBSIDIAN: "Obsidian notları", SourceKind.CONTEXT: "Rota belgeleri"}
    for entry in nudge.sources():
        nudge.save_source(replace(entry, name=names.get(entry.kind, "Rota repoları")))
    nudge.save_source(
        SourceEntry(SourceKind.OBSIDIAN, "", add_desktop_notes(workspace, now), first_run_days=60)
    )
    nudge.track()
    return nudge


def in_use(port: int) -> bool:
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) == 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="demo", description=__doc__)
    parser.add_argument("--port", type=int, default=8765, help="default: 8765")
    parser.add_argument(
        "--record", action="store_true", help="record a new agent run; calls the model"
    )
    args = parser.parse_args()
    if not args.record and in_use(args.port):
        # Checked before the workspace is rebuilt under the demo that is still open.
        parser.error(f"port {args.port} is in use; close the open demo or choose another --port")
    now = datetime.now().astimezone()
    with tempfile.TemporaryDirectory() as directory:
        nudge = prepare(Path(directory) / "sample" if args.record else WORKSPACE, now)
        settings = nudge.settings
        key = settings.llm.api_key_env
        os.environ.setdefault(key, read_dotenv(ROOT / ".env").get(key, ""))
        try:
            if args.record:
                row = record(nudge, now)
                print(f"{RECORDING.name}: {row['steps']} steps, {len(row['items'])} items")
                return
            replay(nudge, now)
        finally:
            nudge.close()
    print(f"nudge demo: http://127.0.0.1:{args.port}")
    serve(settings, port=args.port)


if __name__ == "__main__":
    main()
