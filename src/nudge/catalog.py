"""The sources nudge reads: which folders, how much of each, and whether a new one is acceptable.

The list lives in nudge's own database and is managed in the interface (docs/decisions/0013). The
sources of the configuration file are taken over once, when the database holds none.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from unicodedata import normalize

from nudge.config import (
    ConfigError,
    ObsidianSettings,
    ProjectContextSettings,
    Settings,
    holds,
    is_inner_path,
)
from nudge.domain import SourceEntry, SourceKind
from nudge.sources.git_repos import GitSource
from nudge.sources.obsidian import NoteFile, ObsidianSource, ScanTimeoutError
from nudge.sources.project_context import ProjectContextSource
from nudge.storage import Store

DEFAULT_EXCLUDES = ("node_modules", "venv", "__pycache__")
DEFAULT_FOLLOWUPS = "followups.md"
SCAN_TIMEOUT_S = 10.0
MANY_NOTES = 500
TREE_NOTES = 2000
"""With more notes than this only folders can be picked, to keep the tree usable."""
_EXAMPLES = 5
_NAME_LENGTH = 60


class SourceError(ValueError):
    """A source that cannot be saved; the message is shown to the user."""


@dataclass(frozen=True)
class ActiveSources:
    """The enabled sources, ready to read."""

    notes: list[tuple[SourceEntry, ObsidianSource]] = field(default_factory=list)
    contexts: list[tuple[SourceEntry, ProjectContextSource]] = field(default_factory=list)
    git: GitSource | None = None


@dataclass(frozen=True)
class SourcePreview:
    """What reading a source would mean, shown before it is saved."""

    entry: SourceEntry
    """The entry as it would be stored: path expanded, name filled in, vault recognised."""
    count: int
    """Notes, documents or repositories."""
    first_reading: int | None
    """How many notes the first reading covers; None when the folder was read before, and for
    the other kinds, which are always read whole."""
    examples: list[str]
    warnings: list[str]
    open_followups: int | None = None
    """Open lines of a project folder's follow-up list; None when it has no such file."""


@dataclass(frozen=True)
class FolderNode:
    path: str
    name: str
    is_note: bool = False
    children: tuple[FolderNode, ...] = ()


@dataclass(frozen=True)
class Subfolder:
    path: Path
    holds: tuple[SourceKind, ...] = ()
    """What the folder itself looks like: a vault, project documents or a repository."""


@dataclass(frozen=True)
class FolderListing:
    path: Path
    parent: Path | None
    folders: tuple[Subfolder, ...]
    readable: bool = True


def import_configured(settings: Settings, store: Store) -> None:
    """Take over the sources of the configuration file, once per database."""
    entries: list[SourceEntry] = []
    if settings.obsidian is not None:
        vault = settings.obsidian
        entries.append(
            SourceEntry(
                SourceKind.OBSIDIAN,
                vault.vault.name,
                vault.vault,
                is_vault=True,
                include=vault.include_folders,
                exclude=vault.exclude_folders,
                first_run_days=settings.first_run_days,
                primary=True,
            )
        )
    if settings.project_context is not None:
        context = settings.project_context
        entries.append(
            SourceEntry(
                SourceKind.CONTEXT,
                context.path.name,
                context.path,
                followups_file=context.followups_file,
                primary=True,
            )
        )
    entries += [SourceEntry(SourceKind.GIT, root.name, root) for root in settings.git.roots]
    if entries:
        store.import_sources(entries)


def active_sources(settings: Settings, store: Store) -> ActiveSources:
    import_configured(settings, store)
    entries = [entry for entry in store.sources() if entry.enabled]
    roots = tuple(entry.path for entry in entries if entry.kind is SourceKind.GIT)
    return ActiveSources(
        notes=[(e, _notes(settings, e)) for e in entries if e.kind is SourceKind.OBSIDIAN],
        contexts=[(e, _context(e)) for e in entries if e.kind is SourceKind.CONTEXT],
        git=GitSource(replace(settings.git, roots=roots)) if roots else None,
    )


