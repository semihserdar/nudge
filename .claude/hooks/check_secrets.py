"""PreToolUse hook: stops a git commit or push that would publish a secret.

Before a commit it reads every file git could take, not only the staged ones, because the command
may stage and commit in one go. Before a push it reads what the unpublished commits added, because
a secret deleted in a later commit is still in the history. Exit code 2 blocks the command and
hands the message on stderr to the coding agent. A found value is never printed.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PRIVATE_FILES = {".env", "config/nudge.toml"}
INVENTED_SECRETS = {"src/nudge/redact.py", "tests/test_redact.py"}
"""Files that show what a secret looks like. The values of ``.env`` are still looked for in them."""
_SHORTEST_VALUE = 8
_SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASS|PWD", re.I)
_COMMAND = re.compile(r"\bgit(?:\s+-\S+(?:\s+[^-\s]\S*)?)*\s+(?P<name>commit|push)\b")


def git(*arguments: str) -> str:
    done = subprocess.run(
        ["git", "-c", "core.quotePath=false", *arguments], cwd=ROOT, capture_output=True, check=True
    )
    return done.stdout.decode("utf-8", errors="replace")


def names(*arguments: str) -> list[str]:
    return [name for name in git(*arguments, "-z").split("\0") if name]


def private_values() -> list[str]:
    path = ROOT / ".env"
    lines = path.read_text("utf-8").splitlines() if path.is_file() else []
    pairs = [line.partition("=") for line in lines if not line.lstrip().startswith("#")]
    # Another setting, such as a path, also stands in ordinary files.
    values = [value.strip().strip("\"'") for name, _, value in pairs if _SECRET_NAME.search(name)]
    return [value for value in values if len(value) >= _SHORTEST_VALUE]


def committable() -> Iterator[tuple[str, str]]:
    """Path and text of each file on disk that git does not ignore, and of each staged version
    that differs from the one on disk."""
    for name in names("ls-files", "--cached", "--others", "--exclude-standard"):
        path = ROOT / name
        if path.is_file():
            yield name, path.read_text("utf-8", errors="replace")
    staged = set(names("ls-files", "--cached"))
    for name in names("diff", "--name-only"):
        if name in staged:
            yield name, git("show", f":{name}")


def unpublished() -> Iterator[tuple[str, str]]:
    """Path and added lines of each file changed by a commit that no remote has."""
    log = git("log", "-p", "-m", "--no-ext-diff", "--format=", "--all", "--not", "--remotes")
    for change in re.split(r"^diff --git ", log, flags=re.M):
        path = re.search(r"^\+\+\+ b/(.+?)\t?$", change, re.M)
        if path:
            added = [line[1:] for line in change[path.end() :].split("\n") if line[:1] == "+"]
            yield path[1], "\n".join(added)


def problems(files: Iterator[tuple[str, str]], values: list[str]) -> list[str]:
    # The hook runs outside the project's environment, so the package is found by its path.
    sys.path.insert(0, str(ROOT / "src"))
    from nudge.redact import holds_known_secret

    found: dict[str, None] = {}
    for name, text in files:
        if name in PRIVATE_FILES:
            found[f"{name}: a private file"] = None
        elif any(value in text for value in values):
            found[f"{name}: holds a value from .env"] = None
        elif name not in INVENTED_SECRETS and holds_known_secret(text):
            found[f"{name}: holds a key, token or password"] = None
    return list(found)


def main() -> int:
    command = json.load(sys.stdin)["tool_input"].get("command", "")
    asked = {match["name"] for match in _COMMAND.finditer(command)}
    found: list[str] = []
    if asked:
        values = private_values()
        found += problems(committable(), values)
        if "push" in asked:
            found += [f"{p} (in a commit)" for p in problems(unpublished(), values)]
    if not found:
        return 0
    print(
        "Blocked: this repository is public and these files must not be published:\n- "
        + "\n- ".join(found)
        + "\nRemove the secret or add the file to .gitignore; do not work around this check.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
