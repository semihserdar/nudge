"""A folder of project documents, read as structured records.

Layout this module expects; the folder itself may have any name:

* ``decisions/NNNN-short-name.md``: one decision per file, with ``id`` and ``status`` frontmatter.
* ``decisions/README.md``: the index, a Markdown table whose first column links ``[NNNN](file)``.
* ``work/**/*.md``: one work file per change, with ``## Kararlar`` (decisions taken during the
  work), ``## Rapor`` and ``## Kalıcı bilgi`` holding a ``**Karar kaydı:**`` line.
* ``features/**/*.md``: what each feature does; read as text only.
* the follow-up list: deferred findings as ``- [ ]`` lines. It may not exist yet.

Files whose name starts with ``_`` are templates and README files are indexes; neither is a record.
Hidden files, files over the size limit and links that lead out of the folder are not read.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from nudge.config import ProjectContextSettings
from nudge.domain import Evidence, SourceKind
from nudge.redact import redact
from nudge.sources.markdown import Checkbox, checkboxes, frontmatter, section
from nudge.sources.text import MAX_NOTE_BYTES, inside, read_text

REF_PREFIX = "context:"
DECISIONS_DIR = "decisions"
DECISION_INDEX = f"{DECISIONS_DIR}/README.md"
WORK_DIR = "work"
FEATURES_DIR = "features"

_DECISION_FILE = re.compile(r"^(?P<number>\d{4})-.+\.md$")
_INDEX_LINK = re.compile(r"\[(?P<number>\d{4})\]\((?P<target>[^)\s]+)\)")
_STATUS_HEADERS = {"durum", "status"}
_PLACEHOLDER = re.compile(r"^<.*>$", re.S)
_RECORD_LINE = re.compile(r"^[-*][ \t]+\*\*Karar kaydı:\*\*(?P<value>.*)$", re.M)


@dataclass(frozen=True)
class DecisionFile:
    path: str
    number: str
    front: dict[str, str]


@dataclass(frozen=True)
class IndexRow:
    number: str
    target: str
    status: str


@dataclass(frozen=True)
class WorkFile:
    path: str
    title: str
    status: str
    decisions: tuple[str, ...]
    has_report: bool
    decision_record: str
    """What ``**Karar kaydı:**`` says; empty while the question has not been answered."""


class ProjectContextSource:
    kind = SourceKind.CONTEXT

    def __init__(
        self, settings: ProjectContextSettings, *, tag: str = SourceKind.CONTEXT.value
    ) -> None:
        self._tag = tag
        self._root = settings.path.expanduser().resolve()
        self._followups = settings.followups_file

    @property
    def root(self) -> Path:
        return self._root

    def available(self) -> bool:
        return (self._root / DECISIONS_DIR).is_dir() or (self._root / WORK_DIR).is_dir()

    def documents(self, since: datetime | None) -> list[Evidence]:
        """Decisions, feature and work files and the follow-up list as evidence, whole.

        ``None`` returns every document, otherwise those modified after ``since``.
        """
        found = []
        for path in self._documents():
            try:
                modified = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
                if since is not None and modified <= since:
                    continue
                text = self._text(path)
            except OSError:  # one locked file must not stop a run
                continue
            relative = self._relative(path)
            found.append(
                Evidence(
                    source=self.kind,
                    ref=f"{self._tag}:{relative}",
                    title=relative.removesuffix(".md"),
                    text=text,
                    timestamp=modified,
                    meta={"path": relative},
                )
            )
        return found

    def _documents(self) -> Iterator[Path]:
        for folder in (DECISIONS_DIR, FEATURES_DIR, WORK_DIR):
            yield from self._records(folder)
        followups = self._followups_path()
        if followups is not None:
            yield followups

    def _records(self, folder: str) -> Iterator[Path]:
        for path in sorted((self._root / folder).rglob("*.md")):
            hidden = any(part.startswith(".") for part in path.relative_to(self._root).parts)
            if hidden or path.name.startswith("_") or path.name == "README.md":
                continue
            if self._is_document(path):
                yield path

    def _is_document(self, path: Path) -> bool:
        return path.is_file() and inside(path, self._root) and path.stat().st_size <= MAX_NOTE_BYTES

    def decision_files(self) -> list[DecisionFile]:
        folder = self._root / DECISIONS_DIR
        if not folder.is_dir():
            return []
        files = []
        for path in sorted(folder.glob("*.md")):
            match = _DECISION_FILE.match(path.name)
            if match and self._is_document(path):
                files.append(
                    DecisionFile(
                        self._relative(path), match.group("number"), frontmatter(self._text(path))
                    )
                )
        return files

    def decision_index(self) -> list[IndexRow] | None:
        """Rows of the decision index, or None when the index file does not exist."""
        path = self._root / DECISION_INDEX
        if not path.is_file():
            return None
        return parse_decision_index(self._text(path))

    def work_files(self) -> list[WorkFile]:
        return [
            parse_work_file(self._relative(path), self._text(path))
            for path in self._records(WORK_DIR)
        ]

    def followups(self) -> list[Checkbox] | None:
        """Checkboxes of the follow-up list, or None when the file does not exist yet."""
        path = self._followups_path()
        return None if path is None else checkboxes(self._text(path))

    def _followups_path(self) -> Path | None:
        path = (self._root / self._followups).resolve()
        return path if path.is_relative_to(self._root) and path.is_file() else None

    @property
    def followups_ref(self) -> str:
        """Without the source's number, like every ref the context checks work with."""
        return REF_PREFIX + Path(self._followups).as_posix()

    def _relative(self, path: Path) -> str:
        return path.relative_to(self._root).as_posix()

    @staticmethod
    def _text(path: Path) -> str:
        return redact(read_text(path))


