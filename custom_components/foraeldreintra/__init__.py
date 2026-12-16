from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import slugify

from .api import Child
from .const import (
    DATA_HOMEWORK_STATUS_STORE,
    DOMAIN,
    OPT_SELECTED_CHILDREN,
    OPT_SHOW_MESSAGES,
    OPT_SHOW_MONTHLY_PLANS,
    OPT_SHOW_SCHOOL_CALENDAR,
    PLATFORMS,
)
from .coordinator import ForaldreIntraCoordinator
from .decoding import _decode_child_name
from .extras import ForaldreIntraExtrasCoordinator
from .homework_status import HomeworkStatusStore
from .http import AttachmentView, MessageThreadView, MonthlyPlanPdfView
from .services import async_register_services, async_unregister_services
from .tracker import NewItemTracker, collect_extras, collect_main


STATIC_URL = "/foraeldreintra-static"
CARD_FILES = (
    "foraeldreintra-family-card.js",
    "foraeldreintra-homework-card.js",
    "foraeldreintra-homework-card-editor.js",
    "foraeldreintra-messages-card.js",
)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up via YAML (ikke brugt)."""
    static_path = Path(__file__).parent / "www"

    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                url_path=STATIC_URL,
                path=str(static_path),
                cache_headers=False,
            )
        ]
    )
    hass.http.register_view(MonthlyPlanPdfView(hass))
    hass.http.register_view(MessageThreadView(hass))
    hass.http.register_view(AttachmentView(hass))

    # Load the cards automatically, no Lovelace resource needed. The version
    # query busts browser caches on upgrade; the files guard against being
    # loaded twice (e.g. an old manually added resource).
    version = await _integration_version(hass)
    for name in CARD_FILES:
        add_extra_js_url(hass, f"{STATIC_URL}/{name}?v={version}")

    return True


async def _integration_version(hass: HomeAssistant) -> str:
    from homeassistant.loader import async_get_integration

    try:
        return str((await async_get_integration(hass, DOMAIN)).version or "0")
    except Exception:  # noqa: BLE001
        return "0"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up via UI config flow."""
    coordinator = ForaldreIntraCoordinator(hass, entry)

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator

    hass.data[DOMAIN].setdefault(DATA_HOMEWORK_STATUS_STORE, {})
    status_store = HomeworkStatusStore(hass)
    await status_store.async_load()
    hass.data[DOMAIN][DATA_HOMEWORK_STATUS_STORE][entry.entry_id] = status_store

    await async_register_services(hass)

    async def _remove_unselected_entities(updated_entry: ConfigEntry) -> None:
        """Fjern entities fra entity registry som ikke længere er valgt."""
        reg = er.async_get(hass)

        selected_names = {
            _decode_child_name(name)
            for name in updated_entry.options.get(OPT_SELECTED_CHILDREN, [])
        }
        selected_slugs = {slugify(n) for n in selected_names}

        prefixes = [
            f"{entry.entry_id}_weekplan_tasks_",
            f"{entry.entry_id}_messages_",
            f"{entry.entry_id}_monthly_plan_calendar_",
            f"{entry.entry_id}_monthly_plan_",
            f"{entry.entry_id}_school_calendar_",
            f"{entry.entry_id}_homework_",
            f"{entry.entry_id}_schedule_",
            f"{entry.entry_id}_calendar_",
            f"{entry.entry_id}_weekplan_",
            f"{entry.entry_id}_weekplan_general_",
            f"{entry.entry_id}_weekplan_focus_",
            f"{entry.entry_id}_weekplan_schedule_",
        ]
        all_homework_unique = f"{entry.entry_id}_homework_all"

        for entity in list(reg.entities.values()):
            if entity.domain not in ("sensor", "calendar"):
                continue
            if entity.platform != DOMAIN:
                continue
            if not entity.unique_id:
                continue
            if entity.unique_id == all_homework_unique:
                continue

            child_slug: str | None = None

            # Longest prefix first: "weekplan_" must not swallow "weekplan_general_x".
            for prefix in sorted(prefixes, key=len, reverse=True):
                if entity.unique_id.startswith(prefix):
                    child_slug = entity.unique_id.replace(prefix, "", 1)
                    break

            if child_slug is None:
                continue

            if not selected_slugs:
                continue

            if child_slug not in selected_slugs:
                reg.async_remove(entity.entity_id)

    async def _options_updated(_: HomeAssistant, updated_entry: ConfigEntry) -> None:
        """Når options ændres: auto-remove + refresh nu + reload."""
        if updated_entry.entry_id != entry.entry_id:
            return

        await _remove_unselected_entities(updated_entry)

        if hasattr(coordinator, "async_update_options"):
            await coordinator.async_update_options(updated_entry)

        await hass.config_entries.async_reload(entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(_options_updated))

    await coordinator.async_config_entry_first_refresh()

    tracker = NewItemTracker(hass, entry)
    await tracker.async_load()
    coordinator.tracker = tracker

    def _track_main() -> None:
        if coordinator.data:
            hass.async_create_task(tracker.async_process(collect_main(coordinator.data)))

    entry.async_on_unload(coordinator.async_add_listener(_track_main))
    await tracker.async_process(collect_main(coordinator.data or {}))

    if any(
        entry.options.get(option, True)
        for option in (OPT_SHOW_MESSAGES, OPT_SHOW_SCHOOL_CALENDAR, OPT_SHOW_MONTHLY_PLANS)
    ):
        selected = {
            _decode_child_name(n) for n in entry.options.get(OPT_SELECTED_CHILDREN, [])
        }
        children = [
            Child(
                id=str(c["id"]),
                name=_decode_child_name(c["name"]),
                path_name=c.get("path_name"),
                class_name=c.get("class_name"),
            )
            for c in (coordinator.data or {}).get("children", [])
            if c.get("id") and c.get("name")
            and (not selected or _decode_child_name(c["name"]) in selected)
        ]
        extras = ForaldreIntraExtrasCoordinator(hass, entry, coordinator.client, children)
        coordinator.extras = extras

        def _track_extras() -> None:
            if extras.data:
                hass.async_create_task(tracker.async_process(collect_extras(extras.data)))

        entry.async_on_unload(extras.async_add_listener(_track_extras))
        # Do not block setup on the slower areas (PDF download/parse); entities
        # become available when the first refresh finishes.
        entry.async_create_background_task(
            hass, extras.async_refresh(), f"{DOMAIN}_extras_first_refresh"
        )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload."""
    coordinator: ForaldreIntraCoordinator | None = hass.data.get(DOMAIN, {}).get(entry.entry_id)

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        if coordinator and hasattr(coordinator, "async_shutdown"):
            try:
                await coordinator.async_shutdown()
            except Exception:
                pass

        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        extras = getattr(coordinator, "extras", None)
        if extras is not None:
            await extras.async_shutdown()

        status_store_map = hass.data.get(DOMAIN, {}).get(DATA_HOMEWORK_STATUS_STORE, {})
        if isinstance(status_store_map, dict):
            status_store_map.pop(entry.entry_id, None)

        remaining_entries = hass.config_entries.async_entries(DOMAIN)
        if len(remaining_entries) <= 1:
            await async_unregister_services(hass)

    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Forget seen items when the integration is removed."""
    await NewItemTracker(hass, entry).async_remove()
