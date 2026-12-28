"""Shared page frame, theme and small display helpers. Colours and sizes live in ``theme.css``."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from importlib.resources import files
from typing import Any

from nicegui import ui

from nudge.core.loop import StopReason
from nudge.domain import ItemKind, ItemStatus

NAVIGATION = (
    ("/", "space_dashboard", "Pano", "Notlarınızda açık kalan işler"),
    (
        "/repos",
        "source",
        "Repolar",
        "Commit'lenmemiş, push'lanmamış ve stash'te kalan değişiklikler",
    ),
    ("/evidence", "article", "Okunacaklar", "Agent'ın bir sonraki çalıştırmada okuyacağı belgeler"),
    ("/runs", "history", "Çalıştırmalar", "Agent'ın adımları, sonuçları ve harcadığı token"),
    ("/settings", "settings", "Ayarlar", "Kaynaklar, sabah çalışması ve model"),
)
"""Path, icon, name and what the page shows."""
_GROUPS = {"/": "İşler", "/evidence": "Agent"}
"""The label above the first page of each group in the sidebar."""

KIND_LABELS = {
    ItemKind.TASK: ("Yapılacak", "blue"),
    ItemKind.WAITING_ON_ME: ("Benden bekleniyor", "amber"),
    ItemKind.REPO_FIX: ("Repo düzeltmesi", "rose"),
    ItemKind.DECISION_CANDIDATE: ("Karar adayı", "teal"),
}

STATUS_LABELS = {
    ItemStatus.OPEN: "Açık",
    ItemStatus.LIKELY_DONE: "Bitmiş olabilir",
    ItemStatus.DONE: "Bitti",
    ItemStatus.SNOOZED: "Ertelendi",
    ItemStatus.DISMISSED: "Yok sayıldı",
}

STOP_LABELS = {
    StopReason.COMPLETED: ("Tamamlandı", "green"),
    StopReason.MAX_STEPS: ("Adım sınırı", "amber"),
    StopReason.TOKEN_BUDGET: ("Token sınırı", "amber"),
    StopReason.REPEATED_ERRORS: ("Tekrarlanan araç hatası", "rose"),
    StopReason.LLM_ERROR: ("Model hatası", "rose"),
    StopReason.INTERRUPTED: ("Yarıda kesildi", "rose"),
}

# Quasar turns a colour name into the classes ``bg-<name>`` and ``text-<name>``; see theme.css.
TOGGLE_PROPS = "no-caps unelevated toggle-color=n-chosen toggle-text-color=n-chosen"
THEME_COOKIE = "nudge_theme"
_TOGGLE_THEME = f"""() => {{
  Quasar.Dark.toggle();
  const mode = Quasar.Dark.isActive ? "dark" : "light";
  document.cookie = "{THEME_COOKIE}=" + mode + "; path=/; max-age=31536000; samesite=lax";
}}"""


SHORTCUTS = (
    ("1 - 5", "Sayfalar arasında geçiş"),
    ("↑ ↓", "Listede gezinme"),
    ("B", "Seçili iş: Bitti"),
    ("E", "Seçili iş: Ertele"),
    ("Y", "Seçili iş: Yok say"),
    ("A", "Seçili iş: Yeniden aç"),
    ("Z", "Son değişikliği geri al"),
    ("T", "Pano: Tara"),
    ("K", "Ayarlar: Kaynak ekle"),
    ("Alt + ↑ ↓", "Seçili işi listede taşı"),
    ("Enter", "Seçili iş: ayrıntıyı aç ya da kapat"),
    ("Enter", "Formda kontrol et, ardından kaydet"),
    ("Backspace", "Klasör seçerken: üst klasör"),
    ("Esc", "Pencereyi kapat"),
    ("?", "Bu listeyi aç"),
)


def keyboard_js() -> str:
    return files("nudge.ui").joinpath("keyboard.js").read_text(encoding="utf-8")


def logo_svg() -> str:
    return files("nudge.ui").joinpath("logo.svg").read_text(encoding="utf-8")


def theme_css() -> str:
    return files("nudge.ui").joinpath("theme.css").read_text(encoding="utf-8")


def dark_preference(cookie: str | None) -> bool | None:
    """The saved theme as NiceGUI's dark value; None follows the operating system."""
    return {"dark": True, "light": False}.get(cookie or "")


