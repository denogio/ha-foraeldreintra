from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .api import Child, ForaldreIntraError
from .const import (
    DEFAULT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
    DEFAULT_SHOW_TIMETABLE_CALENDARS,
    DEFAULT_SUBJECT_ALIASES,
    DEFAULT_TEACHER_ALIASES,
    DOMAIN,
    LEGACY_OPT_OPTIONAL_TIMETABLE_SUBJECTS_BY_CHILD,
    LEGACY_OPT_SHOW_SCHEDULE_CALENDARS,
    OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
    OPT_SELECTED_CHILDREN,
    OPT_SHOW_MONTHLY_PLANS,
    OPT_SHOW_SCHOOL_CALENDAR,
    OPT_SHOW_TIMETABLE_CALENDARS,
    OPT_SUBJECT_ALIASES,
    OPT_TEACHER_ALIASES,
)
from .coordinator import ForaldreIntraCoordinator
from .entity import child_device_info
from .extras import ForaldreIntraExtrasCoordinator
from .decoding import _decode_child_name, _decode_display_value
from .formatting import (
    _apply_timetable_aliases,
    _build_subject_alias_map,
    _build_teacher_alias_map,
    _legacy_optional_subjects_to_hidden,
)

_LOCAL_TIMEZONE = ZoneInfo("Europe/Copenhagen")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up timetable, school-calendar and monthly-plan calendars per selected child."""
    show_timetable = bool(
        entry.options.get(
            OPT_SHOW_TIMETABLE_CALENDARS,
            entry.options.get(
                LEGACY_OPT_SHOW_SCHEDULE_CALENDARS,
                DEFAULT_SHOW_TIMETABLE_CALENDARS,
            ),
        )
    )

    coordinator: ForaldreIntraCoordinator = hass.data[DOMAIN][entry.entry_id]
    children = [
        Child(
            id=str(child["id"]),
            name=_decode_child_name(child["name"]),
            path_name=str(child.get("path_name") or "") or None,
        )
        for child in (coordinator.data or {}).get("children", [])
        if child.get("id") and child.get("name")
    ]
    selected_children = {
        _decode_child_name(name)
        for name in entry.options.get(
            OPT_SELECTED_CHILDREN,
            [_decode_child_name(child.name) for child in children],
        )
    }

    wanted = [
        child
        for child in children
        if not selected_children or _decode_child_name(child.name) in selected_children
    ]
    entities: list[CalendarEntity] = []
    if show_timetable:
        entities += [ForaeldreIntraTimetableCalendar(coordinator, entry, child) for child in wanted]
    extras = getattr(coordinator, "extras", None)
    if extras is not None:
        if entry.options.get(OPT_SHOW_SCHOOL_CALENDAR, True):
            entities += [SchoolEventsCalendar(extras, entry, child) for child in wanted]
        if entry.options.get(OPT_SHOW_MONTHLY_PLANS, True):
            entities += [MonthlyPlanCalendar(extras, entry, child) for child in wanted]
    async_add_entities(entities)


def _as_local_datetime(value: date | datetime) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=_LOCAL_TIMEZONE)
        return value.astimezone(_LOCAL_TIMEZONE)
    return datetime.combine(value, time.min, tzinfo=_LOCAL_TIMEZONE)


def _timetable_events(
    timetable: dict[str, Any],
    child_name: str,
    subject_aliases: dict[str, str] | None = None,
    teacher_aliases: dict[str, str] | None = None,
    hidden_subjects_by_child: dict[str, Any] | None = None,
) -> list[CalendarEvent]:
    translated = _apply_timetable_aliases(
        timetable,
        subject_aliases or {},
        teacher_aliases or {},
        child_name,
        hidden_subjects_by_child,
    )
    events: list[CalendarEvent] = []
    for lesson in translated.get("lessons", []) or []:
        try:
            lesson_date = date.fromisoformat(str(lesson["date"]))
            start_time = time.fromisoformat(str(lesson["start"]))
            end_time = time.fromisoformat(str(lesson["end"]))
        except (KeyError, TypeError, ValueError):
            continue

        subject = _decode_display_value(lesson.get("subject")) or "Lektion"
        has_substitute = bool(lesson.get("has_substitute"))
        summary = f"{subject} (vikar)" if has_substitute else subject

        description_lines = [f"Barn: {child_name}"]
        teacher = _decode_display_value(lesson.get("teacher"))
        room = _decode_display_value(lesson.get("room"))
        if teacher:
            description_lines.append(f"Lærer: {teacher}")
        if room:
            description_lines.append(f"Lokale: {room}")
        substitute_text = _decode_display_value(lesson.get("substitute_text"))
        if substitute_text:
            description_lines.append(substitute_text)

        events.append(
            CalendarEvent(
                summary=summary,
                start=datetime.combine(lesson_date, start_time, tzinfo=_LOCAL_TIMEZONE),
                end=datetime.combine(lesson_date, end_time, tzinfo=_LOCAL_TIMEZONE),
                description="\n".join(description_lines),
            )
        )

    return sorted(events, key=lambda event: event.start)


class ForaeldreIntraTimetableCalendar(
    CoordinatorEntity[ForaldreIntraCoordinator],
    CalendarEntity,
):
    """A Home Assistant calendar backed by SkoleIntra's timetable endpoint."""

    _attr_icon = "mdi:calendar-school"

    def __init__(
        self,
        coordinator: ForaldreIntraCoordinator,
        entry: ConfigEntry,
        child: Child,
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._child = child
        self._child_display_name = _decode_child_name(child.name) or child.name
        self._attr_has_entity_name = True
        self._attr_translation_key = "timetable"
        self._attr_device_info = child_device_info(entry, self._child_display_name)
        self._attr_unique_id = f"{entry.entry_id}_calendar_{slugify(self._child_display_name)}"

    def _subject_aliases(self) -> dict[str, str]:
        return _build_subject_alias_map(
            self._entry.options.get(OPT_SUBJECT_ALIASES, DEFAULT_SUBJECT_ALIASES)
        )

    def _teacher_aliases(self) -> dict[str, str]:
        return _build_teacher_alias_map(
            self._entry.options.get(OPT_TEACHER_ALIASES, DEFAULT_TEACHER_ALIASES)
        )

    def _hidden_subjects_by_child(self) -> dict[str, Any]:
        if OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD in self._entry.options:
            value = self._entry.options[OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD]
            return value if isinstance(value, dict) else {}

        legacy = self._entry.options.get(
            LEGACY_OPT_OPTIONAL_TIMETABLE_SUBJECTS_BY_CHILD,
            DEFAULT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
        )
        return (
            _legacy_optional_subjects_to_hidden(legacy)
            if isinstance(legacy, dict)
            else {}
        )

    def _current_timetable(self) -> dict[str, Any]:
        timetables = (self.coordinator.data or {}).get("timetables", {}) or {}
        for name, timetable in timetables.items():
            if _decode_child_name(name) == self._child_display_name:
                return dict(timetable or {})
        return {}

    @property
    def event(self) -> CalendarEvent | None:
        """Return the current or next event from the coordinator's current week."""
        now = datetime.now(_LOCAL_TIMEZONE)
        return next(
            (
                event
                for event in _timetable_events(
                    self._current_timetable(),
                    self._child_display_name,
                    self._subject_aliases(),
                    self._teacher_aliases(),
                    self._hidden_subjects_by_child(),
                )
                if _as_local_datetime(event.end) > now
            ),
            None,
        )

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return lessons in the date range requested by Home Assistant."""
        range_start = _as_local_datetime(start_date)
        range_end = _as_local_datetime(end_date)
        monday = range_start.date() - timedelta(days=range_start.weekday())
        events: list[CalendarEvent] = []

        while datetime.combine(monday, time.min, tzinfo=_LOCAL_TIMEZONE) < range_end:
            try:
                timetable = await self.coordinator.client.get_timetable_for_child(
                    self._child,
                    monday,
                )
            except ForaldreIntraError:
                monday += timedelta(days=7)
                continue

            events.extend(
                _timetable_events(
                    timetable,
                    self._child_display_name,
                    self._subject_aliases(),
                    self._teacher_aliases(),
                    self._hidden_subjects_by_child(),
                )
            )
            monday += timedelta(days=7)

        return [
            event
            for event in sorted(events, key=lambda item: item.start)
            if _as_local_datetime(event.end) > range_start
            and _as_local_datetime(event.start) < range_end
        ]


# ---------------------------------------------------------------------------
# 3.0: school calendar (skolekalender) and monthly plans (SFO/klub/café)
# ---------------------------------------------------------------------------


def _all_day_end(start: date, end: datetime) -> date:
    """SkoleIntra ends all-day events either at 00:00 next day or at 23:55 the same day."""
    end_day = end.date() if end.time() == time.min else end.date() + timedelta(days=1)
    return max(end_day, start + timedelta(days=1))


def school_events(raw_events: list[dict[str, Any]], child_name: str) -> list[CalendarEvent]:
    events: list[CalendarEvent] = []
    for raw in raw_events or []:
        try:
            start = _as_local_datetime(datetime.fromisoformat(str(raw["start"])))
            end = _as_local_datetime(datetime.fromisoformat(str(raw.get("end") or raw["start"])))
        except (KeyError, TypeError, ValueError):
            continue
        description = "\n".join(
            line
            for line in (
                raw.get("description") or "",
                f"Lokation: {raw['location']}" if raw.get("location") else "",
                f"Oprettet af: {raw['author']}" if raw.get("author") else "",
                f"Barn: {child_name}",
            )
            if line
        )
        if raw.get("all_day"):
            events.append(
                CalendarEvent(
                    summary=raw.get("title") or "Skolebegivenhed",
                    start=start.date(),
                    end=_all_day_end(start.date(), end),
                    description=description,
                    location=raw.get("location") or None,
                    uid=raw.get("id") or None,
                )
            )
        else:
            events.append(
                CalendarEvent(
                    summary=raw.get("title") or "Skolebegivenhed",
                    start=start,
                    end=max(end, start + timedelta(minutes=1)),
                    description=description,
                    location=raw.get("location") or None,
                    uid=raw.get("id") or None,
                )
            )
    return sorted(events, key=lambda e: _as_local_datetime(e.start))


def monthly_plan_events(plans: list[dict[str, Any]], child_name: str) -> list[CalendarEvent]:
    events: list[CalendarEvent] = []
    for plan in plans or []:
        kind = plan.get("kind") or "Månedsplan"
        for day in plan.get("days") or []:
            try:
                day_date = date.fromisoformat(str(day["date"]))
            except (KeyError, TypeError, ValueError):
                continue
            activities = [a for a in day.get("activities") or [] if a]
            extra = [e for e in day.get("extra") or [] if e]
            if not activities and not extra:
                continue
            summary = f"{kind}: {activities[0]}" if activities else f"{kind}: {', '.join(extra)}"
            lines = activities[1:] if activities else []
            if extra and activities:
                lines.append("Fødselsdag: " + ", ".join(extra))
            lines.append(f"Barn: {child_name}")
            events.append(
                CalendarEvent(
                    summary=summary,
                    start=day_date,
                    end=day_date + timedelta(days=1),
                    description="\n".join(lines),
                    uid=f"{kind}-{day_date.isoformat()}",
                )
            )
    return sorted(events, key=lambda e: _as_local_datetime(e.start))


class _ExtrasCalendar(CoordinatorEntity[ForaldreIntraExtrasCoordinator], CalendarEntity):
    _attr_has_entity_name = True
    _key = ""

    def __init__(
        self, coordinator: ForaldreIntraExtrasCoordinator, entry: ConfigEntry, child: Child
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._child = child
        self._child_name = _decode_child_name(child.name)
        self._attr_unique_id = f"{entry.entry_id}_{self._key}_{slugify(self._child_name)}"
        self._attr_device_info = child_device_info(entry, self._child_name)

    def _events(self) -> list[CalendarEvent]:
        raise NotImplementedError

    @property
    def event(self) -> CalendarEvent | None:
        now = datetime.now(_LOCAL_TIMEZONE)
        return next(
            (e for e in self._events() if _as_local_datetime(e.end) > now),
            None,
        )

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        range_start = _as_local_datetime(start_date)
        range_end = _as_local_datetime(end_date)
        return [
            e
            for e in self._events()
            if _as_local_datetime(e.end) > range_start and _as_local_datetime(e.start) < range_end
        ]


class SchoolEventsCalendar(_ExtrasCalendar):
    _key = "school_calendar"
    _attr_translation_key = "school_calendar"
    _attr_icon = "mdi:calendar-star"

    def _events(self) -> list[CalendarEvent]:
        raw = ((self.coordinator.data or {}).get("school_events") or {}).get(self._child_name, [])
        return school_events(raw, self._child_name)


class MonthlyPlanCalendar(_ExtrasCalendar):
    _key = "monthly_plan_calendar"
    _attr_translation_key = "monthly_plan_calendar"
    _attr_icon = "mdi:calendar-month"

    def _events(self) -> list[CalendarEvent]:
        raw = ((self.coordinator.data or {}).get("monthly_plans") or {}).get(self._child_name, [])
        return monthly_plan_events(raw, self._child_name)
