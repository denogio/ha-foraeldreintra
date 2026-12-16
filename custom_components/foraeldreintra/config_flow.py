from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector
from collections.abc import Mapping
from typing import Any

from .api import (
    ForaldreIntraAuthError,
    ForaldreIntraClient,
    ForaldreIntraError,
)
from .const import (
    CONF_PASSWORD,
    CONF_SCHOOL_URL,
    CONF_USERNAME,
    DEFAULT_ADD_HOMEWORK_MARKDOWN,
    DEFAULT_ADD_WEEKPLAN_MARKDOWN,
    DEFAULT_INCLUDE_WEEKPLAN_FOCUS,
    DEFAULT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
    DEFAULT_INCLUDE_WEEKPLAN_GENERAL,
    DEFAULT_INCLUDE_WEEKPLAN_SCHEDULE,
    DEFAULT_SHOW_HOMEWORK_SENSORS,
    DEFAULT_SHOW_TIMETABLE_CALENDARS,
    DEFAULT_SHOW_TIMETABLE_SENSORS,
    DEFAULT_SHOW_WEEKPLAN_FOCUS_SENSORS,
    DEFAULT_SHOW_WEEKPLAN_GENERAL_SENSORS,
    DEFAULT_SHOW_WEEKPLAN_SCHEDULE_SENSORS,
    DEFAULT_SHOW_WEEKPLAN_SENSORS,
    DEFAULT_SUBJECT_ALIASES,
    DEFAULT_TEACHER_ALIASES,
    DEFAULT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
    DEFAULT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS,
    DOMAIN,
    LEGACY_OPT_OPTIONAL_TIMETABLE_SUBJECTS_BY_CHILD,
    LEGACY_OPT_SHOW_SCHEDULE_CALENDARS,
    LEGACY_OPT_SHOW_SCHEDULE_SENSORS,
    OPT_ADD_HOMEWORK_MARKDOWN,
    OPT_ADD_WEEKPLAN_MARKDOWN,
    OPT_INCLUDE_WEEKPLAN_FOCUS,
    OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
    OPT_INCLUDE_WEEKPLAN_GENERAL,
    OPT_INCLUDE_WEEKPLAN_SCHEDULE,
    OPT_SELECTED_CHILDREN,
    OPT_SHOW_HOMEWORK_SENSORS,
    OPT_SHOW_TIMETABLE_CALENDARS,
    OPT_SHOW_TIMETABLE_SENSORS,
    OPT_SHOW_WEEKPLAN_FOCUS_SENSORS,
    OPT_SHOW_WEEKPLAN_GENERAL_SENSORS,
    OPT_SHOW_WEEKPLAN_SCHEDULE_SENSORS,
    OPT_SHOW_WEEKPLAN_SENSORS,
    OPT_SUBJECT_ALIASES,
    OPT_TEACHER_ALIASES,
    OPT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
    OPT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS,
    DEFAULT_WEEKPLAN_LLM_MODE,
    LLM_MODE_ALWAYS,
    LLM_MODE_FALLBACK,
    LLM_MODE_OFF,
    OPT_SHOW_MESSAGES,
    OPT_SHOW_MONTHLY_PLANS,
    OPT_SHOW_SCHOOL_CALENDAR,
    OPT_SHOW_WEEKPLAN_TASKS,
    OPT_WEEKPLAN_LLM_ENTITY,
    OPT_WEEKPLAN_LLM_MODE,
)
from .decoding import _decode_child_name
from .formatting import _legacy_optional_subjects_to_hidden

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SCHOOL_URL): str,
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): str,
    }
)


async def _fetch_children(data: Mapping[str, Any]) -> list[Any]:
    """Log in with a throw-away session (own cookie jar) and list the children."""
    client = ForaldreIntraClient(
        session=None,
        username=data[CONF_USERNAME],
        password=data[CONF_PASSWORD],
        school_url=data[CONF_SCHOOL_URL],
    )
    try:
        await client.login()
        return await client.get_children()
    finally:
        await client.close()