def ensure_data_dir_outside(settings: Settings, store: Store) -> None:
    """The configuration file guards its own sources; this guards the stored ones."""
    for entry in store.sources():
        if holds(entry.path, settings.data_dir):
            raise ConfigError(
                f"data_dir {settings.data_dir} is inside the source {entry.path}; nudge never "
                "writes to the sources it reads."
            )


def tracking_cursor(entry: SourceEntry) -> str:
    """Name of the cursor that holds when the folder's checkboxes were last read."""
    return f"tracking:{entry.tag}"


def first_reading_start(entry: SourceEntry, now: datetime) -> datetime:
    """Notes changed after this are read the first time; the dawn of time reads every note."""
    if entry.first_run_days == 0:
        return datetime.min.replace(tzinfo=UTC)
    return now - timedelta(days=entry.first_run_days)


def is_available(settings: Settings, entry: SourceEntry) -> bool:
    """Whether the folder is there now; it may be moved or on a drive that is not mounted."""
    if entry.kind is SourceKind.CONTEXT:
        return _context(entry).available()
    return _is_folder(entry.path)


def check(
    settings: Settings, store: Store, draft: SourceEntry, now: datetime | None = None
) -> SourcePreview:
    """What ``draft`` would read. Raises :class:`SourceError` when it cannot be saved."""
    entry = _with_old_identity(store, _completed(draft))
    if holds(entry.path, settings.data_dir):
        raise SourceError(
            f"nudge'ın kendi veri klasörü ({settings.data_dir}) bu klasörün içinde. "
            "nudge okuduğu yere yazmaz; daha dar bir klasör seçin."
        )
    others = [other for other in store.sources() if other.id != entry.id]
    if any(other.kind is entry.kind and _same(other.path, entry.path) for other in others):
        raise SourceError("Bu klasör zaten ekli.")

    warnings = [
        f"'{other.name}' kaynağıyla iç içe. İki kaynağın da okuduğu dosyalardaki işler iki kez "
        "çıkabilir."
        for other in others
        if _overlap(entry, other)
    ]
    previous = next((other for other in store.sources() if other.id == entry.id), None)
    if previous is not None and not _same(previous.path, entry.path):
        warnings.append(
            "Klasör değişiyor. Eski klasördeki notlar burada yoksa onların açık işleri "
            "'bitmiş olabilir' olarak işaretlenir."
        )
    if entry.kind is SourceKind.OBSIDIAN:
        return _check_notes(settings, store, entry, warnings, now or datetime.now(UTC))
    if entry.kind is SourceKind.CONTEXT:
        return _check_context(entry, warnings)
    return _check_git(settings, entry, warnings)


def save(settings: Settings, store: Store, draft: SourceEntry) -> SourceEntry:
    return store.save_source(check(settings, store, draft).entry)


def browse(start: str = "") -> FolderListing:
    """The subfolders of ``start``, or of its nearest existing parent; the home folder when
    nothing is given. Hidden folders are left out, as they are when a source is read."""
    path = Path(start.strip()).expanduser() if start.strip() else Path.home()
    if not path.is_absolute():
        path = Path.home()
    path = Path(os.path.normpath(path))
    while not _is_folder(path) and path != path.parent:
        path = path.parent
    parent = path.parent if path != path.parent else None
    try:
        names = [e.name for e in os.scandir(path) if not e.name.startswith(".") and e.is_dir()]
    except OSError:
        return FolderListing(path, parent, (), readable=False)
    names.sort(key=str.casefold)
    return FolderListing(path, parent, tuple(_subfolder(path / name) for name in names))


def _subfolder(path: Path) -> Subfolder:
    marks = (
        (SourceKind.OBSIDIAN, (".obsidian",)),
        (SourceKind.CONTEXT, ("decisions", "work")),
        (SourceKind.GIT, (".git",)),
    )
    return Subfolder(
        path,
        tuple(kind for kind, names in marks if any(_exists(path / n) for n in names)),
    )


def _exists(path: Path) -> bool:
    """False, rather than an error, for a path inside a folder that may not be entered."""
    try:
        return path.exists()
    except OSError:
        return False


def _is_folder(path: Path) -> bool:
    return _exists(path) and path.is_dir()


