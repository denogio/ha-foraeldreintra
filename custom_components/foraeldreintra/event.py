"""Event entity: fires when something new shows up in ForældreIntra."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import account_device_info
from .tracker import EVENT_TYPES, NewItemTracker


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    tracker = getattr(coordinator, "tracker", None)
    if tracker is not None:
        async_add_entities([NewItemEvent(entry, tracker)])


class NewItemEvent(EventEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "new_item"
    _attr_icon = "mdi:bell-badge-outline"
    _attr_event_types = EVENT_TYPES

    def __init__(self, entry: ConfigEntry, tracker: NewItemTracker) -> None:
        self._tracker = tracker
        self._attr_unique_id = f"{entry.entry_id}_new_item"
        self._attr_device_info = account_device_info(entry)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._tracker.add_listener(self._handle))

    @callback
    def _handle(self, event_type: str, payload: dict[str, Any]) -> None:
        self._trigger_event(event_type, payload)
        self.async_write_ha_state()
