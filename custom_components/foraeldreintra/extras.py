"""Second coordinator: messages, school calendar and monthly plans (new in 3.0).

Polled less often than homework (every 3 hours by default) and fully
independent: if one area fails, the others still update, and the last good
data of the failing area is kept.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import logging
from typing import Any

from foraeldreintra import (
    AuthenticationError,
    ForaeldreIntraError,
    InvalidCredentialsError,
    LayoutError,
    MonthlyPlan,
    MonthlyPlanRef,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import Child, ForaldreIntraClient
from .const import (
    DEFAULT_CALENDAR_DAYS,
    DEFAULT_EXTRAS_SCAN_INTERVAL_MINUTES,
    DEFAULT_MESSAGES_LIMIT,
    DOMAIN,
    OPT_SHOW_MESSAGES,
    OPT_SHOW_MONTHLY_PLANS,
    OPT_SHOW_SCHOOL_CALENDAR,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class StoredPdf:
    data: bytes
    filename: str
    fetched: datetime


def pdf_key(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:16]


def pdf_path(entry_id: str, key: str) -> str:
    return f"/api/{DOMAIN}/{entry_id}/pdf/{key}"


class ForaldreIntraExtrasCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Messages, school calendar and monthly plans per child."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: ForaldreIntraClient,
        children: list[Child],
    ) -> None:
        self.entry = entry
        self.client = client
        self.children = children
        self.pdfs: dict[str, StoredPdf] = {}
        self._plans: dict[str, MonthlyPlan] = {}
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_extras",
            update_interval=timedelta(minutes=DEFAULT_EXTRAS_SCAN_INTERVAL_MINUTES),
        )

    def _enabled(self, option: str) -> bool:
        return bool(self.entry.options.get(option, True))

    async def _async_update_data(self) -> dict[str, Any]:
        previous = self.data or {}
        data: dict[str, Any] = {
            "messages": dict(previous.get("messages", {})),
            "school_events": dict(previous.get("school_events", {})),
            "monthly_plans": dict(previous.get("monthly_plans", {})),
            "errors": {},
        }
        areas = [
            (OPT_SHOW_MESSAGES, "messages", self._messages),
            (OPT_SHOW_SCHOOL_CALENDAR, "school_events", self._school_events),
            (OPT_SHOW_MONTHLY_PLANS, "monthly_plans", self._monthly_plans),
        ]
        ok = 0
        for option, key, fetch in areas:
            if not self._enabled(option):
                data[key] = {}
                continue
            for child in self.children:
                try:
                    data[key][child.name] = await fetch(child)
                    ok += 1
                except InvalidCredentialsError as err:
                    raise ConfigEntryAuthFailed(str(err)) from err
                except (AuthenticationError, ForaeldreIntraError) as err:
                    _LOGGER.warning("Kunne ikke hente %s for %s: %s", key, child.name, err)
                    data["errors"][f"{key}:{child.name}"] = str(err)
        if not ok and data["errors"] and not previous:
            raise UpdateFailed("; ".join(data["errors"].values()))
        keep = {
            plan["pdf_path"].rsplit("/", 1)[-1]
            for plans in data["monthly_plans"].values()
            for plan in plans
        }
        for key in set(self.pdfs) - keep:
            self.pdfs.pop(key, None)
            self._plans.pop(key, None)
        return data

    # ------------------------------------------------------------------ areas

    async def _messages(self, child: Child) -> list[dict[str, Any]]:
        conversations = await self.client.lib.conversations(child.to_lib())
        return [
            {**c.to_dict(), "child": child.name}
            for c in conversations[:DEFAULT_MESSAGES_LIMIT]
        ]

    async def _school_events(self, child: Child) -> list[dict[str, Any]]:
        today = dt_util.now().date()
        events = await self.client.lib.calendar_events(
            child.to_lib(), today - timedelta(days=7), today + timedelta(days=DEFAULT_CALENDAR_DAYS)
        )
        return [e.to_dict() for e in events]

    async def _monthly_plans(self, child: Child) -> list[dict[str, Any]]:
        today = dt_util.now().date()
        refs = await self.client.lib.monthly_plans(child.to_lib())
        current = (today.year, today.month)
        wanted = [r for r in refs if r.year and r.month and (r.year, r.month) >= current]
        if not wanted and refs:
            wanted = refs[:1]
        result: list[dict[str, Any]] = []
        for ref in wanted:
            entry = await self._plan_entry(ref)
            if entry:
                result.append(entry)
        result.sort(key=lambda p: (p["year"] or 0, p["month"] or 0, p["kind"]))
        return result

    async def _plan_entry(self, ref: MonthlyPlanRef) -> dict[str, Any] | None:
        key = pdf_key(ref.attachment.url)
        plan = self._plans.get(key)
        error = None
        if plan is None or key not in self.pdfs:
            data = await self.client.lib.download(ref.attachment)
            self.pdfs[key] = StoredPdf(data=data, filename=ref.attachment.title, fetched=dt_util.utcnow())
            try:
                plan = await self.hass.async_add_executor_job(_parse_pdf, data, ref)
                self._plans[key] = plan
            except LayoutError as err:
                error = str(err)
                plan = None
        result: dict[str, Any] = {
            "kind": plan.kind if plan else ref.kind,
            "title": plan.title if plan else ref.attachment.title,
            "year": plan.year if plan else ref.year,
            "month": plan.month if plan else ref.month,
            "file_name": ref.attachment.title,
            "pdf_path": pdf_path(self.entry.entry_id, key),
            "message_subject": ref.subject,
            "sender": ref.sender,
            "sent": ref.sent_at.isoformat() if ref.sent_at else ref.sent_text,
            "days": [d.to_dict() for d in plan.days] if plan else [],
            "side_text": plan.side_text if plan else "",
            "letter": "\n\n".join(plan.other_pages) if plan else "",
        }
        if error:
            result["error"] = error
        return result


def _parse_pdf(data: bytes, ref: MonthlyPlanRef) -> MonthlyPlan:
    import dataclasses

    from foraeldreintra import plan_kind
    from foraeldreintra.monthly_plan import parse_monthly_plan_pdf

    plan = parse_monthly_plan_pdf(data, year=ref.year, month=ref.month, title_hint=ref.subject)
    kind = plan_kind(plan.title)
    return dataclasses.replace(plan, kind=ref.kind if kind == "Månedsplan" else kind)
