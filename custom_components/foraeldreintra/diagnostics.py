"""Diagnostics: counts and structure, never credentials or message contents."""

from __future__ import annotations

from typing import Any

from foraeldreintra import __version__ as lib_version

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    CONF_PASSWORD,
    CONF_USERNAME,
    DOMAIN,
    OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
    OPT_SELECTED_CHILDREN,
    OPT_TEACHER_ALIASES,
)

TO_REDACT = {
    CONF_PASSWORD,
    CONF_USERNAME,
    OPT_SELECTED_CHILDREN,
    OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
    OPT_TEACHER_ALIASES,
    "optional_timetable_subjects_by_child",
}


def _children_summary(data: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for index, child in enumerate(data.get("children") or []):
        name = child.get("name")
        out.append(
            {
                "child": f"child_{index + 1}",
                "class_name": child.get("class_name"),
                "homework_items": sum(1 for i in data.get("items") or [] if i.get("barn") == name),
                "has_weekplan": name in (data.get("weeklyplans") or {}),
                "weekplan_week": (data.get("weeklyplans") or {}).get(name, {}).get("week"),
                "weekplan_tasks": len((data.get("weekplan_tasks") or {}).get(name, [])),
                "timetable_lessons": len(
                    (data.get("timetables") or {}).get(name, {}).get("lessons") or []
                ),
            }
        )
    return out


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    data = (coordinator.data if coordinator else None) or {}
    extras = getattr(coordinator, "extras", None)
    extras_data = (extras.data if extras else None) or {}
    names = [c.get("name") for c in data.get("children") or []]

    def per_child(area: str) -> dict[str, int]:
        values = extras_data.get(area) or {}
        return {
            f"child_{names.index(k) + 1}" if k in names else "other": len(v)
            for k, v in values.items()
        }

    return {
        "library_version": lib_version,
        "entry": async_redact_data(
            {"data": dict(entry.data), "options": dict(entry.options)}, TO_REDACT
        ),
        "last_update_success": getattr(coordinator, "last_update_success", None),
        "children": _children_summary(data),
        "extras": {
            "enabled": extras is not None,
            "last_update_success": getattr(extras, "last_update_success", None),
            "messages": per_child("messages"),
            "school_events": per_child("school_events"),
            "monthly_plans": {
                f"child_{names.index(k) + 1}" if k in names else "other": [
                    {
                        "kind": p.get("kind"),
                        "year": p.get("year"),
                        "month": p.get("month"),
                        "days": len(p.get("days") or []),
                        "error": p.get("error"),
                    }
                    for p in v
                ]
                for k, v in (extras_data.get("monthly_plans") or {}).items()
            },
            "errors": len(extras_data.get("errors") or {}),
            "cached_pdfs": len(getattr(extras, "pdfs", {}) or {}),
        },
    }
