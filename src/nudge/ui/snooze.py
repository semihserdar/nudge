"""Choosing the day a snoozed item comes back."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from functools import partial

from nicegui import ui

from nudge.app import local_today
from nudge.domain import Item
from nudge.ui.layout import box, button, day_label, dialog, heading


def snooze_choices(today: date) -> list[tuple[str, date]]:
    """Common days, soonest first; two names for the same day appear once, under the first."""
    named = (
        ("Yarın", today + timedelta(days=1)),
        ("3 gün sonra", today + timedelta(days=3)),
        ("Pazartesi", today + timedelta(days=7 - today.weekday())),
        ("30 gün sonra", today + timedelta(days=30)),
    )
    by_day: dict[date, str] = {}
    for name, day in named:
        by_day.setdefault(day, name)
    return [(name, day) for day, name in sorted(by_day.items())]


def ask_snooze_day(item: Item, on_chosen: Callable[[date], None]) -> None:
    today = local_today()

    def choose(day: date) -> None:
        window.close()
        on_chosen(day)

    def choose_typed() -> None:
        try:
            day = date.fromisoformat(typed.value or "")
        except ValueError:
            day = today
        if day <= local_today():
            error.text = "Bugünden sonraki bir gün seçin."
            return
        choose(day)

    with dialog() as window:
        heading("Ne zaman geri gelsin?")
        ui.label(item.title).classes("n-soft")
        with box("n-choices"):
            for name, day in snooze_choices(today):
                choice = button("", "event", partial(choose, day))
                with choice, box("n-choice"):
                    ui.label(name)
                    ui.label(day_label(day, today)).classes("n-faint")
                if day == today + timedelta(days=1):
                    choice.props("autofocus")
        with box("n-path"):
            typed = ui.input("Başka bir gün").classes("n-input")
            typed.props(f"type=date outlined dense stack-label min={today + timedelta(days=1)}")
            typed.on("keydown.enter", choose_typed)
            button("Ertele", "snooze", choose_typed)
        error = ui.label().classes("n-error")
        with box("n-dialog-actions"):
            button("Vazgeç", "close", window.close)
    window.open()
