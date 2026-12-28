"""Git repositories: work left uncommitted, unpushed or stashed, and commit history.

nudge only reads repositories (docs/decisions/0009). This module enforces it rather than relying on
callers:

* Only the subcommands in ``_READ_ONLY_COMMANDS`` run; anything else raises :class:`GitError`.
* ``--no-optional-locks`` stops ``git status`` from refreshing the index.
* Configuration cannot make git run a program: ``core.fsmonitor`` and ``core.hooksPath`` are
  overridden on the command line, which wins over every config file, and ``show`` runs without
  external diff or textconv drivers. Other user settings (a global excludes file, for one) still
  apply, so the status matches what the user sees.
"""

from __future__ import annotations

import os
import subprocess
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from nudge.config import GitSettings
from nudge.redact import redact

_SKIPPED_DIRS = {"node_modules", ".venv", "venv", "target", "build", "dist", "__pycache__"}
_FIELD = "\x1f"

_READ_ONLY_COMMANDS: frozenset[tuple[str, ...]] = frozenset(
    {("status",), ("log",), ("stash", "list"), ("remote",), ("rev-parse",), ("show",)}
)
_SAFETY_OPTIONS = (
    "--no-optional-locks",
    "-c",
    "core.fsmonitor=false",
    "-c",
    f"core.hooksPath={os.devnull}",
    "-c",
    "core.quotePath=false",
)


class GitError(RuntimeError):
    pass


@dataclass(frozen=True)
class Stash:
    ref: str
    age: str
    subject: str


@dataclass(frozen=True)
class RepoStatus:
    path: Path
    name: str
    branch: str
    has_remote: bool
    changed_files: tuple[str, ...]
    unpushed: tuple[str, ...]
    stashes: tuple[Stash, ...]
    last_commit: datetime | None

    @property
    def needs_attention(self) -> bool:
        return bool(self.changed_files or self.unpushed or self.stashes)


@dataclass(frozen=True)
class Commit:
    repo: str
    sha: str
    author: str
    date: datetime
    subject: str