@contextmanager
def frame(path: str) -> Iterator[None]:
    """Sidebar, header and a centred content column for the page at ``path``."""
    title, summary = next(rest for target, _, *rest in NAVIGATION if target == path)
    ui.add_css(theme_css())
    ui.add_body_html(f"<script>{keyboard_js()}</script>")
    # The theme is kept in a browser cookie: it needs no server-side storage, and the server can
    # render the right palette at once instead of flashing the other one.
    request = ui.context.client.request
    ui.dark_mode(dark_preference(request.cookies.get(THEME_COOKIE) if request else None))

    with ui.left_drawer(value=None, top_corner=True).props("width=232").classes("n-sidebar") as nav:
        with box("n-brand"):
            ui.html(logo_svg(), sanitize=False).classes("n-logo")
            ui.label("nudge")
        for number, (target, icon, label, _) in enumerate(NAVIGATION, start=1):
            if target in _GROUPS:
                ui.label(_GROUPS[target]).classes("n-nav-group")
            link = ui.link(target=target).classes("n-nav").props(f"data-shortcut={number}")
            if target == path:
                link.classes("active").props("aria-current=page")
            with link:
                # Quasar's "o_" prefix is the outlined drawing of the same icon.
                ui.icon(icon if target == path else f"o_{icon}")
                ui.label(label)
                ui.label(str(number)).classes("n-nav-key").props("aria-hidden=true")
    with ui.header().classes("n-header"), box("n-header-row"):
        button("", "menu", nav.toggle, "icon n-menu").props('aria-label="Menü"')
        with box("n-page-name"):
            ui.label(title).classes("n-page-title").props("role=heading aria-level=1")
            ui.label(summary).classes("n-page-summary")
        # The help has a key but no button. The empty element gives keyboard.js something to click;
        # being absolute, it takes no gap in the header.
        box("absolute").props('data-shortcut="?" aria-hidden=true').on("click", _shortcut_help)
        with ui.button(color=None).props('flat aria-label="Gündüz ve gece modu"') as toggle:
            ui.icon("dark_mode").classes("n-only-light")
            ui.icon("light_mode").classes("n-only-dark")
        toggle.classes("n-btn icon").on("click", js_handler=_TOGGLE_THEME)
    with box("n-page"):
        yield


def _shortcut_help() -> None:
    with dialog() as window:
        heading("Klavye kısayolları")
        with box("n-keys"):
            for key, meaning in SHORTCUTS:
                ui.label(key).classes("n-key")
                ui.label(meaning).classes("n-soft")
        with box("n-dialog-actions"):
            button("Kapat", "close", window.close).props("autofocus")
    window.open()


@contextmanager
def dialog() -> Iterator[ui.dialog]:
    """A dialog that Esc closes and a click beside it does not, so a half-filled form is not lost
    to a stray click. It is removed from the page once closed."""
    with ui.dialog().props("no-backdrop-dismiss") as window, box("n-card n-dialog"):
        yield window
    window.on("hide", window.delete)


def box(classes: str) -> ui.element:
    return ui.element("div").classes(classes)


def button(text: str, icon: str, on_click: Callable[[], Any], variant: str = "") -> ui.button:
    """A themed button. ``variant``: ``primary``, ``small`` or ``icon``, space separated."""
    return (
        ui.button(text, icon=icon, on_click=on_click, color=None)
        .props("flat no-caps")
        .classes(f"n-btn {variant}")
    )


def badge(text: str, colour: str = "") -> ui.label:
    return ui.label(text).classes(f"n-badge {colour}")


def heading(text: str, note: str = "") -> None:
    with box("n-heading"):
        ui.label(text).classes("n-title").props("role=heading aria-level=2")
        if note:
            ui.label(note).classes("n-faint")


def empty_state(icon: str, text: str) -> None:
    with box("n-card n-empty"):
        ui.icon(icon)
        ui.label(text)


def detail_after_title(title: str, detail: str) -> str:
    """The detail without the words a cut title already shows, so a row does not say them twice."""
    shown = title.removesuffix("…")
    if shown == title or not detail.startswith(shown):
        return detail
    return "…" + detail.removeprefix(shown).lstrip()


def short_model(model: str) -> str:
    """``anthropic/claude-haiku`` → ``claude-haiku``: the vendor prefix only takes up space."""
    return model.rsplit("/", 1)[-1]


def thousands(number: int) -> str:
    return f"{number:,}".replace(",", ".")


def relative_time(moment: datetime | None) -> str:
    if moment is None:
        return "-"
    delta = datetime.now(UTC) - moment.astimezone(UTC)
    minutes = int(delta.total_seconds() // 60)
    if minutes < 60:
        return f"{max(minutes, 0)} dk önce"
    if minutes < 60 * 24:
        return f"{minutes // 60} sa önce"
    return f"{minutes // (60 * 24)} gün önce"


_WEEKDAYS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
_MONTHS = (
    "Ocak",
    "Şubat",
    "Mart",
    "Nisan",
    "Mayıs",
    "Haziran",
    "Temmuz",
    "Ağustos",
    "Eylül",
    "Ekim",
    "Kasım",
    "Aralık",
)


def day_label(day: date, today: date) -> str:
    """``29 Aralık Salı``, with the year when it is not this one."""
    year = "" if day.year == today.year else f" {day.year}"
    return f"{day.day} {_MONTHS[day.month - 1]}{year} {_WEEKDAYS[day.weekday()]}"
