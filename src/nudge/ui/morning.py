"""The morning-run section of the settings page: a switch, off by default, and a time of day."""

from __future__ import annotations

from datetime import time

from nicegui import ui

from nudge.app import AGENT_NAME, Nudge, local_today
from nudge.ui.layout import box, day_label, heading


def morning_section(nudge: Nudge) -> None:
    ready = nudge.model_ready(AGENT_NAME)
    plan = nudge.morning_run()

    @ui.refreshable
    def outlook() -> None:
        current = nudge.morning_run()
        if not current.enabled:
            text = "Kapalı: agent yalnızca siz başlatınca çalışır."
        elif not ready:
            text = "Açık, ama model ya da anahtarı ayarlı olmadığı için çalışamaz."
        elif current.next_day <= local_today():
            text = f"Açık: bugün {current.at:%H:%M} sonrasında çalışacak."
        else:
            day = day_label(current.next_day, local_today())
            text = f"Açık: sıradaki çalışma {day}, {current.at:%H:%M} sonrası."
        ui.label(text).props("role=status")

    def save() -> None:
        at = parse_time(clock.value)
        if at is None:
            return  # The browser reports an empty value while the time is being typed.
        nudge.save_morning_run(enabled=switch.value, at=at)
        outlook.refresh()

    with box("n-card n-pad flex flex-col gap-4"):
        with box("n-toolbar"):
            heading("Sabah çalışması")
            with box("n-source-actions"):
                clock = ui.input(value=f"{plan.at:%H:%M}", on_change=save)
                clock.props('type=time outlined dense aria-label="Sabah çalışmasının saati"')
                clock.classes("n-input")
                switch = ui.switch(value=plan.enabled, on_change=save)
                switch.props('aria-label="Sabah çalışması"')
                if not ready and not plan.enabled:
                    switch.disable()
        outlook()
        ui.label(
            "Açıkken agent, seçtiğiniz saatten sonra günde bir kez kendiliğinden çalışır. nudge o "
            "saatte kapalıysa aynı gün açıldığında çalışır. Değişen belge yoksa model çağrılmaz."
        ).classes("n-soft")
        ui.label(
            "Açmak, değişen notların siz bakmadan modele gitmesine ve para harcanmasına izin verir."
        ).classes("n-soft")
        if not ready:
            ui.label("Açmak için önce config/nudge.toml ve .env dosyalarında modeli ayarlayın.")


def parse_time(text: str | None) -> time | None:
    try:
        return time.fromisoformat(text or "")
    except ValueError:
        return None
