"""Homework and reminders extracted from weekly plans.

Rules from the library run first. Optionally an AI Task entity (for example
Google Generative AI) is asked as well, either only when the rules find
nothing (``fallback``) or always (``always``). LLM answers are cached per plan
content, so the model is only called when a plan changes.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from foraeldreintra import WeekPlan, WeekPlanTask, extract_tasks, llm_prompt, tasks_from_llm

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    DEFAULT_WEEKPLAN_LLM_MODE,
    LLM_MODE_ALWAYS,
    LLM_MODE_FALLBACK,
    LLM_MODE_OFF,
    OPT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS,
    OPT_WEEKPLAN_LLM_ENTITY,
    OPT_WEEKPLAN_LLM_MODE,
)
from .formatting import _parse_keyword_lines

_LOGGER = logging.getLogger(__name__)


def _plan_hash(plan: WeekPlan) -> str:
    return hashlib.sha1(llm_prompt(plan).encode()).hexdigest()


def task_to_dict(task: WeekPlanTask, source: str) -> dict[str, Any]:
    return {
        "barn": task.child_name,
        "type": task.kind,
        "dato": task.date.isoformat() if task.date else None,
        "fag": task.subject or "Ukendt",
        "tekst": task.text,
        "uge": task.week,
        "kilde": source,
        "linje": task.source_line if source == "regler" else None,
    }


def _dedupe(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, ...]] = set()
    out: list[dict[str, Any]] = []
    for task in tasks:
        key = (task["barn"], task["type"], task["dato"], task["tekst"].lower())
        if key not in seen:
            seen.add(key)
            out.append(task)
    out.sort(key=lambda t: (t["dato"] or "9999", t["barn"], t["fag"]))
    return out


class WeekplanTaskBuilder:
    """Build ``{child name: [task dicts]}`` from the coordinator's weekly plans."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._llm_cache: dict[str, list[WeekPlanTask]] = {}

    def _mode(self) -> str:
        mode = self.entry.options.get(OPT_WEEKPLAN_LLM_MODE, DEFAULT_WEEKPLAN_LLM_MODE)
        if not self.entry.options.get(OPT_WEEKPLAN_LLM_ENTITY):
            return LLM_MODE_OFF
        return str(mode)

    async def async_build(self, plans: dict[str, WeekPlan]) -> dict[str, list[dict[str, Any]]]:
        keywords = _parse_keyword_lines(
            self.entry.options.get(OPT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS)
        )
        mode = self._mode()
        result: dict[str, list[dict[str, Any]]] = {}
        for child_name, plan in plans.items():
            rule_tasks = extract_tasks(plan, extra_homework_words=keywords)
            tasks = [task_to_dict(t, "regler") for t in rule_tasks]
            if mode == LLM_MODE_ALWAYS or (mode == LLM_MODE_FALLBACK and not rule_tasks):
                llm_tasks = await self._ask_llm(plan)
                if mode == LLM_MODE_ALWAYS and llm_tasks:
                    tasks = [task_to_dict(t, "ai") for t in llm_tasks]
                else:
                    tasks += [task_to_dict(t, "ai") for t in llm_tasks]
            for task in tasks:
                task["barn"] = child_name
            result[child_name] = _dedupe(tasks)
        return result

    async def _ask_llm(self, plan: WeekPlan) -> list[WeekPlanTask]:
        key = _plan_hash(plan)
        if key in self._llm_cache:
            return self._llm_cache[key]
        entity_id = self.entry.options.get(OPT_WEEKPLAN_LLM_ENTITY)
        try:
            response = await self.hass.services.async_call(
                "ai_task",
                "generate_data",
                {
                    "task_name": "ForældreIntra ugeplan",
                    "entity_id": entity_id,
                    "instructions": llm_prompt(plan),
                },
                blocking=True,
                return_response=True,
            )
        except Exception as err:  # noqa: BLE001 - any AI failure falls back to rules
            _LOGGER.warning("AI-udtræk af ugeplan fejlede (%s): %s", entity_id, err)
            return []
        answer = (response or {}).get("data") if isinstance(response, dict) else None
        tasks = tasks_from_llm(plan, answer if isinstance(answer, (str, dict)) else "")
        if len(self._llm_cache) > 20:
            self._llm_cache.clear()
        self._llm_cache[key] = tasks
        return tasks
