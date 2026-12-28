"""The pages of the web interface."""

from __future__ import annotations

from nicegui import run, ui

from nudge.app import AGENTS, Nudge
from nudge.core.loop import StopReason
from nudge.ui.dashboard import dashboard_page
from nudge.ui.layout import (
    STOP_LABELS,
    badge,
    box,
    empty_state,
    frame,
    heading,
    relative_time,
    short_model,
    thousands,
)
from nudge.ui.morning import morning_section
from nudge.ui.run_panel import trace_log
from nudge.ui.sources import source_section

# Models often start a list right under a sentence, without the blank line Markdown asks for.
_MARKDOWN_EXTRAS = ["fenced-code-blocks", "tables", "cuddled-lists"]


def register(nudge: Nudge) -> None:
    @ui.page("/")
    async def dashboard() -> None:
        with frame("/"):
            await dashboard_page(nudge)

    @ui.page("/repos")
    async def repos() -> None:
        with frame("/repos"):
            await _repos(nudge)

    @ui.page("/evidence")
    async def evidence() -> None:
        with frame("/evidence"):
            await _evidence(nudge)

    @ui.page("/runs")
    def runs() -> None:
        with frame("/runs"):
            _runs(nudge)

    @ui.page("/settings")
    def settings() -> None:
        with frame("/settings"):
            _settings(nudge)


async def _repos(nudge: Nudge) -> None:
    with ui.row().classes("w-full items-center justify-end"):
        only_attention = ui.switch("Sadece dikkat isteyenler", value=True)
    spinner = ui.spinner(size="lg").classes("self-center")
    report = await run.io_bound(nudge.repo_report)
    spinner.delete()

    columns: list[dict[str, object]] = [
        {"name": "name", "label": "Repo", "field": "name", "align": "left", "sortable": True},
        {"name": "branch", "label": "Dal", "field": "branch", "align": "left"},
        {"name": "changed", "label": "Değişen", "field": "changed", "sortable": True},
        {"name": "unpushed", "label": "Push'lanmamış", "field": "unpushed", "sortable": True},
        {"name": "stashes", "label": "Stash", "field": "stashes", "sortable": True},
        {"name": "last", "label": "Son commit", "field": "last", "align": "left"},
    ]

    def rows() -> list[dict[str, object]]:
        statuses = report.needing_attention if only_attention.value else report.statuses
        return [
            {
                "name": status.name,
                "branch": status.branch,
                "changed": len(status.changed_files),
                "unpushed": len(status.unpushed),
                "stashes": len(status.stashes),
                "last": relative_time(status.last_commit),
            }
            for status in statuses
        ]

    table = ui.table(columns=columns, rows=rows(), row_key="name").classes("n-table w-full")
    table.props("flat bordered wrap-cells")
    only_attention.on_value_change(lambda: table.update_rows(rows()))
    for name, error in report.errors.items():
        ui.label(f"{name}: {error}").classes("n-error")


async def _evidence(nudge: Nudge) -> None:
    ui.label(
        "Bir sonraki çalıştırmada agent'ın okuyacağı kayıtlar. "
        "Gizli bilgiler (token, parola) burada maskelenmiş görünür."
    ).classes("n-soft")
    spinner = ui.spinner(size="lg").classes("self-center")
    collection = await run.io_bound(nudge.preview_evidence)
    spinner.delete()
    if not collection.since:
        empty_state(
            "folder_off", "Açık ya da erişilebilir kaynak yok. Ayarlar sayfasından kaynak ekleyin."
        )
        return

    names = {entry.tag: entry.name for entry in nudge.sources()}
    documents = {tag: collection.index.of_tag(tag) for tag in collection.since}
    with ui.tabs().classes("n-tabs").props("align=left no-caps") as tabs:
        # The tag names the tab: two sources may carry the same name.
        tab_of = {
            tag: ui.tab(tag, label=f"{names.get(tag, tag)} ({len(found)})")
            for tag, found in documents.items()
        }
    with ui.tab_panels(tabs, value=next(iter(tab_of.values()))).classes("n-panels w-full"):
        for tag, tab in tab_of.items():
            with ui.tab_panel(tab):
                since = collection.since[tag]
                whole = since is None or since.year == 1
                period = "Tüm belgeler (ilk okuma)" if whole else f"{since:%d.%m.%Y %H:%M} sonrası"
                ui.label(period).classes("n-faint")
                entries = documents[tag][-100:]
                if not entries:
                    empty_state("inbox", "Son çalıştırmadan beri yeni kayıt yok.")
                    continue
                with box("n-card n-list"):
                    for item in reversed(entries):
                        with box("n-pad"), box("n-item-main"):
                            if item.url:
                                ui.link(item.title, item.url).classes("n-link n-item-title")
                            else:
                                ui.label(item.title).classes("n-item-title")
                            ui.label(relative_time(item.timestamp)).classes("n-faint")
                            ui.label(item.preview(280)).classes("n-text")


def _runs(nudge: Nudge) -> None:
    runs = nudge.runs()
    if not runs:
        empty_state("timeline", "Henüz çalıştırma yok.")
        return
    with box("n-card n-list"):
        for record in runs:
            if record.stop_reason is None:
                outcome = ("Sürüyor", "blue")
            else:
                outcome = STOP_LABELS[StopReason(record.stop_reason)]
            tokens = thousands(record.input_tokens + record.output_tokens)
            with ui.expansion().classes("n-expand n-run w-full") as row:
                with row.add_slot("header"), box("n-item-main w-full"):
                    with box("n-meta"):
                        ui.label(f"#{record.id} {record.agent}").classes("n-item-title")
                        badge(*outcome)
                        if record.automatic:
                            badge("Sabah çalışması")
                    ui.label(
                        f"{relative_time(record.started_at)} · {short_model(record.model)} · "
                        f"{record.steps} adım · {tokens} token"
                    ).classes("n-faint")
                with box("n-run-body"):
                    if record.final_text:
                        ui.markdown(record.final_text, extras=_MARKDOWN_EXTRAS)
                    if record.error:
                        ui.label(record.error).classes("n-error")
                    trace_log(nudge.run_events(record.id))


def _settings(nudge: Nudge) -> None:
    source_section(nudge)
    morning_section(nudge)
    with box("n-card n-pad flex flex-col gap-4"):
        heading("Agent'lar ve modelleri")
        with box("n-fields"):
            for agent, description in AGENTS.items():
                status = nudge.llm_status(agent)
                if status.provider == "none":
                    model = "LLM ayarlı değil"
                else:
                    key = "anahtar var" if status.has_api_key else "anahtar yok"
                    model = f"{status.provider} · {status.model} · {key}"
                ui.label(agent).classes("n-mono")
                with box("min-w-0"):
                    ui.label(description)
                    ui.label(model).classes("n-faint")
        ui.label(
            "Model ve sağlayıcı config/nudge.toml dosyasındaki [llm] bölümünden değiştirilir."
        ).classes("n-faint")
    with box("n-card n-pad flex flex-col gap-4"):
        heading("Dosyalar")
        with box("n-fields"):
            for label, path in (
                ("Yapılandırma dosyası", nudge.settings.config_path),
                ("Veritabanı", nudge.settings.database_path),
            ):
                ui.label(label).classes("n-soft")
                ui.label(str(path)).classes("n-mono")
