"""Builders shared by the tests: temporary vaults, repositories and settings."""

from __future__ import annotations

import os
import subprocess
from datetime import datetime
from pathlib import Path

from nudge.config import (
    GitSettings,
    LLMSettings,
    ObsidianSettings,
    ProjectContextSettings,
    Settings,
)

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Ada Test",
    "GIT_AUTHOR_EMAIL": "ada@example.com",
    "GIT_COMMITTER_NAME": "Ada Test",
    "GIT_COMMITTER_EMAIL": "ada@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


def write_note(vault: Path, relative: str, text: str, modified: datetime | None = None) -> Path:
    path = vault / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if modified is not None:
        stamp = modified.timestamp()
        os.utime(path, (stamp, stamp))
    return path


def git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, **GIT_ENV},
    )
    return completed.stdout


def make_repo(path: Path, *, remote: Path | None = None) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    (path / "README.md").write_text("hello\n", encoding="utf-8")
    git(path, "add", ".")
    git(path, "commit", "-q", "-m", "Initial commit")
    if remote is not None:
        remote.parent.mkdir(parents=True, exist_ok=True)
        git(remote.parent, "init", "-q", "--bare", remote.name)
        git(path, "remote", "add", "origin", str(remote))
        git(path, "push", "-q", "-u", "origin", "main")
    return path


def settings(
    root: Path,
    *,
    vault: Path | None = None,
    git_roots: tuple[Path, ...] = (),
    project_context: Path | None = None,
    llm: LLMSettings | None = None,
) -> Settings:
    config_dir = root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        config_path=config_dir / "nudge.toml",
        data_dir=root / "data",
        obsidian=ObsidianSettings(vault=vault) if vault else None,
        git=GitSettings(roots=git_roots),
        project_context=ProjectContextSettings(path=project_context) if project_context else None,
        llm=llm or LLMSettings(),
    )
