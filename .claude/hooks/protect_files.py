"""PreToolUse hook: keeps the coding agent's edit tools away from files only the user may change."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROTECTED = {
    ".env": "it holds the user's API key",
    "config/nudge.toml": "it is the user's own configuration; change config/nudge.example.toml",
    "tests/test_read_only.py": "it proves that the user's notes stay untouched (AGENTS.md)",
}


def main() -> int:
    tool_input = json.load(sys.stdin)["tool_input"]
    target = Path(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    for name, reason in PROTECTED.items():
        if (ROOT / target).resolve() == (ROOT / name).resolve():
            print(
                f"Blocked: {name} is protected because {reason}. Explain the change you need and "
                "let the user make it.",
                file=sys.stderr,
            )
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
