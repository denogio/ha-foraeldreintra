"""Serve downloaded monthly-plan PDFs behind Home Assistant authentication.

``GET /api/foraeldreintra/{entry_id}/pdf/{key}`` needs a normal HA bearer
token (or a signed path from ``auth/sign_path`` for browser links). PDFs are
held in memory by the extras coordinator and never written to ``www``.
"""

from __future__ import annotations

from http import HTTPStatus
from urllib.parse import quote

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import DOMAIN


class MonthlyPlanPdfView(HomeAssistantView):
    url = f"/api/{DOMAIN}/{{entry_id}}/pdf/{{key}}"
    name = f"api:{DOMAIN}:pdf"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, entry_id: str, key: str) -> web.StreamResponse:
        coordinator = self.hass.data.get(DOMAIN, {}).get(entry_id)
        extras = getattr(coordinator, "extras", None)
        stored = extras.pdfs.get(key) if extras is not None else None
        if stored is None:
            return web.Response(status=HTTPStatus.NOT_FOUND, text="PDF not found")
        filename = stored.filename if stored.filename.lower().endswith(".pdf") else "plan.pdf"
        return web.Response(
            body=stored.data,
            content_type="application/pdf",
            headers={
                "Content-Disposition": f"inline; filename*=UTF-8''{quote(filename)}",
                "Cache-Control": "private, max-age=3600",
            },
        )