def note_tree(path: Path, exclude: tuple[str, ...] = DEFAULT_EXCLUDES) -> tuple[FolderNode, ...]:
    """Folders and notes under ``path`` to pick from. Folders without a note are left out."""
    entry = _completed(SourceEntry(SourceKind.OBSIDIAN, "", path, exclude=exclude))
    files = _scan(ObsidianSource(_note_settings(entry), is_vault=entry.is_vault))
    with_notes = len(files) <= TREE_NOTES
    root: dict[str, dict[str, object]] = {}
    notes: set[str] = set()
    for file in files:
        parts = PurePosixPath(normalize("NFC", file.path)).parts
        level = root
        for part in parts[:-1]:
            level = level.setdefault(part, {})  # type: ignore[assignment]
        if with_notes:
            level.setdefault(parts[-1], {})
            notes.add("/".join(parts))
    return _nodes(root, "", notes)


def followup_lists(path: Path) -> dict[str, int]:
    """Files of a project folder that could be its follow-up list, with their number of open
    lines: those with an open checkbox, and ``followups.md`` even when everything in it is done.
    Files near the top come first, ``followups.md`` before all."""
    entry = _completed(SourceEntry(SourceKind.CONTEXT, "", path, exclude=DEFAULT_EXCLUDES))
    folder = ObsidianSource(_note_settings(entry))
    names = [
        file.path
        for file in _scan(folder)
        if file.readable and not PurePosixPath(file.path).name.startswith("_")
    ]
    names.sort(key=lambda name: (name != DEFAULT_FOLLOWUPS, name.count("/"), name.casefold()))
    names = names[:TREE_NOTES]
    # No note is newer than the last moment there is, so only the named ones are opened.
    never = datetime.max.replace(tzinfo=UTC)
    counts = {
        note.path: sum(not box.checked for box in note.tasks)
        for note in folder.tasks(never, also=set(names))
    }
    return {
        n: counts[n] for n in names if counts.get(n) or (n in counts and n == DEFAULT_FOLLOWUPS)
    }


def outermost(paths: Iterable[str]) -> tuple[str, ...]:
    """Without the paths that lie inside another one: a chosen folder covers what is under it."""
    unique = sorted({normalize("NFC", path) for path in paths})
    return tuple(
        path
        for path in unique
        if not any(PurePosixPath(path).is_relative_to(o) for o in unique if o != path)
    )


def _nodes(
    level: dict[str, dict[str, object]], prefix: str, notes: set[str]
) -> tuple[FolderNode, ...]:
    nodes = []
    for name in level:
        path = prefix + name
        children = _nodes(level[name], path + "/", notes)  # type: ignore[arg-type]
        nodes.append(FolderNode(path, name, path in notes, children))
    return tuple(sorted(nodes, key=lambda node: (node.is_note, node.name.casefold())))


def _completed(draft: SourceEntry) -> SourceEntry:
    path = draft.path.expanduser()
    if not path.is_absolute():
        raise SourceError("Klasörün tam yolunu yazın, örneğin /home/ada/notlar ya da ~/notlar.")
    if not _is_folder(path):
        raise SourceError(f"Klasör bulunamadı ya da açılamıyor: {path}")
    if draft.first_run_days < 0:
        raise SourceError("İlk okuma süresi eksi olamaz.")
    for inner in draft.include:
        if not is_inner_path(inner):
            raise SourceError(f"'{inner}' bu klasörün içinde bir yol değil.")
    if (
        draft.kind is SourceKind.CONTEXT
        and draft.followups_file
        and not is_inner_path(draft.followups_file)
    ):
        raise SourceError("Takip listesi, klasörün içindeki bir dosya olmalı.")
    name = " ".join(draft.name.split())[:_NAME_LENGTH] or path.name or str(path)
    return replace(
        draft,
        path=path,
        name=name,
        include=outermost(draft.include),
        is_vault=draft.kind is SourceKind.OBSIDIAN
        and (draft.primary or (path / ".obsidian").is_dir()),
    )


def _with_old_identity(store: Store, entry: SourceEntry) -> SourceEntry:
    """A folder that was removed before gets its id back, so its items are followed again instead
    of being added twice."""
    if entry.id == 0:
        for old in store.sources(removed=True):
            if old.kind is entry.kind and _same(old.path, entry.path):
                return replace(entry, id=old.id, primary=old.primary)
    return entry


