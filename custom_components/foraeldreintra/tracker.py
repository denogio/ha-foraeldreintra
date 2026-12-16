"""Detect new homework, messages, monthly plans, school events and weekplan tasks.

Seen keys are stored per config entry. The first time a category is seen
(fresh install, or the area was just switched on) everything is recorded
silently, so nobody gets a flood of notifications. After that, each new key
fires the ``foraeldreintra_new_item`` bus event and the event entity.
"""

from __future__ import annotations

from collections.abc import Callable
import hashlib
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .const import DOMAIN, EVENT_NEW_ITEM, SEEN_STORAGE_KEY
from .homework_ids import build_homework_id

_LOGGER = logging.getLogger(__name__)

EVENT_TYPES = [
    "new_homework",
    "new_weekplan_task",
    "new_message",
    "new_monthly_plan",
    "new_school_event",
]
MAX_EVENTS_PER_UPDATE = 10
MAX_SEEN_PER_CATEGORY = 2000


def _key(*parts: Any) -> str:
    return hashlib.sha1("||".join(str(p or "") for p in parts).encode()).hexdigest()[:16]


def collect_main(data: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    homework: dict[str, dict[str, Any]] = {}
    for item in data.get("items") or []:
        hid = build_homework_id(
            child_name=item.get("barn") or "",
            date_text=item.get("dato") or "",
            subject=item.get("fag") or "",
            title=item.get("title") or "",
            description=item.get("tekst") or "",
            source=item.get("source") or "homework",
        )
        homework[hid] = {
            "barn": item.get("barn"),
            "dato": item.get("dato"),
            "fag": item.get("fag"),
            "tekst": item.get("tekst"),
            "homework_id": hid,
        }
    tasks: dict[str, dict[str, Any]] = {}
    for child, child_tasks in (data.get("weekplan_tasks") or {}).items():
        for task in child_tasks or []:
            key = _key(child, task.get("type"), task.get("dato"), task.get("tekst"))
            tasks[key] = {
                "barn": child,
                "kind": task.get("type"),
                "dato": task.get("dato"),
                "fag": task.get("fag"),
                "tekst": task.get("tekst"),
            }
    return {"new_homework": homework, "new_weekplan_task": tasks}


def _merge_child(target: dict[str, dict[str, Any]], key: str, payload: dict[str, Any]) -> None:
    if key in target:
        children = target[key].setdefault("children", [target[key]["barn"]])
        if payload["barn"] not in children:
            children.append(payload["barn"])
        target[key]["barn"] = ", ".join(children)
    else:
        target[key] = payload


def collect_extras(data: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    out: dict[str, dict[str, dict[str, Any]]] = {}
    if "messages" in data and data.get("messages") is not None:
        messages: dict[str, dict[str, Any]] = {}
        for child, conversations in (data.get("messages") or {}).items():
            for c in conversations or []:
                key = _key(c.get("subject"), c.get("sender"), c.get("date_text"),
                           c.get("messages_count"))
                _merge_child(messages, key, {
                    "barn": child,
                    "emne": c.get("subject"),
                    "afsender": c.get("sender"),
                    "dato": c.get("date_text"),
                    "uddrag": c.get("preview"),
                    "har_bilag": c.get("has_attachments"),
                    "thread_id": c.get("thread_id"),
                    "thread_path": c.get("thread_path"),
                })
        if data.get("messages"):
            out["new_message"] = messages
    if data.get("monthly_plans"):
        plans: dict[str, dict[str, Any]] = {}
        for child, child_plans in data["monthly_plans"].items():
            for p in child_plans or []:
                key = _key(p.get("pdf_path"))
                _merge_child(plans, key, {
                    "barn": child,
                    "kind": p.get("kind"),
                    "titel": p.get("title"),
                    "maaned": p.get("month"),
                    "aar": p.get("year"),
                    "pdf_path": p.get("pdf_path"),
                })
        out["new_monthly_plan"] = plans
    if data.get("school_events"):
        events: dict[str, dict[str, Any]] = {}
        for child, child_events in data["school_events"].items():
            for e in child_events or []:
                key = _key(e.get("title"), e.get("start"))
                _merge_child(events, key, {
                    "barn": child,
                    "titel": e.get("title"),
                    "start": e.get("start"),
                    "slut": e.get("end"),
                    "hele_dagen": e.get("all_day"),
                })
        out["new_school_event"] = events
    return out


class NewItemTracker:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._store: Store[dict[str, list[str]]] = Store(
            hass, 1, f"{SEEN_STORAGE_KEY}_{entry.entry_id}"
        )
        self._seen: dict[str, list[str]] = {}
        self._listeners: list[Callable[[str, dict[str, Any]], None]] = []

    async def async_load(self) -> None:
        self._seen = await self._store.async_load() or {}

    @callback
    def add_listener(self, listener: Callable[[str, dict[str, Any]], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return remove

    async def async_process(self, categories: dict[str, dict[str, dict[str, Any]]]) -> None:
        changed = False
        for category, items in categories.items():
            known = self._seen.get(category)
            if known is None:
                self._seen[category] = list(items)[-MAX_SEEN_PER_CATEGORY:]
                changed = True
                continue
            known_set = set(known)
            new_keys = [k for k in items if k not in known_set]
            if not new_keys:
                continue
            for key in new_keys[:MAX_EVENTS_PER_UPDATE]:
                self._fire(category, items[key])
            if len(new_keys) > MAX_EVENTS_PER_UPDATE:
                _LOGGER.info("%d nye %s; sender kun de første %d hændelser",
                             len(new_keys), category, MAX_EVENTS_PER_UPDATE)
            self._seen[category] = (known + new_keys)[-MAX_SEEN_PER_CATEGORY:]
            changed = True
        if changed:
            await self._store.async_save(self._seen)

    @callback
    def _fire(self, event_type: str, payload: dict[str, Any]) -> None:
        payload = {k: v for k, v in payload.items() if k != "children"}
        self.hass.bus.async_fire(
            EVENT_NEW_ITEM,
            {"type": event_type, "entry_id": self.entry.entry_id, **payload},
        )
        for listener in list(self._listeners):
            listener(event_type, payload)

    async def async_remove(self) -> None:
        await self._store.async_remove()


__all__ = ["DOMAIN", "EVENT_TYPES", "NewItemTracker", "collect_extras", "collect_main"]
