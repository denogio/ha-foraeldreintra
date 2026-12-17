"""Second coordinator: messages, school calendar and monthly plans (new in 3.0).

Polled less often than homework (every 3 hours by default) and fully
independent: if one area fails, the others still update, and the last good
data of the failing area is kept.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import hashlib
import logging
from typing import Any

from foraeldreintra import (
    AuthenticationError,
    Conversation,
    ForaeldreIntraError,
    InvalidCredentialsError,
    LayoutError,
    Link,
    Message,
    MonthlyPlan,
    MonthlyPlanRef,
    Recipient,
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

RECIPIENTS_CACHE = timedelta(hours=6)


def select_plan_refs(refs: list[MonthlyPlanRef], today: date) -> list[MonthlyPlanRef]:
    """Monthly plans worth showing: this month and later.

    An old plan (the school often leaves last spring's plan as the newest)
    is never shown. A plan without a known month is kept only when no plan
    has a month at all, since its age cannot be judged.
    """
    current = (today.year, today.month)
    dated = [r for r in refs if r.year and r.month]
    if dated:
        return [r for r in dated if (r.year, r.month) >= current]
    return refs[:1]


@dataclass
class StoredPdf:
    data: bytes
    filename: str
    fetched: datetime


def pdf_key(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:16]


def pdf_path(entry_id: str, key: str) -> str:
    return f"/api/{DOMAIN}/{entry_id}/pdf/{key}"


def thread_path(entry_id: str, child_id: str, thread_id: str) -> str:
    return f"/api/{DOMAIN}/{entry_id}/messages/{child_id}/{thread_id}"


def attachment_path(entry_id: str, key: str) -> str:
    return f"/api/{DOMAIN}/{entry_id}/attachment/{key}"


# Opened threads are kept in memory, keyed by their newest message, so a
# thread is only fetched again when somebody has replied in it.
THREAD_CACHE_SIZE = 60
ATTACHMENT_LINKS_SIZE = 300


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
        self._threads: OrderedDict[tuple[str, str, int], dict[str, Any]] = OrderedDict()
        self.attachments: OrderedDict[str, Link] = OrderedDict()
        self._recipients: dict[str, tuple[datetime, list[Recipient]]] = {}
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
            {
                **c.to_dict(),
                "child": child.name,
                "child_id": child.id,
                "thread_path": thread_path(self.entry.entry_id, child.id, c.thread_id),
            }
            for c in conversations[:DEFAULT_MESSAGES_LIMIT]
        ]

    # ------------------------------------------------------------------ threads

    def _conversation(self, child: Child, thread_id: str) -> dict[str, Any] | None:
        conversations = ((self.data or {}).get("messages") or {}).get(child.name) or []
        return next((c for c in conversations if str(c.get("thread_id")) == thread_id), None)

    async def async_get_thread(self, child_id: str, thread_id: str) -> dict[str, Any] | None:
        """Return all messages in one of the listed threads, or None if it is not listed.

        Only threads that are in the child's message list can be opened. Opening
        a thread does not mark it as read on the school's site.
        """
        child = next((c for c in self.children if c.id == child_id), None)
        if child is None:
            return None
        conv = self._conversation(child, thread_id)
        if conv is None:
            return None
        latest = int(conv.get("latest_message_id") or 0)
        cache_key = (child.id, thread_id, latest)
        if (cached := self._threads.get(cache_key)) is not None:
            self._threads.move_to_end(cache_key)
            return cached
        messages = await self.client.lib.thread(
            child.to_lib(),
            Conversation(
                thread_id=thread_id,
                subject=str(conv.get("subject") or ""),
                latest_message_id=latest,
                date_text=str(conv.get("date_text") or ""),
                sender=str(conv.get("sender") or ""),
            ),
        )
        result = {
            "thread_id": thread_id,
            "child": child.name,
            "child_id": child.id,
            "subject": conv.get("subject"),
            "is_unread": bool(conv.get("is_unread")),
            "messages": [self._message_dict(m) for m in messages],
        }
        self._threads[cache_key] = result
        while len(self._threads) > THREAD_CACHE_SIZE:
            self._threads.popitem(last=False)
        return result

    async def async_mark_read(self, thread_id: str, *, read: bool = True) -> list[str]:
        """Mark a listed thread as read (or unread) at the school, for every child that has it.

        One of the integration's three writes to the school. The message sensors
        change at once; the next poll confirms the state from the school.
        Returns the names of the children whose thread was marked.
        """
        marked: list[str] = []
        for child in self.children:
            conv = self._conversation(child, thread_id)
            if conv is None:
                continue
            await self.client.lib.mark_read(
                child.to_lib(), _lib_conversation(thread_id, conv), read=read
            )
            marked.append(child.name)
        if marked and self.data:
            self.async_set_updated_data(self._with_read_state(thread_id, read, marked))
        return marked

    # ------------------------------------------------------------------ writing

    def find_child(self, key: str) -> Child | None:
        """A child by id, full name or first name (case-insensitive)."""
        wanted = key.strip().casefold()
        return next(
            (
                c
                for c in self.children
                if wanted in (c.id, c.name.casefold(), c.name.split(" ")[0].casefold())
            ),
            None,
        )

    async def async_recipients(self, child: Child) -> list[Recipient]:
        """Who the parent can write to about this child (cached for a few hours)."""
        now = dt_util.utcnow()
        cached = self._recipients.get(child.id)
        if cached is not None and now - cached[0] < RECIPIENTS_CACHE:
            return cached[1]
        recipients = await self.client.lib.message_recipients(child.to_lib())
        self._recipients[child.id] = (now, recipients)
        return recipients

    async def async_reply(
        self, thread_id: str, text: str, child: Child | None = None
    ) -> str | None:
        """Reply once to the sender of a listed thread. Returns the child's name.

        Siblings often share a thread; the reply is sent once, from the first
        child that has it (or ``child``). Returns None if the thread is not listed.
        """
        for candidate in [child] if child else self.children:
            conv = self._conversation(candidate, thread_id)
            if conv is None:
                continue
            await self.client.lib.reply(
                candidate.to_lib(), _lib_conversation(thread_id, conv), text
            )
            await self.async_request_refresh()
            return candidate.name
        return None

    async def async_send_message(
        self, child: Child, recipients: list[str], subject: str, text: str
    ) -> list[str]:
        """Write a new message. ``recipients`` are ids or names from async_recipients.

        Returns the recipients' names. Raises ValueError for an unknown recipient.
        """
        known = await self.async_recipients(child)
        chosen: list[Recipient] = []
        for key in recipients:
            wanted = key.strip().casefold()
            match = next(
                (r for r in known if wanted in (r.id.casefold(), r.name.casefold())), None
            )
            if match is None:
                raise ValueError(f"{key} er ikke blandt modtagerne for {child.name}")
            if match not in chosen:
                chosen.append(match)
        await self.client.lib.send_message(child.to_lib(), chosen, subject, text)
        await self.async_request_refresh()
        return [r.name for r in chosen]

    def _with_read_state(
        self, thread_id: str, read: bool, children: list[str]
    ) -> dict[str, Any]:
        messages = dict(self.data.get("messages") or {})
        for name in children:
            messages[name] = [
                {
                    **c,
                    "is_unread": not read,
                    "unread_count": 0 if read else max(int(c.get("unread_count") or 0), 1),
                }
                if str(c.get("thread_id")) == thread_id
                else c
                for c in messages.get(name) or []
            ]
        return {**self.data, "messages": messages}

    async def async_find_thread(self, thread_id: str) -> dict[str, Any] | None:
        """Like async_get_thread, for whichever child has the thread."""
        for child in self.children:
            if self._conversation(child, thread_id) is not None:
                return await self.async_get_thread(child.id, thread_id)
        return None

    def _message_dict(self, message: Message) -> dict[str, Any]:
        attachments = []
        for link in message.attachments:
            key = pdf_key(link.url)
            self.attachments[key] = link
            self.attachments.move_to_end(key)
            attachments.append(
                {"title": link.title, "path": attachment_path(self.entry.entry_id, key)}
            )
        while len(self.attachments) > ATTACHMENT_LINKS_SIZE:
            self.attachments.popitem(last=False)
        return {
            "id": message.id,
            "subject": message.subject,
            "sender": message.sender,
            "sent": message.sent_at.isoformat() if message.sent_at else None,
            "sent_text": message.sent_text,
            "text": message.body_text,
            "html": message.body_html,
            "recipients": list(message.recipients),
            "attachments": attachments,
        }

    async def _school_events(self, child: Child) -> list[dict[str, Any]]:
        today = dt_util.now().date()
        events = await self.client.lib.calendar_events(
            child.to_lib(), today - timedelta(days=7), today + timedelta(days=DEFAULT_CALENDAR_DAYS)
        )
        return [e.to_dict() for e in events]

    async def _monthly_plans(self, child: Child) -> list[dict[str, Any]]:
        refs = await self.client.lib.monthly_plans(child.to_lib())
        wanted = select_plan_refs(refs, dt_util.now().date())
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


def _lib_conversation(thread_id: str, conv: dict[str, Any]) -> Conversation:
    """A listed conversation (sensor dict) as the library's model."""
    return Conversation(
        thread_id=thread_id,
        subject=str(conv.get("subject") or ""),
        latest_message_id=int(conv.get("latest_message_id") or 0),
        date_text=str(conv.get("date_text") or ""),
        sender=str(conv.get("sender") or ""),
        latest_inbox_message_id=int(conv.get("latest_inbox_message_id") or 0),
    )


def _parse_pdf(data: bytes, ref: MonthlyPlanRef) -> MonthlyPlan:
    import dataclasses

    from foraeldreintra import plan_kind
    from foraeldreintra.monthly_plan import parse_monthly_plan_pdf

    plan = parse_monthly_plan_pdf(data, year=ref.year, month=ref.month, title_hint=ref.subject)
    kind = plan_kind(plan.title)
    return dataclasses.replace(plan, kind=ref.kind if kind == "Månedsplan" else kind)