def _check_notes(
    settings: Settings, store: Store, entry: SourceEntry, warnings: list[str], now: datetime
) -> SourcePreview:
    files = _scan(_notes(settings, entry))
    readable = [file for file in files if file.readable]
    if not readable:
        kinds = ".md" if entry.is_vault else ".md ya da .txt"
        raise SourceError(f"Seçilen yerde okunabilecek {kinds} dosyası yok.")
    if len(files) > len(readable):
        warnings.append(f"{len(files) - len(readable)} dosya 2 MB'tan büyük olduğu için okunmaz.")
    if len(readable) > MANY_NOTES:
        warnings.append(
            "Çok sayıda dosya seçili. Not olmayan klasörleri dışarıda bırakmak için "
            "'Yalnızca seçtiklerim'i kullanabilirsiniz."
        )
    start = first_reading_start(entry, now)
    known = store.get_cursor(tracking_cursor(entry)) is not None
    first = sum(file.modified > start for file in readable)
    newest = sorted(readable, key=lambda file: file.modified, reverse=True)
    return SourcePreview(
        entry,
        len(readable),
        None if known else first,
        [file.path for file in newest[:_EXAMPLES]],
        warnings,
    )


def _check_context(entry: SourceEntry, warnings: list[str]) -> SourcePreview:
    context = _context(entry)
    if not context.available():
        raise SourceError(
            "Bu klasörde decisions/ ya da work/ klasörü yok. İçindeki dosyaların okunması için "
            "'Not klasörü' olarak ekleyebilirsiniz."
        )
    documents = [document.meta["path"] for document in context.documents(None)]
    try:
        boxes = context.followups()
    except OSError as exc:
        raise SourceError("Takip listesi açılamıyor. Dosyanın okuma iznini denetleyin.") from exc
    return SourcePreview(
        entry,
        len(documents),
        None,
        documents[:_EXAMPLES],
        warnings,
        None if boxes is None else sum(not box.checked for box in boxes),
    )


def _check_git(settings: Settings, entry: SourceEntry, warnings: list[str]) -> SourcePreview:
    git = GitSource(replace(settings.git, roots=(entry.path,)))
    names = [git.display_name(repo) for repo in git.repositories()]
    if not names:
        raise SourceError(
            f"Bu klasörde ve altındaki {settings.git.max_depth} düzeyde git reposu bulunamadı."
        )
    return SourcePreview(entry, len(names), None, names[:_EXAMPLES], warnings)


def _scan(source: ObsidianSource) -> list[NoteFile]:
    try:
        return list(source.files(SCAN_TIMEOUT_S))
    except ScanTimeoutError as exc:
        raise SourceError(
            "Bu klasör taranamayacak kadar geniş. Notlarınızın durduğu daha dar bir klasör seçin."
        ) from exc


def _notes(settings: Settings, entry: SourceEntry) -> ObsidianSource:
    limit = settings.obsidian.max_note_chars if settings.obsidian else None
    note_settings = _note_settings(entry)
    if limit is not None:
        note_settings = replace(note_settings, max_note_chars=limit)
    return ObsidianSource(note_settings, tag=entry.tag, is_vault=entry.is_vault)


def _note_settings(entry: SourceEntry) -> ObsidianSettings:
    return ObsidianSettings(entry.path, entry.include, entry.exclude)


def _context(entry: SourceEntry) -> ProjectContextSource:
    return ProjectContextSource(
        ProjectContextSettings(entry.path, entry.followups_file), tag=entry.tag
    )


def _same(first: Path, second: Path) -> bool:
    return first.expanduser().resolve() == second.expanduser().resolve()


def _overlap(first: SourceEntry, second: SourceEntry) -> bool:
    """Whether both read text from the same place; repositories are not read as text."""
    if SourceKind.GIT in (first.kind, second.kind):
        return False
    return any(
        holds(one, other) or holds(other, one)
        for one in _read_paths(first)
        for other in _read_paths(second)
    )


def _read_paths(entry: SourceEntry) -> list[Path]:
    return [entry.path / inner for inner in entry.include] or [entry.path]