async def _validate_input(hass: HomeAssistant, data: dict) -> dict:
    children = await _fetch_children(data)
    if not children:
        raise ForaldreIntraError("Ingen børn fundet efter login")
    return {"title": "ForældreIntra"}


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> FlowResult:
        """The school rejected the stored password (e.g. it was changed)."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            data = {**entry.data, **user_input}
            try:
                await _validate_input(self.hass, data)
            except ForaldreIntraAuthError:
                errors["base"] = "auth"
            except ForaldreIntraError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_USERNAME, default=entry.data.get(CONF_USERNAME, "")): str,
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
            description_placeholders={"school": str(entry.data.get(CONF_SCHOOL_URL, ""))},
            errors=errors,
        )

    async def async_step_user(self, user_input: dict | None = None) -> FlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            await self.async_set_unique_id(
                f"{user_input[CONF_SCHOOL_URL]}::{user_input[CONF_USERNAME]}".lower()
            )
            self._abort_if_unique_id_configured()

            try:
                info = await _validate_input(self.hass, user_input)
                return self.async_create_entry(title=info["title"], data=user_input)
            except ForaldreIntraAuthError:
                errors["base"] = "auth"
            except ForaldreIntraError:
                errors["base"] = "cannot_connect"
            except Exception:
                errors["base"] = "unknown"

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )

    @staticmethod
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        return OptionsFlowHandler(config_entry)


class OptionsFlowHandler(config_entries.OptionsFlow):
    def __init__(self, entry: config_entries.ConfigEntry) -> None:
        self.entry = entry
        self._children: list[str] = []

    async def async_step_init(self, user_input: dict | None = None) -> FlowResult:
        try:
            self._children = await self._fetch_children_names()
        except Exception:
            self._children = []

        existing = self.entry.options

        selected_default = existing.get(OPT_SELECTED_CHILDREN)
        if selected_default:
            selected_default = [_decode_child_name(name) for name in selected_default]
        if (selected_default is None or selected_default == []) and self._children:
            selected_default = list(self._children)

        if user_input is not None:
            cleaned = dict(user_input)

            if not cleaned.get(OPT_SELECTED_CHILDREN) and self._children:
                cleaned[OPT_SELECTED_CHILDREN] = list(self._children)

            cleaned[OPT_SHOW_HOMEWORK_SENSORS] = bool(
                cleaned.get(OPT_SHOW_HOMEWORK_SENSORS, DEFAULT_SHOW_HOMEWORK_SENSORS)
            )
            cleaned[OPT_ADD_HOMEWORK_MARKDOWN] = bool(
                cleaned.get(OPT_ADD_HOMEWORK_MARKDOWN, DEFAULT_ADD_HOMEWORK_MARKDOWN)
            )
            cleaned[OPT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED] = bool(
                cleaned.get(
                    OPT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
                    DEFAULT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
                )
            )
            for option in (
                OPT_SHOW_WEEKPLAN_TASKS,
                OPT_SHOW_MESSAGES,
                OPT_SHOW_SCHOOL_CALENDAR,
                OPT_SHOW_MONTHLY_PLANS,
            ):
                cleaned[option] = bool(cleaned.get(option, True))
            cleaned[OPT_WEEKPLAN_LLM_MODE] = str(
                cleaned.get(OPT_WEEKPLAN_LLM_MODE, DEFAULT_WEEKPLAN_LLM_MODE)
            )
            if not cleaned.get(OPT_WEEKPLAN_LLM_ENTITY):
                cleaned.pop(OPT_WEEKPLAN_LLM_ENTITY, None)
            cleaned[OPT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS] = str(
                cleaned.get(
                    OPT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS,
                    ", ".join(DEFAULT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS),
                )
                or ""
            ).strip()

            cleaned[OPT_SHOW_TIMETABLE_SENSORS] = bool(
                cleaned.get(OPT_SHOW_TIMETABLE_SENSORS, DEFAULT_SHOW_TIMETABLE_SENSORS)
            )
            cleaned[OPT_SHOW_TIMETABLE_CALENDARS] = bool(
                cleaned.get(OPT_SHOW_TIMETABLE_CALENDARS, DEFAULT_SHOW_TIMETABLE_CALENDARS)
            )
            cleaned[OPT_SHOW_WEEKPLAN_SENSORS] = bool(
                cleaned.get(OPT_SHOW_WEEKPLAN_SENSORS, DEFAULT_SHOW_WEEKPLAN_SENSORS)
            )
            cleaned[OPT_SHOW_WEEKPLAN_GENERAL_SENSORS] = bool(
                cleaned.get(
                    OPT_SHOW_WEEKPLAN_GENERAL_SENSORS,
                    DEFAULT_SHOW_WEEKPLAN_GENERAL_SENSORS,
                )
            )
            cleaned[OPT_SHOW_WEEKPLAN_FOCUS_SENSORS] = bool(
                cleaned.get(
                    OPT_SHOW_WEEKPLAN_FOCUS_SENSORS,
                    DEFAULT_SHOW_WEEKPLAN_FOCUS_SENSORS,
                )
            )
            cleaned[OPT_SHOW_WEEKPLAN_SCHEDULE_SENSORS] = bool(
                cleaned.get(
                    OPT_SHOW_WEEKPLAN_SCHEDULE_SENSORS,
                    DEFAULT_SHOW_WEEKPLAN_SCHEDULE_SENSORS,
                )
            )

            cleaned[OPT_INCLUDE_WEEKPLAN_GENERAL] = bool(
                cleaned.get(
                    OPT_INCLUDE_WEEKPLAN_GENERAL,
                    DEFAULT_INCLUDE_WEEKPLAN_GENERAL,
                )
            )
            cleaned[OPT_INCLUDE_WEEKPLAN_FOCUS] = bool(
                cleaned.get(
                    OPT_INCLUDE_WEEKPLAN_FOCUS,
                    DEFAULT_INCLUDE_WEEKPLAN_FOCUS,
                )
            )
            cleaned[OPT_INCLUDE_WEEKPLAN_SCHEDULE] = bool(
                cleaned.get(
                    OPT_INCLUDE_WEEKPLAN_SCHEDULE,
                    DEFAULT_INCLUDE_WEEKPLAN_SCHEDULE,
                )
            )

            cleaned[OPT_ADD_WEEKPLAN_MARKDOWN] = bool(
                cleaned.get(
                    OPT_ADD_WEEKPLAN_MARKDOWN,
                    DEFAULT_ADD_WEEKPLAN_MARKDOWN,
                )
            )

            cleaned[OPT_SUBJECT_ALIASES] = str(
                cleaned.get(OPT_SUBJECT_ALIASES, DEFAULT_SUBJECT_ALIASES) or ""
            ).strip()
            cleaned[OPT_TEACHER_ALIASES] = str(
                cleaned.get(OPT_TEACHER_ALIASES, DEFAULT_TEACHER_ALIASES) or ""
            ).strip()
            hidden_by_child = cleaned.get(
                OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
                DEFAULT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
            )
            cleaned[OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD] = (
                dict(hidden_by_child) if isinstance(hidden_by_child, dict) else {}
            )

            return self.async_create_entry(title="", data=cleaned)

        schema_dict: dict = {}

        if self._children:
            schema_dict[
                vol.Required(
                    OPT_SELECTED_CHILDREN,
                    default=selected_default,
                )
            ] = selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=self._children,
                    multiple=True,
                    mode=selector.SelectSelectorMode.LIST,
                )
            )

        schema_dict[
            vol.Required(
                OPT_SHOW_HOMEWORK_SENSORS,
                default=existing.get(OPT_SHOW_HOMEWORK_SENSORS, DEFAULT_SHOW_HOMEWORK_SENSORS),
            )
        ] = bool
        schema_dict[
            vol.Required(
                OPT_ADD_HOMEWORK_MARKDOWN,
                default=existing.get(OPT_ADD_HOMEWORK_MARKDOWN, DEFAULT_ADD_HOMEWORK_MARKDOWN),
            )
        ] = bool
        schema_dict[
            vol.Required(
                OPT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
                default=existing.get(
                    OPT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
                    DEFAULT_WEEKPLAN_DERIVED_HOMEWORK_ENABLED,
                ),
            )
        ] = bool
        schema_dict[
            vol.Optional(
                OPT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS,
                default=str(
                    existing.get(
                        OPT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS,
                        ", ".join(DEFAULT_WEEKPLAN_DERIVED_HOMEWORK_KEYWORDS),
                    )
                    or ""
                ),
            )
        ] = str
        schema_dict[
            vol.Required(
                OPT_SHOW_WEEKPLAN_TASKS,
                default=existing.get(OPT_SHOW_WEEKPLAN_TASKS, True),
            )
        ] = bool
        schema_dict[
            vol.Required(
                OPT_WEEKPLAN_LLM_MODE,
                default=existing.get(OPT_WEEKPLAN_LLM_MODE, DEFAULT_WEEKPLAN_LLM_MODE),
            )
        ] = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[LLM_MODE_OFF, LLM_MODE_FALLBACK, LLM_MODE_ALWAYS],
                translation_key=OPT_WEEKPLAN_LLM_MODE,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        )
        llm_entity = existing.get(OPT_WEEKPLAN_LLM_ENTITY)
        schema_dict[
            vol.Optional(
                OPT_WEEKPLAN_LLM_ENTITY,
                description={"suggested_value": llm_entity} if llm_entity else None,
            )
        ] = selector.EntitySelector(selector.EntitySelectorConfig(domain="ai_task"))
        for option in (OPT_SHOW_MESSAGES, OPT_SHOW_SCHOOL_CALENDAR, OPT_SHOW_MONTHLY_PLANS):
            schema_dict[vol.Required(option, default=existing.get(option, True))] = bool

        schema_dict[
            vol.Required(
                OPT_SHOW_TIMETABLE_CALENDARS,
                default=existing.get(
                    OPT_SHOW_TIMETABLE_CALENDARS,
                    existing.get(
                        LEGACY_OPT_SHOW_SCHEDULE_CALENDARS,
                        DEFAULT_SHOW_TIMETABLE_CALENDARS,
                    ),
                ),
            )
        ] = bool
        schema_dict[
            vol.Required(
                OPT_SHOW_TIMETABLE_SENSORS,
                default=existing.get(
                    OPT_SHOW_TIMETABLE_SENSORS,
                    existing.get(
                        LEGACY_OPT_SHOW_SCHEDULE_SENSORS,
                        DEFAULT_SHOW_TIMETABLE_SENSORS,
                    ),
                ),
            )
        ] = bool

        schema_dict[
            vol.Required(
                OPT_INCLUDE_WEEKPLAN_GENERAL,
                default=existing.get(OPT_INCLUDE_WEEKPLAN_GENERAL, DEFAULT_INCLUDE_WEEKPLAN_GENERAL),
            )
        ] = bool
        schema_dict[
            vol.Required(
                OPT_INCLUDE_WEEKPLAN_FOCUS,
                default=existing.get(OPT_INCLUDE_WEEKPLAN_FOCUS, DEFAULT_INCLUDE_WEEKPLAN_FOCUS),
            )
        ] = bool
        schema_dict[
            vol.Required(
                OPT_INCLUDE_WEEKPLAN_SCHEDULE,
                default=existing.get(OPT_INCLUDE_WEEKPLAN_SCHEDULE, DEFAULT_INCLUDE_WEEKPLAN_SCHEDULE),
            )
        ] = bool

        schema_dict[
            vol.Required(
                OPT_SHOW_WEEKPLAN_SENSORS,
                default=existing.get(OPT_SHOW_WEEKPLAN_SENSORS, DEFAULT_SHOW_WEEKPLAN_SENSORS),
            )
        ] = bool
        schema_dict[
            vol.Required(
                OPT_SHOW_WEEKPLAN_GENERAL_SENSORS,
                default=existing.get(
                    OPT_SHOW_WEEKPLAN_GENERAL_SENSORS,
                    DEFAULT_SHOW_WEEKPLAN_GENERAL_SENSORS,
                ),
            )
        ] = bool
        schema_dict[
            vol.Required(
                OPT_SHOW_WEEKPLAN_FOCUS_SENSORS,
                default=existing.get(
                    OPT_SHOW_WEEKPLAN_FOCUS_SENSORS,
                    DEFAULT_SHOW_WEEKPLAN_FOCUS_SENSORS,
                ),
            )
        ] = bool
        schema_dict[
            vol.Required(
                OPT_SHOW_WEEKPLAN_SCHEDULE_SENSORS,
                default=existing.get(
                    OPT_SHOW_WEEKPLAN_SCHEDULE_SENSORS,
                    DEFAULT_SHOW_WEEKPLAN_SCHEDULE_SENSORS,
                ),
            )
        ] = bool
        schema_dict[
            vol.Required(
                OPT_ADD_WEEKPLAN_MARKDOWN,
                default=existing.get(OPT_ADD_WEEKPLAN_MARKDOWN, DEFAULT_ADD_WEEKPLAN_MARKDOWN),
            )
        ] = bool

        multiline_text = selector.TextSelector(
            selector.TextSelectorConfig(multiline=True)
        )
        schema_dict[
            vol.Optional(
                OPT_SUBJECT_ALIASES,
                default=str(existing.get(OPT_SUBJECT_ALIASES, DEFAULT_SUBJECT_ALIASES) or ""),
            )
        ] = multiline_text
        schema_dict[
            vol.Optional(
                OPT_TEACHER_ALIASES,
                default=str(existing.get(OPT_TEACHER_ALIASES, DEFAULT_TEACHER_ALIASES) or ""),
            )
        ] = multiline_text
        hidden_subjects_default = existing.get(OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD)
        if hidden_subjects_default is None:
            legacy_optional = existing.get(
                LEGACY_OPT_OPTIONAL_TIMETABLE_SUBJECTS_BY_CHILD,
                DEFAULT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
            )
            hidden_subjects_default = (
                _legacy_optional_subjects_to_hidden(legacy_optional)
                if isinstance(legacy_optional, dict)
                else {}
            )
        schema_dict[
            vol.Optional(
                OPT_HIDDEN_TIMETABLE_SUBJECTS_BY_CHILD,
                default=hidden_subjects_default,
            )
        ] = selector.ObjectSelector()

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(schema_dict),
            errors={},
        )

    async def _fetch_children_names(self) -> list[str]:
        coordinator = self.hass.data.get(DOMAIN, {}).get(self.entry.entry_id)
        known = [c.get("name") for c in ((coordinator.data or {}) if coordinator else {}).get("children", [])]
        if known:
            return sorted({_decode_child_name(n) for n in known if n})
        children = await _fetch_children(self.entry.data)
        return sorted({c.name for c in children if c.name})
