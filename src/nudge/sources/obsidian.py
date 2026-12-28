"""A folder of notes, an Obsidian vault or any other: notes changed since a point in time, and
their open checkboxes.

A vault holds ``.md`` notes, which open in the Obsidian app. Any other folder is read for ``.txt``
files too, whichever editor wrote them.
"""

from __future__ import annotations

import os
import time
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from unicodedata import normalize
from urllib.parse import quote

from nudge.config import ObsidianSettings
from nudge.domain import Evidence, SourceKind
from nudge.redact import redact
from nudge.sources.markdown import Checkbox, checkboxes
from nudge.sources.text import MAX_NOTE_BYTES, inside, read_text

_VAULT_SUFFIXES = frozenset({".md"})
_PLAIN_SUFFIXES = frozenset({".md", ".txt"})


class ScanTimeoutError(RuntimeError):
    pass


@dataclass(frozen=True)
class NoteTasks:
    """The checkboxes of one note, read from its whole text rather than the truncated evidence."""

    path: str
    tasks: tuple[Checkbox, ...]
    readable: bool = True
    """False when the file could not be opened; ``tasks`` then says nothing about the note."""


@dataclass(frozen=True)
class NoteFile:
    path: str
    modified: datetime
    readable: bool
    """False for a file too large to be a note."""


class ObsidianSource:
    kind = SourceKind.OBSIDIAN

    def __init__(
        self,
        settings: ObsidianSettings,
        *,
        tag: str = SourceKind.OBSIDIAN.value,
        is_vault: bool = True,
    ) -> None:
        """``tag`` starts the refs of this folder's notes and tells several folders apart."""
        self._settings = settings
        self._tag = tag
        self._is_vault = is_vault
        self._suffixes = _VAULT_SUFFIXES if is_vault else _PLAIN_SUFFIXES
        self._vault = settings.vault.expanduser().resolve()
        self._include = [_name_parts(PurePosixPath(entry)) for entry in settings.include_folders]

    @property
    def vault(self) -> Path:
        return self._vault

    def available(self) -> bool:
        return self._vault.is_dir()

    def collect(self, since: datetime) -> list[Evidence]:
        """Notes modified after ``since``, newest first."""
        evidence = []
        for path, modified in self._notes():
            text = self._text(path) if modified > since else None
            if text is not None:
                evidence.append(self._to_evidence(path, modified, text))
        return sorted(evidence, key=lambda item: item.timestamp, reverse=True)

    def tasks(self, since: datetime, also: Collection[str] = ()) -> list[NoteTasks]:
        """Checkboxes of every note modified after ``since`` and of the notes named in ``also``.
        Notes without boxes are included, so a caller can tell that a box was removed."""
        found = []
        for path, modified in self._notes():
            relative = path.relative_to(self._vault).as_posix()
            if modified <= since and relative not in also:
                continue
            text = self._text(path)
            if text is not None:
                found.append(NoteTasks(relative, tuple(checkboxes(text))))
            elif modified > since:
                found.append(NoteTasks(relative, (), readable=False))
        return found

    def files(self, timeout_s: float | None = None) -> Iterator[NoteFile]:
        """The notes the settings allow, without opening them. Raises :class:`ScanTimeoutError`
        when the folder is too large to walk in the given time."""
        for path, status in self._walk(timeout_s):
            yield NoteFile(
                path.relative_to(self._vault).as_posix(),
                datetime.fromtimestamp(status.st_mtime, tz=UTC),
                status.st_size <= MAX_NOTE_BYTES,
            )

    def has_note(self, relative_path: str) -> bool:
        path = (self._vault / relative_path).resolve()
        return path.is_relative_to(self._vault) and path.is_file()

    def in_scope(self, relative_path: str) -> bool:
        """Whether the settings allow this note to be read; the note need not exist."""
        relative = PurePosixPath(relative_path)
        return not self._excluded(relative) and self._included(relative)

    def _notes(self) -> Iterator[tuple[Path, datetime]]:
        for path, status in self._walk():
            if status.st_size <= MAX_NOTE_BYTES:
                yield path, datetime.fromtimestamp(status.st_mtime, tz=UTC)

    def _walk(self, timeout_s: float | None = None) -> Iterator[tuple[Path, os.stat_result]]:
        deadline = None if timeout_s is None else time.monotonic() + timeout_s
        for directory, folders, names in os.walk(self._vault):
            if deadline is not None and time.monotonic() > deadline:
                raise ScanTimeoutError(str(self._vault))
            here = Path(directory)
            relative = PurePosixPath(here.relative_to(self._vault).as_posix())
            # Folders that cannot hold an allowed note are not entered at all.
            folders[:] = sorted(f for f in folders if self._may_hold_notes(relative / f))
            for name in sorted(names):
                path = here / name
                if not self._is_note(path) or not self.in_scope((relative / name).as_posix()):
                    continue
                try:
                    if inside(path, self._vault):
                        yield path, path.stat()
                except OSError:  # a broken link, or a file removed during the walk
                    continue

    def _is_note(self, path: Path) -> bool:
        return path.suffix.lower() in self._suffixes

    def _may_hold_notes(self, folder: PurePosixPath) -> bool:
        name = folder.name
        if name.startswith(".") or name in self._settings.exclude_folders:
            return False
        parts = _name_parts(folder)
        return not self._include or any(
            parts[: len(allowed)] == allowed or allowed[: len(parts)] == parts
            for allowed in self._include
        )

    def _excluded(self, relative: PurePosixPath) -> bool:
        return any(part.startswith(".") for part in relative.parts) or any(
            part in self._settings.exclude_folders for part in relative.parts[:-1]
        )

    def _included(self, relative: PurePosixPath) -> bool:
        parts = _name_parts(relative)
        return not self._include or any(
            parts[: len(allowed)] == allowed for allowed in self._include
        )

    @staticmethod
    def _text(path: Path) -> str | None:
        """None when the file cannot be opened: one locked file must not stop a scan."""
        try:
            return redact(read_text(path))
        except OSError:
            return None

    def _to_evidence(self, path: Path, modified: datetime, text: str) -> Evidence:
        relative = path.relative_to(self._vault).as_posix()
        limit = self._settings.max_note_chars
        if len(text) > limit:
            text = text[:limit] + f"\n…[note truncated, {len(text) - limit} characters omitted]"
        tasks = open_tasks(text)
        return Evidence(
            source=SourceKind.OBSIDIAN,
            ref=f"{self._tag}:{relative}",
            title=relative.removesuffix(".md"),
            text=text,
            timestamp=modified,
            url=obsidian_url(self._vault.name, relative) if self._is_vault else None,
            meta={"path": relative, "open_tasks": str(len(tasks))},
        )


def open_tasks(markdown: str) -> list[str]:
    """Text of every unchecked ``- [ ]`` checkbox."""
    return [box.text for box in checkboxes(markdown) if not box.checked]


def obsidian_url(vault_name: str, relative_path: str) -> str:
    """An ``obsidian://`` link that opens the note in the Obsidian app."""
    note = relative_path.removesuffix(".md")
    return f"obsidian://open?vault={quote(vault_name)}&file={quote(note)}"


def _name_parts(path: PurePosixPath) -> tuple[str, ...]:
    """Path parts in one Unicode form: "ç" may be stored as one character or as two."""
    return tuple(normalize("NFC", part) for part in path.parts)
