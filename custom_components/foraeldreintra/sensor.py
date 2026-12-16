from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util, slugify

from .const import (
    DATA_HOMEWORK_STATUS_STORE,
    DEFAULT_ADD_HOMEWORK_MARKDOWN,
    DEFAULT_ADD_WEEKPLAN_MARKDOWN,
    DEFAULT_INCLUDE_WEEKPLAN_FOCUS,
    DEFAULT_INCLUDE_WEEKPLAN_GENERAL,
    DEFAULT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
    DEFAULT_INCLUDE_WEEKPLAN_SCHEDULE,
    DEFAULT_SHOW_HOMEWORK_SENSORS,
    DEFAULT_SHOW_TIMETABLE_SENSORS,
    DEFAULT_SHOW_WEEKPLAN_FOCUS_SENSORS,
    DEFAULT_SHOW_WEEKPLAN_GENERAL_SENSORS,
    DEFAULT_SHOW_WEEKPLAN_SCHEDULE_SENSORS,
    DEFAULT_SHOW_WEEKPLAN_SENSORS,
    DEFAULT_SUBJECT_ALIASES,
    DEFAULT_TEACHER_ALIASES,
    DEFAULT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
    DOMAIN,
    LEGACY_OPT_OPTIONAL_TIMETABLE_SUBJECTS_BY_CHILD,
    LEGACY_OPT_SHOW_SCHEDULE_SENSORS,
    OPT_ADD_HOMEWORK_MARKDOWN,
    OPT_ADD_WEEKPLAN_MARKDOWN,
    OPT_INCLUDE_WEEKPLAN_FOCUS,
    OPT_INCLUDE_WEEKPLAN_GENERAL,
    OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
    OPT_INCLUDE_WEEKPLAN_SCHEDULE,
    OPT_SELECTED_CHILDREN,
    OPT_SHOW_HOMEWORK_SENSORS,
    OPT_SHOW_MESSAGES,
    OPT_SHOW_MONTHLY_PLANS,
    OPT_SHOW_WEEKPLAN_TASKS,
    OPT_SHOW_TIMETABLE_SENSORS,
    OPT_SHOW_WEEKPLAN_FOCUS_SENSORS,
    OPT_SHOW_WEEKPLAN_GENERAL_SENSORS,
    OPT_SHOW_WEEKPLAN_SCHEDULE_SENSORS,
    OPT_SHOW_WEEKPLAN_SENSORS,
    OPT_SUBJECT_ALIASES,
    OPT_TEACHER_ALIASES,
    OPT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
    OPT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS,
)
from .coordinator import ForaldreIntraCoordinator
from .entity import account_device_info, child_device_info
from .extras import ForaldreIntraExtrasCoordinator
from .decoding import (
    _decode_child_name,
    _decode_display_value,
    _decode_homework_item,
    _decode_weekplan,
)
from .formatting import (
    _apply_timetable_aliases,
    _build_display_title,
    _build_homework_markdown,
    _build_subject_alias_map,
    _build_teacher_alias_map,
    _build_weekplan_markdown,
    _legacy_optional_subjects_to_hidden,
    _parse_keyword_lines,
    _plan_focus_only,
    _plan_general_only,
    _plan_schedule_only,
    _week_short,
)
from .homework_ids import build_homework_id
from .homework_status import HomeworkStatusStore


# ---------------------------------------------------------------------------
# ConfigEntry-dependent helpers
# ---------------------------------------------------------------------------

def _filter_items(
    entry: ConfigEntry,
    items: list[dict[str, Any]],
    child: str | None = None,
) -> list[dict[str, Any]]:
    selected_children: list[str] = [
        _decode_child_name(name) for name in entry.options.get(OPT_SELECTED_CHILDREN, [])
    ]
    selected_set = set(selected_children)

    child = _decode_child_name(child) if child is not None else None

    out: list[dict[str, Any]] = []

    for it in items:
        barn = _decode_child_name(it.get("barn"))

        if selected_children and barn not in selected_set:
            continue
        if child is not None and barn != child:
            continue

        out.append(it)

    out.sort(key=lambda x: ((x.get("dato") or ""), (x.get("barn") or ""), (x.get("fag") or "")))
    return out


def _weekplan_keywords(entry: ConfigEntry) -> list[str]:
    raw_value = entry.options.get(OPT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS)
    user_keywords = _parse_keyword_lines(raw_value)

    seen: set[str] = set()
    result: list[str] = []

    for item in user_keywords:
        normalized = item.strip().lower()
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)

    return result


