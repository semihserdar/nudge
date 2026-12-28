"""Starts the NiceGUI server."""

from __future__ import annotations

from nicegui import app as nicegui_app
from nicegui import run, ui

from nudge.app import Nudge
from nudge.config import Settings
from nudge.ui import pages
from nudge.ui.layout import logo_svg

_MORNING_CHECK_SECONDS = 60


def serve(settings: Settings, *, host: str = "127.0.0.1", port: int = 8080) -> None:
    nudge = Nudge(settings)
    nicegui_app.on_shutdown(nudge.close)
    pages.register(nudge)

    async def morning() -> None:
        await run.io_bound(nudge.run_if_morning)

    # The server's own timer, so it needs no open page. It does nothing while the setting is off.
    nicegui_app.timer(_MORNING_CHECK_SECONDS, morning)
    # Bound to localhost by default: the UI shows personal notes and has no authentication.
    ui.run(
        host=host,
        port=port,
        title="nudge",
        favicon=logo_svg(),
        language="tr",
        reload=False,
        show=False,
    )
