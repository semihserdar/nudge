"""The sources section of the settings page: list, add, edit, switch off and remove."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any

from nicegui import run, ui

from nudge.app import Nudge
from nudge.catalog import (
    DEFAULT_EXCLUDES,
    DEFAULT_FOLLOWUPS,
    FolderListing,
    FolderNode,
    SourceError,
    SourcePreview,
    Subfolder,
    outermost,
)
from nudge.domain import SourceEntry, SourceKind
from nudge.ui.layout import TOGGLE_PROPS, badge, box, button, dialog, empty_state, heading

KIND_TEXTS = {
    SourceKind.OBSIDIAN: (
        "Not klasörü",
        "blue",
        "İçindeki .md ve .txt notları okunur; Obsidian vault'u da olabilir.",
    ),
    SourceKind.CONTEXT: (
        "Proje belgeleri",
        "teal",
        "decisions/ ve work/ klasörleri olan bir proje belgeleri klasörü.",
    ),
    SourceKind.GIT: (
        "Git",
        "amber",
        "Bir repo ya da repoların durduğu klasör.",
    ),
}
_COUNT_UNITS = {
    SourceKind.OBSIDIAN: "not",
    SourceKind.CONTEXT: "belge",
    SourceKind.GIT: "repo",
}
_FIRST_READING = {1: "Son 1 gün", 7: "Son 7 gün", 30: "Son 30 gün", 0: "Bütün notlar"}
_NEW_FOLDER_DAYS = 7
_NO_LIST = "Takip listesi yok"
_WHOLE = "Klasörün tamamı"
_CHOSEN = "Yalnızca seçtiklerim"


def source_section(nudge: Nudge) -> None:
    @ui.refreshable
    def rows() -> None:
        entries = nudge.sources()
        if not entries:
            empty_state(
                "create_new_folder",
                "Henüz kaynak yok. Notlarınızın ya da repolarınızın durduğu klasörü ekleyin.",
            )
            return
        with box("n-card n-list"):
            for entry in entries:
                _row(nudge, entry, rows.refresh)

    with box("n-toolbar"):
        with box("n-item-main"):
            heading("Kaynaklar")
            ui.label("nudge yalnızca buradaki klasörleri okur ve hiçbirine yazmaz.").classes(
                "n-soft"
            )
        button(
            "Kaynak ekle", "add", lambda: SourceDialog(nudge, None, rows.refresh), "primary"
        ).props("data-shortcut=k")
    rows()


def _row(nudge: Nudge, entry: SourceEntry, refresh: Callable[[], Any]) -> None:
    label, colour, _ = KIND_TEXTS[entry.kind]

    def switch(enabled: bool) -> None:
        nudge.set_source_enabled(entry, enabled)
        ui.notify(f"'{entry.name}' {'açıldı' if enabled else 'kapatıldı'}")
        refresh()

    with box("n-item n-source"):
        with box("n-item-main"):
            with box("n-meta"):
                badge(label, colour)
                if entry.is_vault:
                    badge("Obsidian")
                if not entry.enabled:
                    badge("Kapalı")
                elif not nudge.source_available(entry):
                    badge("Klasör bulunamadı", "rose")
            ui.label(entry.name).classes("n-item-title")
            ui.label(str(entry.path)).classes("n-mono n-soft")
            if entry.kind is SourceKind.OBSIDIAN:
                scope = ", ".join(entry.include) or "Klasörün tamamı"
                ui.label(f"Okunan: {scope}").classes("n-faint")
        with box("n-source-actions"):
            ui.switch(value=entry.enabled, on_change=lambda e: switch(e.value)).props(
                f'aria-label="{_attribute(entry.name)} okunsun"'
            ).tooltip("Kapalı kaynak okunmaz; bulunmuş işleri durur")
            button("Düzenle", "edit", lambda: SourceDialog(nudge, entry, refresh), "small")
            button("Çıkar", "delete", lambda: _confirm_removal(nudge, entry, refresh), "small")


def _confirm_removal(nudge: Nudge, entry: SourceEntry, refresh: Callable[[], Any]) -> None:
    def remove() -> None:
        nudge.remove_source(entry)
        window.close()
        ui.notify(f"'{entry.name}' çıkarıldı")
        refresh()

    with dialog() as window:
        heading(f"'{entry.name}' çıkarılsın mı?")
        ui.label(
            "nudge bu klasörü artık okumaz. Dosyalarınıza dokunulmaz, bulunmuş işler listede kalır."
        ).classes("n-soft")
        with box("n-dialog-actions"):
            button("Vazgeç", "close", window.close).props("autofocus")
            button("Çıkar", "delete", remove, "primary")
    window.open()


class SourceDialog:
    """Adds or edits one source. Saving is offered only for what was checked: any change to the
    form hides the save button until the folder is checked again."""

    def __init__(
        self, nudge: Nudge, entry: SourceEntry | None, on_saved: Callable[[], Any]
    ) -> None:
        self._nudge = nudge
        self._entry = entry
        self._on_saved = on_saved
        self._checked: SourceEntry | None = None
        self._ticked: list[str] = list(entry.include) if entry else []
        self._tree_of: str | None = None
        self._lists_of: str | None = None
        start = entry or SourceEntry(
            SourceKind.OBSIDIAN,
            "",
            Path(),
            exclude=DEFAULT_EXCLUDES,
            first_run_days=_NEW_FOLDER_DAYS,
            followups_file="",
        )
        self._start = start

        with dialog() as self._dialog:
            heading("Kaynağı düzenle" if entry else "Kaynak ekle")
            self._kind = ui.toggle(
                {kind: texts[0] for kind, texts in KIND_TEXTS.items()},
                value=start.kind,
                on_change=self._kind_changed,
            ).props(TOGGLE_PROPS)
            self._kind.classes("n-toggle")
            self._kind.visible = entry is None
            self._kind_hint = ui.label().classes("n-faint")
            with box("n-path"):
                self._path = self._input(
                    "Klasör yolu", str(entry.path) if entry else "", "Gözat'la seçin ya da yazın"
                )
                button("Gözat", "folder_open", self._browse).props("autofocus")
            self._name = self._input("Ad", start.name, "Boş bırakılırsa klasörün adı kullanılır")
            with box("n-form") as self._note_options:
                self._first_reading()
                self._scope = ui.toggle(
                    [_WHOLE, _CHOSEN],
                    value=_CHOSEN if start.include else _WHOLE,
                    on_change=self._scope_changed,
                ).props(TOGGLE_PROPS)
                self._scope.classes("n-toggle")
                self._tree_box = box("n-tree")
            self._followups = (
                ui.select(
                    {start.followups_file: start.followups_file or _NO_LIST},
                    value=start.followups_file,
                    label="Takip listesi",
                    on_change=self._changed,
                )
                .props("outlined dense")
                .classes("n-input")
            )
            self._followups.props["hint"] = (
                "Sonraya bırakılan işlerin - [ ] satırlarıyla tutulduğu dosya"
            )
            self._result = box("n-check")
            with box("n-dialog-actions"):
                button("Vazgeç", "close", self._dialog.close)
                self._check_button = button("Kontrol et", "search", self._check, "primary")
                self._save_button = button("Kaydet", "done", self._save, "primary")
        self._show_kind()
        self._changed()
        self._dialog.open()
        self._path.on("blur", self._load_lists)
        if start.include:
            ui.timer(0, self._load_tree, once=True)
        if entry and entry.kind is SourceKind.CONTEXT:
            ui.timer(0, self._load_lists, once=True)

    def _input(self, label: str, value: str, hint: str) -> ui.input:
        field = ui.input(label, value=value, on_change=self._changed).props("outlined dense")
        field.props["hint"] = hint
        field.on("keydown.enter", self._check)
        return field.classes("n-input")

    def _first_reading(self) -> None:
        days = self._start.first_run_days
        options = {**_FIRST_READING}
        options.setdefault(days, f"Son {days} gün")
        self._days = (
            ui.select(options, value=days, label="İlk okumada", on_change=self._changed)
            .props("outlined dense")
            .classes("n-input")
        )

    def _browse(self) -> None:
        FolderPicker(self._nudge, self._path.value, self._picked)

    async def _picked(self, path: Path) -> None:
        if str(path) != self._path.value.strip():
            self._ticked = []  # they were picked in the other folder
            self._path.value = str(path)
        if self._note_options.visible and self._scope.value == _CHOSEN:
            await self._load_tree()
        await self._load_lists()
        _focus(self._check_button, after_ms=400)  # a closing dialog first gives focus back itself

    # -- what the form shows ---------------------------------------------------------------------

    async def _kind_changed(self) -> None:
        self._show_kind()
        self._changed()
        await self._load_lists()

    def _show_kind(self) -> None:
        kind = SourceKind(self._kind.value)
        self._kind_hint.text = KIND_TEXTS[kind][2]
        self._note_options.visible = kind is SourceKind.OBSIDIAN
        self._followups.visible = kind is SourceKind.CONTEXT

    def _changed(self) -> None:
        self._checked = None
        self._result.clear()
        self._save_button.visible = False
        self._check_button.visible = True

    async def _scope_changed(self) -> None:
        self._changed()
        if self._scope.value == _CHOSEN:
            await self._load_tree()
        else:
            self._tree_box.clear()
            self._tree_of = None

    async def _load_tree(self) -> None:
        path = self._path.value.strip()
        if self._tree_of == path:
            return
        self._tree_box.clear()
        with self._tree_box:
            spinner = ui.spinner(size="sm")
        try:
            nodes = await run.io_bound(self._nudge.note_tree, Path(path))
        except SourceError as exc:
            self._tree_of = None
            spinner.delete()
            with self._tree_box:
                ui.label(str(exc)).classes("n-error")
            return
        if self._dialog.is_deleted:
            return
        self._tree_of = path
        known = set(_paths(nodes))
        shown = [_tree_node(node) for node in nodes]
        # A choice whose folder is gone stays visible, so it can be unticked knowingly.
        shown += [
            {"id": gone, "label": f"{gone} (bulunamadı)", "icon": "help_outline"}
            for gone in self._ticked
            if gone not in known
        ]
        self._tree_box.clear()
        with self._tree_box:
            tree = ui.tree(shown, tick_strategy="strict", on_tick=lambda e: self._tick(e.value))
            tree.props('no-nodes-label="Okunabilecek not yok"')
            tree.tick(self._ticked)
            tree.expand(sorted(_parents(self._ticked)))

    async def _load_lists(self) -> None:
        """Offer the files of the folder that hold open lines. A new folder starts with its
        ``followups.md``, or with no list; a stored choice stays, even while its file is missing."""
        path = self._path.value.strip()
        if not self._followups.visible or not path or self._lists_of == path:
            return
        try:
            found = await run.io_bound(self._nudge.followup_lists, Path(path))
        except SourceError:
            found = {}  # the check tells what is wrong with the folder
        if self._dialog.is_deleted or path != self._path.value.strip():
            return
        self._lists_of = path
        options = {"": _NO_LIST, **{n: f"{n} ({count} açık satır)" for n, count in found.items()}}
        entry = self._entry
        if entry and entry.followups_file and str(entry.path) == path:
            choice = entry.followups_file
            options.setdefault(choice, f"{choice} (dosya henüz yok)")
        else:
            choice = DEFAULT_FOLLOWUPS if DEFAULT_FOLLOWUPS in found else ""
        self._followups.set_options(options, value=choice)

    def _tick(self, paths: list[str]) -> None:
        self._ticked = list(paths)
        self._changed()

    # -- checking and saving ---------------------------------------------------------------------

    def _draft(self) -> SourceEntry:
        path = self._path.value.strip()
        if not path:
            raise SourceError("Klasör yolunu yazın.")
        kind = SourceKind(self._kind.value)
        chosen = kind is SourceKind.OBSIDIAN and self._scope.value == _CHOSEN
        if chosen and not self._ticked:
            raise SourceError("Okunacak en az bir klasör ya da not seçin.")
        return replace(
            self._start,
            kind=kind,
            name=self._name.value,
            path=Path(path),
            include=outermost(self._ticked) if chosen else (),
            first_run_days=int(self._days.value),
            followups_file=self._followups.value or "",
        )

    async def _check(self) -> None:
        self._result.clear()
        if self._scope.value == _CHOSEN and self._note_options.visible:
            # The path may have changed after the tree was drawn.
            await self._load_tree()
        await self._load_lists()
        self._check_button.disable()
        try:
            draft = self._draft()
            preview = await run.io_bound(self._nudge.check_source, draft)
        except SourceError as exc:
            with self._result:
                ui.label(str(exc)).classes("n-error")
            return
        finally:
            self._check_button.enable()
        if draft != self._draft():  # edited while the folder was being read
            return
        self._checked = preview.entry
        self._check_button.visible = False
        self._save_button.visible = True
        with self._result:
            _preview(preview)
        # Enter now saves what was just checked.
        _focus(self._save_button)

    async def _save(self) -> None:
        if self._checked is None:
            return
        try:
            saved = await run.io_bound(self._nudge.save_source, self._checked)
        except SourceError as exc:
            self._changed()
            with self._result:
                ui.label(str(exc)).classes("n-error")
            return
        ui.notify(f"'{saved.name}' kaydedildi", type="positive")
        self._on_saved()
        self._dialog.close()


class FolderPicker:
    """Walks the folders of this computer. The browser's own file dialog never tells a page the
    path of what was picked, so nudge, which runs on the same computer, lists them itself."""

    def __init__(
        self, nudge: Nudge, start: str, on_pick: Callable[[Path], Awaitable[None]]
    ) -> None:
        self._nudge = nudge
        self._on_pick = on_pick
        self._listing: FolderListing | None = None
        with dialog() as self._dialog:
            heading("Klasör seç")
            with box("n-path items-center"):
                self._up = button("Üst klasör", "arrow_upward", self._go_up, "small")
                self._up.props("data-shortcut=Backspace")
                button("Ev", "home", lambda: self._show(""), "small")
            self._current = ui.label().classes("n-mono")
            self._list = box("n-folders").props("data-rows")
            with box("n-dialog-actions"):
                button("Vazgeç", "close", self._dialog.close)
                self._choose = button("Bu klasörü seç", "done", self._pick, "primary")
        self._dialog.open()
        ui.timer(0, lambda: self._show(start), once=True)

    async def _show(self, path: str) -> None:
        listing = await run.io_bound(self._nudge.browse_folders, path)
        if self._dialog.is_deleted:
            return
        self._listing = listing
        self._current.text = str(listing.path)
        self._up.set_enabled(listing.parent is not None)
        self._list.clear()
        with self._list:
            if not listing.folders:
                ui.label(
                    "Bu klasörün içinde başka klasör yok."
                    if listing.readable
                    else "Bu klasör açılamadı: okuma izni yok."
                ).classes("n-faint p-3")
            for folder in listing.folders:
                self._folder(folder)
        ui.run_javascript(
            f"setTimeout(() => (getHtmlElement({self._list.id})?.querySelector('[data-row]')"
            f" ?? getHtmlElement({self._choose.id}))?.focus(), 50)"
        )

    def _folder(self, folder: Subfolder) -> None:
        def enter() -> Awaitable[None]:
            return self._show(str(folder.path))

        row = box("n-folder").props("data-row tabindex=0 role=button")
        row.on("click", enter).on("keydown.enter", enter)
        with row:
            ui.icon("folder")
            ui.label(folder.path.name).classes("flex-1 min-w-0")
            for kind in folder.holds:
                text = "Obsidian" if kind is SourceKind.OBSIDIAN else KIND_TEXTS[kind][0]
                badge(text, KIND_TEXTS[kind][1])

    async def _go_up(self) -> None:
        if self._listing is not None and self._listing.parent is not None:
            await self._show(str(self._listing.parent))

    async def _pick(self) -> None:
        if self._listing is None:
            return
        self._dialog.close()
        await self._on_pick(self._listing.path)


def _focus(element: ui.element, after_ms: int = 50) -> None:
    ui.run_javascript(f"setTimeout(() => getHtmlElement({element.id})?.focus(), {after_ms})")


def _preview(preview: SourcePreview) -> None:
    unit = _COUNT_UNITS[preview.entry.kind]
    found = f"{preview.count} {unit} okunacak"
    if preview.entry.is_vault:
        found += " · Obsidian vault'u olarak tanındı"
    ui.label(found).classes("n-item-title")
    if preview.first_reading is not None:
        ui.label(f"İlk okumada bunların {preview.first_reading} tanesi okunur.").classes("n-soft")
    elif preview.entry.kind is SourceKind.OBSIDIAN:
        ui.label(
            "Bu klasör daha önce okundu. Yeni açtığınız yerlerdeki eski notlar, değiştirilince "
            "okunur."
        ).classes("n-soft")
    elif preview.entry.kind is SourceKind.CONTEXT:
        name = preview.entry.followups_file
        if not name:
            followups = "Takip listesi yok."
        elif preview.open_followups is None:
            followups = f"Takip listesi {name} henüz yok; oluşturulunca okunur."
        else:
            followups = f"Takip listesi {name}: {preview.open_followups} açık satır."
        ui.label(followups).classes("n-soft")
    more = "…" if preview.count > len(preview.examples) else ""
    ui.label("Örnek: " + ", ".join(preview.examples) + more).classes("n-faint")
    for warning in preview.warnings:
        ui.label(warning).classes("n-warning")


def _tree_node(node: FolderNode) -> dict[str, Any]:
    return {
        "id": node.path,
        "label": node.name,
        "icon": "description" if node.is_note else "folder",
        "children": [_tree_node(child) for child in node.children],
    }


def _paths(nodes: Iterable[FolderNode]) -> Iterable[str]:
    for node in nodes:
        yield node.path
        yield from _paths(node.children)


def _parents(paths: Iterable[str]) -> set[str]:
    return {
        parent.as_posix() for path in paths for parent in Path(path).parents if parent != Path()
    }


def _attribute(text: str) -> str:
    """A name inside a quoted Quasar prop."""
    return text.replace("\\", " ").replace('"', "'")
