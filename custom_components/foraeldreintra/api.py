"""Adapter between the ``foraeldreintra`` library and this integration.

All network access and HTML parsing lives in the library
(https://github.com/denogio/foraeldreintra). This module turns the library's
typed models into the dict shapes the sensors, calendars and the Lovelace
card have used since 2.x, so entity attributes stay compatible.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from time import monotonic
from typing import Any
from urllib.parse import quote

import aiohttp
from foraeldreintra import (
    AuthenticationError,
    ForaeldreIntraClient,
    ForaeldreIntraError,
    InvalidCredentialsError,
    LayoutError,
)
from foraeldreintra import Child as LibChild
from foraeldreintra.models import HomeworkItem, Link, Timetable, WeekPlan

USER_AGENT = "Mozilla/5.0 (Home Assistant ForaldreIntra)"


class ForaldreIntraError(Exception):
    """Generel fejl."""


class ForaldreIntraAuthError(ForaldreIntraError):
    """Login/auth fejl (sessionen kunne ikke fornyes)."""


class ForaldreIntraInvalidAuth(ForaldreIntraAuthError):
    """Skolen afviste brugernavn eller adgangskode."""


@dataclass
class Child:
    id: str
    name: str
    path_name: str | None = None
    class_name: str | None = None

    @property
    def url_name(self) -> str:
        """Return the encoded path segment used by SkoleIntra URLs."""
        if self.path_name:
            return self.path_name
        return quote(self.name.replace(" ", "_"), safe="_%")

    def to_lib(self) -> LibChild:
        return LibChild(id=self.id, slug=self.url_name, class_name=self.class_name)


def _wrap(err: Exception) -> ForaldreIntraError:
    if isinstance(err, InvalidCredentialsError):
        return ForaldreIntraInvalidAuth(str(err))
    if isinstance(err, AuthenticationError):
        return ForaldreIntraAuthError(str(err))
    return ForaldreIntraError(str(err))


def _link(link: Link) -> dict[str, str]:
    return {"tekst": link.title, "url": link.url}


def homework_to_legacy(item: HomeworkItem) -> dict[str, Any]:
    """Library homework → the 2.x item dict (``tekst`` keeps the old flattening for stable ids)."""
    result: dict[str, Any] = {
        "barn": item.child_name,
        "dato": item.date.isoformat() if item.date else item.date_text,
        "fag": item.subject,
        "tekst": item.raw_text or item.text,
        "tekst_linjer": item.text,
        "links": [_link(link) for link in item.links],
    }
    if item.day_attachments:
        result["bilag"] = [_link(link) for link in item.day_attachments]
    return result


def weekplan_to_legacy(plan: WeekPlan) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    days: list[dict[str, Any]] = []
    for lesson in plan.general:
        items.append({"type": "general", "subject": lesson.subject, "content_text": lesson.text})
    for day in plan.days:
        lessons = [{"subject": lp.subject, "content_text": lp.text} for lp in day.lessons]
        days.append({
            "day": day.weekday,
            "formatted_date": day.formatted_date,
            "date": day.date.isoformat() if day.date else None,
            "lesson_plans": lessons,
            "schedule": [],
        })
        for lesson in lessons:
            items.append({
                "type": "day", "day": day.weekday, "formatted_date": day.formatted_date,
                "subject": lesson["subject"], "content_text": lesson["content_text"],
            })
    title = plan.title.replace(" – ", " - ")
    if plan.class_name and plan.week:
        title = f"Ugeplan for {plan.class_name} - uge {plan.week}"
    return {
        "title": title,
        "week": plan.week,
        "url": plan.url,
        "class_or_group": plan.class_name,
        "items": items,
        "days": days,
        "attachments": [_link(a) for a in plan.attachments],
        "barn": plan.child_name,
    }


def timetable_to_legacy(table: Timetable) -> dict[str, Any]:
    days: dict[str, dict[str, Any]] = {}
    lessons: list[dict[str, Any]] = []
    for lesson in table.lessons:
        iso = lesson.date.isoformat() if lesson.date else None
        key = iso or lesson.weekday
        if key not in days:
            days[key] = {"day": lesson.weekday, "formatted_date": "", "date": iso, "lessons": []}
        row = {
            "day": lesson.weekday,
            "date": iso,
            "time": f"{lesson.start} - {lesson.end}",
            "start": lesson.start,
            "end": lesson.end,
            "teacher": lesson.teacher,
            "subject": lesson.subject,
            "room": lesson.room,
            "raw": lesson.raw,
            "contents": [lesson.raw] if lesson.raw else [],
            "teacher_absent": lesson.teacher_absent,
            "has_substitute": lesson.has_substitute,
            "substitute_text": lesson.substitute_text,
            "substitute_teacher": lesson.substitute_teacher,
            "absent_teacher": lesson.absent_teacher,
        }
        days[key]["lessons"].append(row)
        lessons.append(row)
    week = None
    if table.week_start:
        iso = table.week_start.isocalendar()
        week = f"{iso.week}-{iso.year}"
    return {
        "title": f"Skoleskema - uge {week.split('-', 1)[0]}" if week else "Skoleskema",
        "week": week,
        "week_start": table.week_start.isoformat() if table.week_start else None,
        "url": table.url,
        "days": list(days.values()),
        "lessons": lessons,
        "barn": table.child_name,
    }


class ForaldreIntraClient:
    """Integration-facing client; one per config entry."""

    def __init__(
        self,
        session: aiohttp.ClientSession | None,
        username: str,
        password: str,
        school_url: str,
    ) -> None:
        if not username or not password or not school_url:
            raise ValueError("Mangler username/password/school_url")
        self.lib = ForaeldreIntraClient(
            school_url, username, password, session=session, user_agent=USER_AGENT,
        )
        self._timetable_cache: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
        self.weekplan_models: dict[str, WeekPlan] = {}

    async def close(self) -> None:
        await self.lib.close()

    @property
    def base_url(self) -> str:
        return self.lib.base_url

    async def login(self) -> None:
        try:
            await self.lib.login()
        except ForaeldreIntraError as err:
            raise _wrap(err) from err

    async def get_children(self) -> list[Child]:
        try:
            children = await self.lib.children(refresh=True)
        except LayoutError:
            return []
        except ForaeldreIntraError as err:
            raise _wrap(err) from err
        return [Child(id=c.id, name=c.name, path_name=c.slug, class_name=c.class_name) for c in children]

    async def get_homework_for_children(self, children: list[Child]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for child in children:
            try:
                homework = await self.lib.homework(child.to_lib())
            except ForaeldreIntraError as err:
                raise _wrap(err) from err
            for item in homework:
                legacy = homework_to_legacy(item)
                legacy["barn"] = child.name
                items.append(legacy)
        items.sort(key=lambda x: (x.get("dato") or "", x.get("barn") or "", x.get("fag") or ""))
        return items

    async def get_weekplans_for_children(self, children: list[Child]) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for child in children:
            try:
                plan = await self.lib.weekplan(child.to_lib())
            except (AuthenticationError, InvalidCredentialsError) as err:
                raise _wrap(err) from err
            except ForaeldreIntraError:
                continue
            if plan is None:
                self.weekplan_models.pop(child.name, None)
                continue
            self.weekplan_models[child.name] = plan
            legacy = weekplan_to_legacy(plan)
            legacy["barn"] = child.name
            result[child.name] = legacy
        return result

    async def get_timetables_for_children(
        self, children: list[Child], week_date: date | str | None = None
    ) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for child in children:
            try:
                result[child.name] = await self.get_timetable_for_child(child, week_date)
            except ForaldreIntraAuthError:
                raise
            except ForaldreIntraError:
                continue  # Some schools do not expose the timetable module.
        return result

    async def get_timetable_for_child(
        self, child: Child, week_date: date | str | None = None
    ) -> dict[str, Any]:
        target = date.fromisoformat(week_date) if isinstance(week_date, str) else week_date
        target = target or date.today()
        monday = target - timedelta(days=target.weekday())
        key = (child.id, monday.isoformat())
        cached = self._timetable_cache.get(key)
        if cached and monotonic() - cached[0] < 15 * 60:
            return cached[1]
        try:
            table = await self.lib.timetable(child.to_lib(), monday)
        except ForaeldreIntraError as err:
            raise _wrap(err) from err
        parsed = timetable_to_legacy(table)
        parsed["barn"] = child.name
        self._timetable_cache[key] = (monotonic(), parsed)
        return parsed

    # Backward-compatible aliases (2.x)
    get_schedules_for_children = get_timetables_for_children
    get_schedule_for_child = get_timetable_for_child
