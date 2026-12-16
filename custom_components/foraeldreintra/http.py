"""HTTP endpoints behind Home Assistant authentication.

All views need a normal HA bearer token (or a signed path from
``auth/sign_path`` for browser links). Nothing is written to ``www``.

* ``GET /api/foraeldreintra/{entry_id}/pdf/{key}``: a monthly-plan PDF, held
  in memory by the extras coordinator.
* ``GET /api/foraeldreintra/{entry_id}/messages/{child_id}/{thread_id}``: the
  messages in one listed thread as JSON (text, HTML as sent by the school,
  sender, time, attachments). Reading does not mark the thread as read.
* ``GET /api/foraeldreintra/{entry_id}/attachment/{key}``: a message
  attachment, fetched from the school on demand.

Messages can be sensitive, so the two message endpoints answer only HA
administrators. Monthly-plan PDFs are open to every signed-in user.
"""

from __future__ import annotations

from http import HTTPStatus
import logging
import mimetypes
from typing import Any
from urllib.parse import quote

from aiohttp import web
from foraeldreintra import ForaeldreIntraError

from homeassistant.components.http import KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# Types a browser may show inline. Anything else (HTML, SVG, office files …)
# is sent as a download, so a school file can never run script on HA's origin.
INLINE_TYPES = frozenset(
    {"application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp", "text/plain"}
)


def _is_admin(request: web.Request) -> bool:
    user = request.get(KEY_HASS_USER)
    return bool(user is not None and user.is_admin)


def _extras(hass: HomeAssistant, entry_id: str) -> Any:
    coordinator = hass.data.get(DOMAIN, {}).get(entry_id)
    return getattr(coordinator, "extras", None)


def _file_response(data: bytes, filename: str, content_type: str | None) -> web.Response:
    content_type = content_type or "application/octet-stream"
    inline = content_type in INLINE_TYPES
    if not inline:
        content_type = "application/octet-stream"
    disposition = "inline" if inline else "attachment"
    return web.Response(
        body=data,
        content_type=content_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(filename)}",
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )


class MonthlyPlanPdfView(HomeAssistantView):
    url = f"/api/{DOMAIN}/{{entry_id}}/pdf/{{key}}"
    name = f"api:{DOMAIN}:pdf"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, entry_id: str, key: str) -> web.StreamResponse:
        extras = _extras(self.hass, entry_id)
        stored = extras.pdfs.get(key) if extras is not None else None
        if stored is None:
            return web.Response(status=HTTPStatus.NOT_FOUND, text="PDF not found")
        filename = stored.filename if stored.filename.lower().endswith(".pdf") else "plan.pdf"
        return _file_response(stored.data, filename, "application/pdf")


class MessageThreadView(HomeAssistantView):
    url = f"/api/{DOMAIN}/{{entry_id}}/messages/{{child_id}}/{{thread_id}}"
    name = f"api:{DOMAIN}:messages"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(
        self, request: web.Request, entry_id: str, child_id: str, thread_id: str
    ) -> web.StreamResponse:
        if not _is_admin(request):
            return self.json_message("Messages are for administrators only", HTTPStatus.FORBIDDEN)
        extras = _extras(self.hass, entry_id)
        if extras is None:
            return self.json_message("Unknown entry", HTTPStatus.NOT_FOUND)
        try:
            thread = await extras.async_get_thread(child_id, thread_id)
        except ForaeldreIntraError as err:
            _LOGGER.warning("Kunne ikke hente beskedtråd: %s", err)
            return self.json_message("Could not fetch the message", HTTPStatus.BAD_GATEWAY)
        if thread is None:
            return self.json_message("Thread not found", HTTPStatus.NOT_FOUND)
        return self.json(thread)


class AttachmentView(HomeAssistantView):
    url = f"/api/{DOMAIN}/{{entry_id}}/attachment/{{key}}"
    name = f"api:{DOMAIN}:attachment"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, entry_id: str, key: str) -> web.StreamResponse:
        if not _is_admin(request):
            return web.Response(status=HTTPStatus.FORBIDDEN, text="Messages are for administrators only")
        extras = _extras(self.hass, entry_id)
        link = extras.attachments.get(key) if extras is not None else None
        if link is None:
            return web.Response(status=HTTPStatus.NOT_FOUND, text="Attachment not found")
        try:
            data = await extras.client.lib.download(link)
        except (ForaeldreIntraError, ValueError) as err:
            _LOGGER.warning("Kunne ikke hente bilag: %s", err)
            return web.Response(status=HTTPStatus.BAD_GATEWAY, text="Could not fetch the attachment")
        filename = link.title or "bilag"
        return _file_response(data, filename, mimetypes.guess_type(filename)[0])