def _derive_homework_from_weekplans(
    entry: ConfigEntry,
    data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Homework found in the weekly plans (rules, optionally AI) as homework items."""
    enabled = bool(
        entry.options.get(
            OPT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
            DEFAULT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
        )
    )
    if not enabled:
        return []

    derived: list[dict[str, Any]] = []
    for child_name, tasks in ((data or {}).get("weekplan_tasks") or {}).items():
        for task in tasks or []:
            if task.get("type") != "homework" or not task.get("dato"):
                continue
            derived.append(
                {
                    "barn": _decode_child_name(child_name),
                    "dato": task["dato"],
                    "fag": task.get("fag") or "Ukendt",
                    "tekst": task.get("tekst") or "",
                    "links": [],
                    "source": "weekplan",
                    "derived": True,
                    "title": "Ugeplan",
                    "kilde": task.get("kilde"),
                }
            )
    derived = [_decode_homework_item(item) for item in derived]
    derived.sort(
        key=lambda x: ((x.get("dato") or ""), (x.get("barn") or ""), (x.get("fag") or ""))
    )
    return derived


def _merge_homework_items(
    entry: ConfigEntry,
    data: dict[str, Any],
) -> list[dict[str, Any]]:
    base_items = [_decode_homework_item(item) for item in list((data or {}).get("items", []) or [])]
    return base_items + _derive_homework_from_weekplans(entry, data or {})


def _get_status_store(hass: HomeAssistant, entry: ConfigEntry) -> HomeworkStatusStore | None:
    domain_data = hass.data.get(DOMAIN, {})
    status_store_map = domain_data.get(DATA_HOMEWORK_STATUS_STORE, {})
    if not isinstance(status_store_map, dict):
        return None
    store = status_store_map.get(entry.entry_id)
    return store if isinstance(store, HomeworkStatusStore) else None


def _decorate_homework_items(
    hass: HomeAssistant,
    entry: ConfigEntry,
    items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    status_store = _get_status_store(hass, entry)
    decorated: list[dict[str, Any]] = []

    for item in items:
        normalized = _decode_homework_item(dict(item))

        homework_id = build_homework_id(
            child_name=(normalized.get("barn") or ""),
            date_text=(normalized.get("dato") or ""),
            subject=(normalized.get("fag") or ""),
            title=(normalized.get("title") or ""),
            description=(normalized.get("tekst") or ""),
            source=(normalized.get("source") or "homework"),
        )

        completed = status_store.is_completed(homework_id) if status_store else False
        if status_store and not completed:
            legacy_homework_id = build_homework_id(
                child_name=(normalized.get("barn") or "").replace(" ", "_"),
                date_text=(normalized.get("dato") or ""),
                subject=(normalized.get("fag") or ""),
                title=(normalized.get("title") or ""),
                description=(normalized.get("tekst") or ""),
                source=(normalized.get("source") or "homework"),
            )
            completed = status_store.is_completed(legacy_homework_id)

        normalized["homework_id"] = homework_id
        normalized["completed"] = completed

        decorated.append(normalized)

    return decorated


# ---------------------------------------------------------------------------
# HA entry point
# ---------------------------------------------------------------------------

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: ForaldreIntraCoordinator = hass.data[DOMAIN][entry.entry_id]
    data = coordinator.data or {}
    children = [_decode_child_name(c.get("name")) for c in data.get("children", []) if c.get("name")]
    selected_children: list[str] = [
        _decode_child_name(name)
        for name in entry.options.get(OPT_SELECTED_CHILDREN, children)
    ]

    entities: list[SensorEntity] = []

    show_homework = bool(entry.options.get(OPT_SHOW_HOMEWORK_SENSORS, DEFAULT_SHOW_HOMEWORK_SENSORS))
    show_timetable = bool(
        entry.options.get(
            OPT_SHOW_TIMETABLE_SENSORS,
            entry.options.get(
                LEGACY_OPT_SHOW_SCHEDULE_SENSORS,
                DEFAULT_SHOW_TIMETABLE_SENSORS,
            ),
        )
    )
    show_weekplan = bool(entry.options.get(OPT_SHOW_WEEKPLAN_SENSORS, DEFAULT_SHOW_WEEKPLAN_SENSORS))
    show_weekplan_general_sensors = bool(
        entry.options.get(OPT_SHOW_WEEKPLAN_GENERAL_SENSORS, DEFAULT_SHOW_WEEKPLAN_GENERAL_SENSORS)
    )
    show_weekplan_focus_sensors = bool(
        entry.options.get(OPT_SHOW_WEEKPLAN_FOCUS_SENSORS, DEFAULT_SHOW_WEEKPLAN_FOCUS_SENSORS)
    )
    show_weekplan_schedule_sensors = bool(
        entry.options.get(OPT_SHOW_WEEKPLAN_SCHEDULE_SENSORS, DEFAULT_SHOW_WEEKPLAN_SCHEDULE_SENSORS)
    )

    if show_homework:
        entities.append(ForaeldreIntraAllHomeworkSensor(hass, coordinator, entry))

    for child_name in children:
        if selected_children and child_name not in set(selected_children):
            continue

        if show_homework:
            entities.append(ForaeldreIntraChildHomeworkSensor(hass, coordinator, entry, child_name))

        if show_timetable:
            entities.append(ForaeldreIntraChildTimetableSensor(coordinator, entry, child_name))

        if show_weekplan:
            entities.append(ForaeldreIntraChildWeekplanSensor(coordinator, entry, child_name))

        if show_weekplan_general_sensors:
            entities.append(ForaeldreIntraChildWeekplanGeneralSensor(coordinator, entry, child_name))

        if show_weekplan_focus_sensors:
            entities.append(ForaeldreIntraChildWeekplanFocusSensor(coordinator, entry, child_name))

        if show_weekplan_schedule_sensors:
            entities.append(ForaeldreIntraChildWeekplanScheduleSensor(coordinator, entry, child_name))

        if entry.options.get(OPT_SHOW_WEEKPLAN_TASKS, True):
            entities.append(WeekplanTasksSensor(coordinator, entry, child_name))

        extras = getattr(coordinator, "extras", None)
        if extras is not None:
            if entry.options.get(OPT_SHOW_MESSAGES, True):
                entities.append(MessagesSensor(extras, entry, child_name))
            if entry.options.get(OPT_SHOW_MONTHLY_PLANS, True):
                entities.append(MonthlyPlanSensor(extras, entry, child_name))

    async_add_entities(entities)


# ---------------------------------------------------------------------------
# Sensor entity classes
# ---------------------------------------------------------------------------

class ForaeldreIntraBaseSensor(CoordinatorEntity[ForaldreIntraCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: ForaldreIntraCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    @property
    def device_info(self) -> DeviceInfo:
        child = getattr(self, "_child", None)
        if child:
            return child_device_info(self._entry, child)
        return account_device_info(self._entry)

    def _subject_alias_map(self) -> dict[str, str]:
        raw = self._entry.options.get(OPT_SUBJECT_ALIASES, DEFAULT_SUBJECT_ALIASES)
        return _build_subject_alias_map(raw)

    def _teacher_alias_map(self) -> dict[str, str]:
        raw = self._entry.options.get(OPT_TEACHER_ALIASES, DEFAULT_TEACHER_ALIASES)
        return _build_teacher_alias_map(raw)


class ForaeldreIntraAllHomeworkSensor(ForaeldreIntraBaseSensor):
    _attr_translation_key = "homework_all"
    _attr_icon = "mdi:book-open-page-variant"

    def __init__(self, hass: HomeAssistant, coordinator: ForaldreIntraCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._hass = hass
        self._attr_unique_id = f"{entry.entry_id}_homework_all"

    @property
    def native_value(self) -> int:
        items = _merge_homework_items(self._entry, self.coordinator.data or {})
        items = _decorate_homework_items(self._hass, self._entry, items)
        return len(_filter_items(self._entry, items, child=None))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        items = _merge_homework_items(self._entry, self.coordinator.data or {})
        items = _decorate_homework_items(self._hass, self._entry, items)
        filtered = _filter_items(self._entry, items, child=None)

        attrs: dict[str, Any] = {"items": filtered}
        if bool(self._entry.options.get(OPT_ADD_HOMEWORK_MARKDOWN, DEFAULT_ADD_HOMEWORK_MARKDOWN)):
            attrs["markdown"] = _build_homework_markdown(filtered)
        return attrs


class ForaeldreIntraChildHomeworkSensor(ForaeldreIntraBaseSensor):
    _attr_icon = "mdi:book-account"

    def __init__(self, hass: HomeAssistant, coordinator: ForaldreIntraCoordinator, entry: ConfigEntry, child_name: str) -> None:
        super().__init__(coordinator, entry)
        self._hass = hass
        self._child = _decode_child_name(child_name)
        self._attr_translation_key = "homework"
        self._attr_unique_id = f"{entry.entry_id}_homework_{slugify(self._child)}"

    @property
    def native_value(self) -> int:
        items = _merge_homework_items(self._entry, self.coordinator.data or {})
        items = _decorate_homework_items(self._hass, self._entry, items)
        return len(_filter_items(self._entry, items, child=self._child))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        items = _merge_homework_items(self._entry, self.coordinator.data or {})
        items = _decorate_homework_items(self._hass, self._entry, items)
        filtered = _filter_items(self._entry, items, child=self._child)

        klasse = next(
            (
                c.get("class_name")
                for c in (self.coordinator.data or {}).get("children", [])
                if _decode_child_name(c.get("name") or "") == self._child
            ),
            None,
        )
        attrs: dict[str, Any] = {
            "items": filtered,
            "barn": self._child,
            "klasse": klasse,
            "weekplan_derived_homework_enabled": bool(
                self._entry.options.get(
                    OPT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
                    DEFAULT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
                )
            ),
            "weekplan_derived_homework_keywords": _weekplan_keywords(self._entry),
        }
        if bool(self._entry.options.get(OPT_ADD_HOMEWORK_MARKDOWN, DEFAULT_ADD_HOMEWORK_MARKDOWN)):
            attrs["markdown"] = _build_homework_markdown(filtered)
        return attrs


class ForaeldreIntraChildTimetableSensor(ForaeldreIntraBaseSensor):
    _attr_icon = "mdi:calendar-clock"
    # Keep the complete live timetable available to dashboards/templates, but
    # do not duplicate the large payload in Recorder on every coordinator update.
    _unrecorded_attributes = frozenset({"days", "lessons"})

    def __init__(self, coordinator: ForaldreIntraCoordinator, entry: ConfigEntry, child_name: str) -> None:
        super().__init__(coordinator, entry)
        self._child = _decode_child_name(child_name)
        self._attr_translation_key = "timetable"
        self._attr_unique_id = f"{entry.entry_id}_schedule_{slugify(self._child)}"

    def _get_timetable(self) -> dict[str, Any]:
        timetables = {
            _decode_child_name(name): dict(timetable or {})
            for name, timetable in ((self.coordinator.data or {}).get("timetables", {}) or {}).items()
        }
        timetable = timetables.get(self._child, {})
        if OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD in self._entry.options:
            hidden_by_child = self._entry.options[OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD]
        else:
            legacy = self._entry.options.get(
                LEGACY_OPT_OPTIONAL_TIMETABLE_SUBJECTS_BY_CHILD,
                DEFAULT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
            )
            hidden_by_child = (
                _legacy_optional_subjects_to_hidden(legacy)
                if isinstance(legacy, dict)
                else {}
            )
        return _apply_timetable_aliases(
            timetable,
            self._subject_alias_map(),
            self._teacher_alias_map(),
            self._child,
            hidden_by_child if isinstance(hidden_by_child, dict) else {},
        )

    @property
    def native_value(self) -> str:
        return _week_short(self._get_timetable().get("week")) or "ingen"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        timetable = self._get_timetable()
        return {
            "barn": self._child,
            "title": _decode_display_value(timetable.get("title")) or "Skoleskema",
            "week": _week_short(timetable.get("week")),
            "week_start": timetable.get("week_start"),
            "url": timetable.get("url"),
            "lessons": timetable.get("lessons", []),
            "days": timetable.get("days", []),
        }


class ForaeldreIntraChildWeekplanSensor(ForaeldreIntraBaseSensor):
    _attr_icon = "mdi:calendar-text"

    def __init__(self, coordinator: ForaldreIntraCoordinator, entry: ConfigEntry, child_name: str) -> None:
        super().__init__(coordinator, entry)
        self._child = _decode_child_name(child_name)
        self._attr_translation_key = "weekplan"
        self._attr_unique_id = f"{entry.entry_id}_weekplan_{slugify(self._child)}"

    def _get_plan(self) -> dict[str, Any]:
        weeklyplans = {
            _decode_child_name(name): _decode_weekplan(plan or {})
            for name, plan in ((self.coordinator.data or {}).get("weeklyplans", {}) or {}).items()
        }
        return weeklyplans.get(self._child, {})

    @property
    def native_value(self) -> str:
        return _week_short(self._get_plan().get("week")) or "ingen"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        plan = dict(self._get_plan())

        include_general = bool(self._entry.options.get(OPT_INCLUDE_WEEKPLAN_GENERAL, DEFAULT_INCLUDE_WEEKPLAN_GENERAL))
        include_focus = bool(self._entry.options.get(OPT_INCLUDE_WEEKPLAN_FOCUS, DEFAULT_INCLUDE_WEEKPLAN_FOCUS))
        include_schedule = bool(self._entry.options.get(OPT_INCLUDE_WEEKPLAN_SCHEDULE, DEFAULT_INCLUDE_WEEKPLAN_SCHEDULE))
        add_markdown = bool(self._entry.options.get(OPT_ADD_WEEKPLAN_MARKDOWN, DEFAULT_ADD_WEEKPLAN_MARKDOWN))

        items = plan.get("items", [])
        days = plan.get("days", [])

        filtered_days = []
        for day in days:
            new_day = dict(day)
            if not include_focus:
                new_day["lesson_plans"] = []
            if not include_schedule:
                new_day["schedule"] = []

            if new_day.get("lesson_plans") or new_day.get("schedule"):
                filtered_days.append(new_day)

        filtered_items = items if include_general else [x for x in items if x.get("type") != "general"]

        attrs: dict[str, Any] = {
            "barn": self._child,
            "title": _build_display_title(plan),
            "week": _week_short(plan.get("week")),
            "url": plan.get("url"),
            "class_or_group": _decode_display_value(plan.get("class_or_group")) or "",
            "items": filtered_items,
            "days": filtered_days,
        }

        if add_markdown:
            attrs["markdown"] = _build_weekplan_markdown(
                {
                    "title": plan.get("title"),
                    "week": plan.get("week"),
                    "class_or_group": plan.get("class_or_group"),
                    "items": filtered_items,
                    "days": filtered_days,
                },
                include_general=include_general,
                include_focus=include_focus,
                include_schedule=include_schedule,
                alias_map=self._subject_alias_map(),
            )

        return attrs


class ForaeldreIntraChildWeekplanGeneralSensor(ForaeldreIntraBaseSensor):
    _attr_icon = "mdi:text-box-outline"

    def __init__(self, coordinator: ForaldreIntraCoordinator, entry: ConfigEntry, child_name: str) -> None:
        super().__init__(coordinator, entry)
        self._child = _decode_child_name(child_name)
        self._attr_translation_key = "weekplan_general"
        self._attr_unique_id = f"{entry.entry_id}_weekplan_general_{slugify(self._child)}"

    def _get_raw_plan(self) -> dict[str, Any]:
        weeklyplans = {
            _decode_child_name(name): _decode_weekplan(plan or {})
            for name, plan in ((self.coordinator.data or {}).get("weeklyplans", {}) or {}).items()
        }
        return dict(weeklyplans.get(self._child, {}) or {})

    @property
    def native_value(self) -> str:
        return _week_short(self._get_raw_plan().get("week")) or "ingen"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        raw_plan = self._get_raw_plan()
        plan = _plan_general_only(raw_plan)

        attrs: dict[str, Any] = {
            "barn": self._child,
            "title": _build_display_title(raw_plan),
            "week": _week_short(raw_plan.get("week")),
            "url": plan.get("url"),
            "class_or_group": _decode_display_value(plan.get("class_or_group")) or "",
            "items": plan.get("items", []),
            "days": [],
        }

        if bool(self._entry.options.get(OPT_ADD_WEEKPLAN_MARKDOWN, DEFAULT_ADD_WEEKPLAN_MARKDOWN)):
            attrs["markdown"] = _build_weekplan_markdown(
                {
                    "title": raw_plan.get("title"),
                    "week": raw_plan.get("week"),
                    "class_or_group": raw_plan.get("class_or_group"),
                    "items": plan.get("items", []),
                    "days": [],
                },
                include_general=True,
                include_focus=False,
                include_schedule=False,
                alias_map=self._subject_alias_map(),
            )

        return attrs


class ForaeldreIntraChildWeekplanFocusSensor(ForaeldreIntraBaseSensor):
    _attr_icon = "mdi:target-text"

    def __init__(self, coordinator: ForaldreIntraCoordinator, entry: ConfigEntry, child_name: str) -> None:
        super().__init__(coordinator, entry)
        self._child = _decode_child_name(child_name)
        self._attr_translation_key = "weekplan_focus"
        self._attr_unique_id = f"{entry.entry_id}_weekplan_focus_{slugify(self._child)}"

    def _get_raw_plan(self) -> dict[str, Any]:
        weeklyplans = {
            _decode_child_name(name): _decode_weekplan(plan or {})
            for name, plan in ((self.coordinator.data or {}).get("weeklyplans", {}) or {}).items()
        }
        return dict(weeklyplans.get(self._child, {}) or {})

    @property
    def native_value(self) -> str:
        return _week_short(self._get_raw_plan().get("week")) or "ingen"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        raw_plan = self._get_raw_plan()
        plan = _plan_focus_only(raw_plan)

        attrs: dict[str, Any] = {
            "barn": self._child,
            "title": _build_display_title(raw_plan),
            "week": _week_short(raw_plan.get("week")),
            "url": plan.get("url"),
            "class_or_group": _decode_display_value(plan.get("class_or_group")) or "",
            "items": [],
            "days": plan.get("days", []),
        }

        if bool(self._entry.options.get(OPT_ADD_WEEKPLAN_MARKDOWN, DEFAULT_ADD_WEEKPLAN_MARKDOWN)):
            attrs["markdown"] = _build_weekplan_markdown(
                {
                    "title": raw_plan.get("title"),
                    "week": raw_plan.get("week"),
                    "class_or_group": raw_plan.get("class_or_group"),
                    "items": [],
                    "days": plan.get("days", []),
                },
                include_general=False,
                include_focus=True,
                include_schedule=False,
                alias_map=self._subject_alias_map(),
            )

        return attrs


class ForaeldreIntraChildWeekplanScheduleSensor(ForaeldreIntraBaseSensor):
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator: ForaldreIntraCoordinator, entry: ConfigEntry, child_name: str) -> None:
        super().__init__(coordinator, entry)
        self._child = _decode_child_name(child_name)
        self._attr_translation_key = "weekplan_schedule"
        self._attr_unique_id = f"{entry.entry_id}_weekplan_schedule_{slugify(self._child)}"

    def _get_raw_plan(self) -> dict[str, Any]:
        weeklyplans = {
            _decode_child_name(name): _decode_weekplan(plan or {})
            for name, plan in ((self.coordinator.data or {}).get("weeklyplans", {}) or {}).items()
        }
        return dict(weeklyplans.get(self._child, {}) or {})

    @property
    def native_value(self) -> str:
        return _week_short(self._get_raw_plan().get("week")) or "ingen"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        raw_plan = self._get_raw_plan()
        plan = _plan_schedule_only(raw_plan)

        attrs: dict[str, Any] = {
            "barn": self._child,
            "title": _build_display_title(raw_plan),
            "week": _week_short(raw_plan.get("week")),
            "url": plan.get("url"),
            "class_or_group": _decode_display_value(plan.get("class_or_group")) or "",
            "items": [],
            "days": plan.get("days", []),
        }

        if bool(self._entry.options.get(OPT_ADD_WEEKPLAN_MARKDOWN, DEFAULT_ADD_WEEKPLAN_MARKDOWN)):
            attrs["markdown"] = _build_weekplan_markdown(
                {
                    "title": raw_plan.get("title"),
                    "week": raw_plan.get("week"),
                    "class_or_group": raw_plan.get("class_or_group"),
                    "items": [],
                    "days": plan.get("days", []),
                },
                include_general=False,
                include_focus=False,
                include_schedule=True,
                alias_map=self._subject_alias_map(),
            )

        return attrs


# ---------------------------------------------------------------------------
# 3.0: weekplan tasks, messages and monthly plans
# ---------------------------------------------------------------------------


class WeekplanTasksSensor(ForaeldreIntraBaseSensor):
    """Homework and reminders found in the child's weekly plan."""

    _attr_has_entity_name = True
    _attr_translation_key = "weekplan_tasks"
    _attr_icon = "mdi:clipboard-text-clock"
    _unrecorded_attributes = frozenset({"tasks", "homework", "reminders"})

    def __init__(
        self, coordinator: ForaldreIntraCoordinator, entry: ConfigEntry, child_name: str
    ) -> None:
        super().__init__(coordinator, entry)
        self._child = _decode_child_name(child_name)
        self._attr_unique_id = f"{entry.entry_id}_weekplan_tasks_{slugify(self._child)}"

    def _tasks(self) -> list[dict[str, Any]]:
        all_tasks = (self.coordinator.data or {}).get("weekplan_tasks") or {}
        today = dt_util.now().date().isoformat()
        return [t for t in all_tasks.get(self._child, []) if not t.get("dato") or t["dato"] >= today]

    @property
    def native_value(self) -> int:
        return len(self._tasks())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        tasks = self._tasks()
        week = next((t.get("uge") for t in tasks if t.get("uge")), None)
        return {
            "barn": self._child,
            "uge": week,
            "tasks": tasks,
            "homework": [t for t in tasks if t["type"] == "homework"],
            "reminders": [t for t in tasks if t["type"] == "reminder"],
        }


class _ExtrasSensor(CoordinatorEntity[ForaldreIntraExtrasCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _key = ""

    def __init__(
        self, coordinator: ForaldreIntraExtrasCoordinator, entry: ConfigEntry, child_name: str
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._child = _decode_child_name(child_name)
        self._attr_unique_id = f"{entry.entry_id}_{self._key}_{slugify(self._child)}"
        self._attr_device_info = child_device_info(entry, self._child)

    def _area(self, key: str) -> list[dict[str, Any]]:
        return list(((self.coordinator.data or {}).get(key) or {}).get(self._child, []))


class MessagesSensor(_ExtrasSensor):
    """Number of unread message threads; the newest threads as attributes."""

    _key = "messages"
    _attr_translation_key = "messages"
    _attr_icon = "mdi:email-outline"
    _unrecorded_attributes = frozenset({"conversations"})

    @property
    def native_value(self) -> int:
        return sum(1 for c in self._area("messages") if c.get("is_unread"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        conversations = self._area("messages")
        newest = conversations[0] if conversations else {}
        return {
            "barn": self._child,
            "seneste_emne": newest.get("subject"),
            "seneste_afsender": newest.get("sender"),
            "seneste_dato": newest.get("date_text"),
            "conversations": conversations,
        }


def _plan_day(plans: list[dict[str, Any]], day_iso: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for plan in plans:
        for day in plan.get("days") or []:
            if day.get("date") == day_iso and (day.get("activities") or day.get("extra")):
                out.append(
                    {
                        "kind": plan.get("kind"),
                        "activities": day.get("activities") or [],
                        "extra": day.get("extra") or [],
                    }
                )
    return out


def _day_summary(entries: list[dict[str, Any]]) -> str:
    parts = []
    for e in entries:
        text = ", ".join(e["activities"]) or ", ".join(e["extra"])
        if text:
            parts.append(f"{e['kind']}: {text}")
    return " · ".join(parts)


class MonthlyPlanSensor(_ExtrasSensor):
    """Today's activity from the monthly plans (SFO, klub, café); full plans as attributes."""

    _key = "monthly_plan"
    _attr_translation_key = "monthly_plan"
    _attr_icon = "mdi:calendar-month-outline"
    _unrecorded_attributes = frozenset({"plans", "upcoming"})

    @property
    def native_value(self) -> str | None:
        plans = self._area("monthly_plans")
        if not plans:
            return None
        summary = _day_summary(_plan_day(plans, dt_util.now().date().isoformat()))
        return (summary or "Intet planlagt")[:255]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        plans = self._area("monthly_plans")
        today = dt_util.now().date()
        upcoming: list[dict[str, Any]] = []
        for offset in range(0, 14):
            day = today + timedelta(days=offset)
            entries = _plan_day(plans, day.isoformat())
            if entries:
                upcoming.append({"date": day.isoformat(), "entries": entries})
        return {
            "barn": self._child,
            "i_dag": _day_summary(_plan_day(plans, today.isoformat())) or None,
            "i_morgen": _day_summary(
                _plan_day(plans, (today + timedelta(days=1)).isoformat())
            )
            or None,
            "pdfs": [
                {
                    "kind": p.get("kind"),
                    "title": p.get("title"),
                    "year": p.get("year"),
                    "month": p.get("month"),
                    "file_name": p.get("file_name"),
                    "pdf_path": p.get("pdf_path"),
                }
                for p in plans
            ],
            "upcoming": upcoming,
            "plans": plans,
        }