class GitSource:
    def __init__(self, settings: GitSettings) -> None:
        self._settings = settings
        self._names: dict[Path, str] = {}

    def repositories(self) -> list[Path]:
        """Every repository under the configured roots, sorted by path."""
        found: set[Path] = set()
        for root in self._settings.roots:
            found.update(_find_repos(root.expanduser(), self._settings.max_depth))
        repos = sorted(found)
        self._names = self._unique_names(repos)
        return repos

    def status(self, repo: Path) -> RepoStatus:
        changed = self._lines(repo, "status", "--porcelain")
        has_remote = bool(self._lines(repo, "remote"))
        # Without a remote nothing can be pushed; every commit would otherwise count as unpushed.
        unpushed = (
            self._lines(repo, "log", "--branches", "--not", "--remotes", "--format=%h %s")
            if has_remote
            else []
        )
        stash_lines = self._lines(repo, "stash", "list", f"--format=%gd{_FIELD}%cr{_FIELD}%gs")
        last = self._lines(repo, "log", "-1", "--format=%cI")
        return RepoStatus(
            path=repo,
            name=self.display_name(repo),
            branch=self._branch(repo),
            has_remote=has_remote,
            changed_files=tuple(line[3:] for line in changed),
            unpushed=tuple(unpushed),
            stashes=tuple(Stash(*line.split(_FIELD, 2)) for line in stash_lines),
            last_commit=datetime.fromisoformat(last[0]) if last else None,
        )

    def statuses(self) -> list[RepoStatus]:
        return [self.status(repo) for repo in self.repositories()]

    def commits(self, repo: Path, since: datetime, until: datetime | None = None) -> list[Commit]:
        """Commits of every author on local and remote-tracking branches, merges excluded."""
        args = [
            "log",
            "--branches",
            "--remotes",
            "--no-merges",
            f"--since={since.isoformat()}",
            f"--format=%H{_FIELD}%an{_FIELD}%aI{_FIELD}%s",
        ]
        if until is not None:
            args.append(f"--until={until.isoformat()}")
        name = self.display_name(repo)
        commits = []
        for line in self._lines(repo, *args):
            sha, author, date, subject = line.split(_FIELD, 3)
            commits.append(Commit(name, sha, author, datetime.fromisoformat(date), redact(subject)))
        return commits

    def show(self, repo: Path, sha: str, max_chars: int = 8000) -> str:
        """A commit's message and diff stat, plus the start of its patch."""
        if not all(char in "0123456789abcdef" for char in sha.lower()) or len(sha) < 7:
            raise GitError(f"Not a commit hash: {sha}")
        output = self._run(
            repo,
            "show",
            "--no-ext-diff",
            "--no-textconv",
            "--stat",
            "--patch",
            "--format=%H%n%an%n%aI%n%n%B",
            sha,
        )
        return redact(output)[:max_chars]

    def _branch(self, repo: Path) -> str:
        lines = self._lines(repo, "rev-parse", "--abbrev-ref", "HEAD")
        return lines[0] if lines else "?"

    def display_name(self, repo: Path) -> str:
        return self._names.get(repo) or self._name_in_root(repo)

    def _unique_names(self, repos: list[Path]) -> dict[Path, str]:
        """Two roots may each hold an "api"; those are shown by their full path."""
        names = {repo: self._name_in_root(repo) for repo in repos}
        repeated = {name for name, count in Counter(names.values()).items() if count > 1}
        return {repo: str(repo) if name in repeated else name for repo, name in names.items()}

    def _name_in_root(self, repo: Path) -> str:
        for root in self._settings.roots:
            root = root.expanduser()
            if repo.is_relative_to(root):
                return repo.name if repo == root else repo.relative_to(root).as_posix()
        return repo.name

    def _lines(self, repo: Path, *args: str) -> list[str]:
        return [line for line in self._run(repo, *args).splitlines() if line.strip()]

    def _run(self, repo: Path, *args: str) -> str:
        ensure_read_only(args)
        env = {
            **os.environ,
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_TERMINAL_PROMPT": "0",
            "LC_ALL": "C",
        }
        try:
            completed = subprocess.run(
                ["git", *_SAFETY_OPTIONS, "-C", str(repo), *args],
                capture_output=True,
                text=True,
                timeout=self._settings.command_timeout_s,
                env=env,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise GitError(f"git {args[0]} timed out in {repo}") from exc
        if completed.returncode != 0:
            # An empty repository has no HEAD; that is a state, not a failure.
            if "does not have any commits" in completed.stderr or "unknown revision" in (
                completed.stderr
            ):
                return ""
            raise GitError(f"git {args[0]} failed in {repo}: {completed.stderr.strip()}")
        return completed.stdout


def ensure_read_only(args: tuple[str, ...]) -> None:
    """Refuse a git command that is not on the read-only list, or that writes a file."""
    allowed = any(args[: len(command)] == command for command in _READ_ONLY_COMMANDS)
    if args[:1] == ("remote",) and len(args) > 1:
        allowed = False
    if not allowed or any(arg.startswith("--output") for arg in args):
        raise GitError(f"Refused git command: git {' '.join(args)}")


def _find_repos(root: Path, max_depth: int) -> Iterator[Path]:
    try:
        if not root.is_dir():
            return
        is_repo = (root / ".git").exists()
        children = [] if is_repo else sorted(child for child in root.iterdir() if child.is_dir())
    except OSError:  # a folder nudge may not enter, such as the data of a container
        return
    if is_repo:
        yield root
        return
    if max_depth <= 0:
        return
    for child in children:
        if not child.name.startswith(".") and child.name not in _SKIPPED_DIRS:
            yield from _find_repos(child, max_depth - 1)
