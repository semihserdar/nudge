"""The dashboard: the lists of items, their order and what can be done with each one."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from nicegui import events, run, ui

from nudge.app import AGENT_NAME, Nudge, local_today
from nudge.domain import Item, ItemKind, ItemStatus
from nudge.ui.layout import (
    KIND_LABELS,
    STATUS_LABELS,
    TOGGLE_PROPS,
    badge,
    box,
    button,
    day_label,
    detail_after_title,
    empty_state,
    relative_time,
    short_model,
)
from nudge.ui.run_panel import RunPanel
from nudge.ui.snooze import ask_snooze_day

LISTS: dict[str, tuple[str, list[ItemStatus], str]] = {
    "open": (
        "Açık",
        [ItemStatus.OPEN, ItemStatus.LIKELY_DONE],
        "Açık iş yok. İşaretli satırlar için Tara'ya basın; LLM ayarlıysa agent'ı çalıştırın. "
        "Bulunan açık işler burada listelenir.",
    ),
    "snoozed": (
        "Ertelenen",
        [ItemStatus.SNOOZED],
        "Ertelenen iş yok. Ertelediğiniz iş, seçtiğiniz güne kadar burada durur.",
    ),
    "done": ("Tamamlanan", [ItemStatus.DONE], "Tamamlanan iş yok."),
    "dismissed": ("Yok sayılan", [ItemStatus.DISMISSED], "Yok sayılan iş yok."),
}
"""The lists of the dashboard: label, statuses and the text shown when there is nothing in it."""
FOUND_BY: dict[bool | None, str] = {
    None: "Bütün işler",
    False: "Agent'ın buldukları",
    True: "Taramanın buldukları",
}
"""The choices of the second filter, by :attr:`Item.tracked`."""
_LIST_LIMIT = 100
_WAKE_CHECK_SECONDS = 60
# Opens the row under a click or Enter, unless that was meant for something inside the row or for
# selecting text.
_TOGGLE_ROW = """(event) => {
  if (event.target.closest("a, button, .n-grip, .n-work-more")) return;
  if (event.type === "click" && String(window.getSelection())) return;
  const row = event.currentTarget;
  row.setAttribute("aria-expanded", row.classList.toggle("open"));
}"""


async def dashboard_page(nudge: Nudge) -> None:
    report = await run.io_bound(nudge.repo_report)
    llm = nudge.llm_status(AGENT_NAME)
    undo: list[Item] = []
    """Items as they were before a change made on this page, latest last."""
    shown = "open"

    @ui.refreshable
    def summary() -> None:
        items = nudge.items(LISTS["open"][1])
        likely_done = sum(item.status is ItemStatus.LIKELY_DONE for item in items)
        with box("n-summary"):
            _figure(len(items) - likely_done, "açık iş")
            if likely_done:
                _figure(likely_done, "bitmiş olabilir")
            with ui.link(target="/repos").classes("n-plain"):
                _figure(len(report.needing_attention), "repo dikkat istiyor")
            model = "Model ayarlı değil" if llm.provider == "none" else short_model(llm.model)
            ui.label(model).classes("n-faint")

    @ui.refreshable
    def list_choice() -> None:
        every = nudge.items()
        counts = {
            name: sum(item.status in statuses for item in every)
            for name, (_, statuses, _) in LISTS.items()
        }
        ui.toggle(
            {name: f"{label} ({counts[name]})" for name, (label, _, _) in LISTS.items()},
            value=shown,
            on_change=lambda event: show(event.value),
        ).props(TOGGLE_PROPS).classes("n-toggle")

    @ui.refreshable
    def item_list() -> None:
        _, statuses, nothing = LISTS[shown]
        items = nudge.items(statuses)
        if shown == "snoozed":
            items.sort(key=lambda item: item.snoozed_until or date.max)
        if not items:
            empty_state("inbox", nothing)
            return
        text, kind, tracked = search.value or "", kind_filter.value, found_filter.value
        filtered = bool(text.strip() or kind or tracked is not None)
        if filtered:
            items = [item for item in items if matches(item, text, kind, tracked)]
            if not items:
                empty_state("search_off", "Aramaya ve süzgeçlere uyan iş yok.")
                return
        if shown != "open" and len(items) > _LIST_LIMIT:
            ui.label(f"İlk {_LIST_LIMIT} kayıt gösteriliyor.").classes("n-faint")
            items = items[:_LIST_LIMIT]
        # In a filtered list the place between two rows says nothing about the hidden ones.
        ItemList(nudge, items, sortable=shown == "open" and not filtered, on_change=changed)

    def show(name: str) -> None:
        nonlocal shown
        shown = name
        item_list.refresh()

    @ui.refreshable
    def undo_bar() -> None:
        if not undo:
            return
        item = undo[-1]

        def restore() -> None:
            undo.pop()
            nudge.restore_item(item)
            ui.notify(f"'{item.title}' geri alındı")
            refresh()

        with box("n-toolbar n-card n-undo"):
            ui.label(f"Son değişiklik: {item.title}").classes("n-soft")
            button("Geri al", "undo", restore, "small").props("data-shortcut=z")

    def changed(before: Item) -> None:
        undo.append(before)
        refresh()

    def last_finished() -> int:
        return next((record.id for record in nudge.runs(2) if record.finished_at), 0)

    seen_run = last_finished()

    def refresh() -> None:
        nonlocal seen_run
        seen_run = last_finished()
        undo_bar.refresh()
        summary.refresh()
        list_choice.refresh()
        item_list.refresh()

    def wake() -> None:
        if nudge.wake_items() or last_finished() != seen_run:
            refresh()

    async def scan() -> None:
        report = await run.io_bound(nudge.track)
        counts = report.counts
        if report.scanned:
            ui.notify(
                f"{counts.added} yeni, {counts.reopened} yeniden açıldı, {counts.closed} kapandı",
                type="positive",
            )
        else:
            ui.notify("Taranacak kaynak yok. Ayarlar sayfasından not klasörü ekleyin.")
        if report.missing:
            ui.notify(f"Okunamadı: {', '.join(report.missing)}", type="warning")
        refresh()

    with box("n-toolbar"):
        summary()
        with box("n-source-actions"):
            panel = RunPanel(nudge, AGENT_NAME, on_finished=refresh)
            button("Tara", "checklist", scan, "primary").props("data-shortcut=t").tooltip(
                "Notlardaki - [ ] satırlarını, karar kaydını ve takip listesini okur. "
                "Model kullanmaz, ücretsizdir."
            )
    panel.log_card()
    with box("n-stack"):
        undo_bar()
        with box("n-toolbar"):
            list_choice()
            with box("n-filters"):
                search = ui.input(placeholder="Ara", on_change=lambda: item_list.refresh())
                search.props('outlined dense clearable debounce=250 aria-label="İşlerde ara"')
                search.classes("n-input")
                kinds: dict[ItemKind | None, str] = {None: "Bütün türler"}
                kinds |= {kind: label for kind, (label, _) in KIND_LABELS.items()}
                kind_filter = ui.select(
                    kinds, value=None, on_change=lambda: item_list.refresh()
                ).props('outlined dense aria-label="Tür"')
                kind_filter.classes("n-input")
                found_filter = ui.select(
                    FOUND_BY, value=None, on_change=lambda: item_list.refresh()
                ).props('outlined dense aria-label="Kim buldu"')
                found_filter.classes("n-input")
        item_list()
    # A page left open overnight shows the items whose day has come and those of the morning run.
    ui.timer(_WAKE_CHECK_SECONDS, wake)


def matches(item: Item, text: str, kind: ItemKind | None, tracked: bool | None = None) -> bool:
    """Whether the item passes both filters and every word of ``text`` occurs in it. ``tracked``
    keeps the items found by rules (True) or by the agent (False)."""
    if kind is not None and item.kind is not kind:
        return False
    if tracked is not None and item.tracked is not tracked:
        return False
    content = _folded(" ".join((item.title, item.detail, *item.evidence_refs)))
    return all(word in content for word in _folded(text).split())


def _folded(text: str) -> str:
    """Lower case with one letter for the four Turkish and English forms of i."""
    return text.replace("İ", "i").replace("I", "i").replace("ı", "i").casefold()


def document_name(ref: str) -> str:
    """The name of the document a ref points to, without its folders and extension."""
    name = ref.partition(":")[2].rsplit("/", 1)[-1]
    return name.removesuffix(".md").removesuffix(".txt")


def _figure(number: int, label: str) -> None:
    with box("n-figure"):
        ui.label(str(number))
        ui.label(label)


class ItemList:
    """Rows of items. A sortable one is reordered by dragging a grip or with Alt and the arrows."""

    def __init__(
        self, nudge: Nudge, items: list[Item], *, sortable: bool, on_change: Callable[[Item], None]
    ) -> None:
        self._nudge = nudge
        self._sortable = sortable
        self._on_change = on_change
        self._ids: dict[int, str] = {}
        """Item id by the id of its row element."""
        self._rows = ui.column().classes("n-card n-list").props("data-rows")
        with self._rows:
            for item in items:
                self._row(item)
        if sortable:
            self._rows.make_sortable(handle=".n-grip", on_end=self._dragged)

    def _row(self, item: Item) -> None:
        row = box("n-work").props("data-row tabindex=0 aria-expanded=false")
        self._ids[row.id] = item.id
        row.on("click", js_handler=_TOGGLE_ROW)
        row.on("keydown.enter", js_handler=_TOGGLE_ROW)
        with row:
            if self._sortable:
                row.on("keydown.alt.up.prevent", lambda: self._step(row, -1))
                row.on("keydown.alt.down.prevent", lambda: self._step(row, 1))
                ui.icon("drag_indicator").classes("n-grip").tooltip("Sürükleyerek taşıyın")
            with box("n-work-main"):
                with box("n-work-title"):
                    ui.label(item.title)
                    if item.status is ItemStatus.LIKELY_DONE:
                        badge(STATUS_LABELS[item.status], "green")
                    if item.status is ItemStatus.SNOOZED:
                        until = item.snoozed_until
                        returns = f"{day_label(until, local_today())} geri gelecek" if until else ""
                        badge(returns or "Gün seçilmedi", "amber")
                self._origin(item)
                self._more(item)
            with box("n-work-side"):
                if item.status.on_the_list:
                    age = ui.label(relative_time(item.first_seen)).tooltip(
                        "Listeye eklendiği zaman"
                    )
                else:
                    age = ui.label(relative_time(item.last_seen)).tooltip("Son değişiklik")
                age.classes("n-faint n-work-age")
                with box("n-work-actions"):
                    self._actions(item, row)

    def _origin(self, item: Item) -> None:
        label, colour = KIND_LABELS[item.kind]
        with box("n-work-origin"):
            box(f"n-dot {colour}")
            ui.label(label)
            names = list(dict.fromkeys(document_name(ref) for ref in item.evidence_refs))
            if names:
                more = f" +{len(names) - 1}" if len(names) > 1 else ""
                ui.label(names[0] + more)
            if item.tracked:
                ui.label("Tarama buldu").tooltip(
                    "Notta - [ ] ile işaretli ya da belge kontrolünde bulundu. "
                    "Kaynağında düzeltilince kendiliğinden kapanır."
                )
            else:
                ui.label("Agent buldu").classes("n-found").tooltip(
                    "Notta işaretli değildi; agent cümleyi okuyup açık bir iş olduğuna karar verdi"
                )

    def _more(self, item: Item) -> None:
        with box("n-work-more"):
            detail = detail_after_title(item.title, item.detail)
            if detail:
                ui.label(detail).classes("n-text")
            if item.resolution:
                ui.label(f"Gerekçe: {item.resolution}").classes("n-soft")
            for ref in item.evidence_refs:
                link = self._nudge.evidence_link(ref)
                text = ref.partition(":")[2]
                source = ui.link(text, link) if link else ui.label(text)
                origin = self._nudge.source_of(ref)
                source.classes("n-link").tooltip(f"{origin.name}: {text}" if origin else text)

    def _actions(self, item: Item, row: ui.element) -> None:
        def current() -> Item:
            """The item as it is now: the row may have been moved since it was drawn."""
            return self._nudge.item(item.id) or item

        def set_status(status: ItemStatus) -> None:
            before = current()
            self._nudge.set_item_status(item.id, status)
            ui.notify(f"'{item.title}' → {STATUS_LABELS[status]}")
            self._on_change(before)

        def snooze(until: date) -> None:
            before = current()
            self._nudge.snooze_item(item.id, until)
            ui.notify(f"'{item.title}' → {day_label(until, local_today())} günü geri gelecek")
            self._on_change(before)

        waiting = item.status.on_the_list
        snoozed = item.status is ItemStatus.SNOOZED
        if self._sortable:
            button(
                "", "vertical_align_top", lambda: self._move(row, 0), "small icon n-to-top"
            ).props('aria-label="En üste taşı"').tooltip("En üste taşı")
        if waiting or snoozed:
            button("Bitti", "done", lambda: set_status(ItemStatus.DONE), "small").props(
                "data-shortcut=b"
            )
            button(
                "Günü değiştir" if snoozed else "Ertele",
                "snooze",
                lambda: ask_snooze_day(item, snooze),
                "small",
            ).props("data-shortcut=e")
        if not waiting:
            button("Yeniden aç", "undo", lambda: set_status(ItemStatus.OPEN), "small").props(
                "data-shortcut=a"
            )
            return
        button("Yok say", "block", lambda: set_status(ItemStatus.DISMISSED), "small").props(
            "data-shortcut=y"
        )

    def _dragged(self, _: events.SortableEventArguments) -> None:
        self._save_order()

    def _step(self, row: ui.element, by: int) -> None:
        self._move(row, self._rows.default_slot.children.index(row) + by)

    def _move(self, row: ui.element, index: int) -> None:
        if not 0 <= index < len(self._rows.default_slot.children):
            return
        row.move(target_index=index)
        self._save_order()
        # Moving an element takes the focus away from it.
        ui.run_javascript(
            f"setTimeout(() => {{ const row = getHtmlElement({row.id}); row?.focus();"
            " row?.scrollIntoView({block: 'nearest'}); }, 50)"
        )

    def _save_order(self) -> None:
        self._nudge.arrange_items([self._ids[row.id] for row in self._rows.default_slot.children])