def parse_decision_index(markdown: str) -> list[IndexRow]:
    """Rows of every table whose first cell links a four-digit decision number. The status comes
    from the column headed "Durum" or "Status"; a table without one gives an empty status."""
    rows: list[IndexRow] = []
    status_column: int | None = None
    for line in markdown.splitlines():
        if not line.lstrip().startswith("|"):
            status_column = None
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        link = _INDEX_LINK.search(cells[0]) if cells else None
        if link is None:
            headers = [cell.casefold() for cell in cells]
            if status_column is None and _STATUS_HEADERS & set(headers):
                status_column = next(i for i, h in enumerate(headers) if h in _STATUS_HEADERS)
            continue
        # A row may be written with fewer cells than its header.
        has_status = status_column is not None and status_column < len(cells)
        status = cells[status_column] if status_column is not None and has_status else ""
        rows.append(IndexRow(link.group("number"), link.group("target"), status.strip("`")))
    return rows


def parse_work_file(path: str, markdown: str) -> WorkFile:
    front = frontmatter(markdown)
    record = _RECORD_LINE.search(section(markdown, "Kalıcı bilgi"))
    record_value = record.group("value").strip() if record else ""
    report = section(markdown, "Rapor")
    return WorkFile(
        path=path,
        title=front.get("title", "") or Path(path).stem,
        status=front.get("status", ""),
        decisions=tuple(_bullets(section(markdown, "Kararlar"))),
        has_report=bool(report) and not _is_placeholder(report),
        decision_record="" if _is_placeholder(record_value) else record_value,
    )


def _bullets(body: str) -> list[str]:
    """Top-level list entries; indented lines continue the entry above them."""
    entries: list[str] = []
    for line in body.splitlines():
        if line.startswith(("- ", "* ")):
            entries.append(line[2:].strip())
        elif entries and line.startswith((" ", "\t")) and line.strip():
            entries[-1] += " " + line.strip()
    return [entry for entry in entries if not _is_placeholder(entry)]


def _is_placeholder(text: str) -> bool:
    """Template text such as ``<kararın özeti>`` or an HTML comment counts as not written."""
    stripped = text.strip()
    return not stripped or bool(_PLACEHOLDER.match(stripped)) or stripped.startswith("<!--")
