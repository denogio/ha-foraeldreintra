from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from foraeldreintra import ForaeldreIntraError

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

from .const import DATA_HOMEWORK_STATUS_STORE, DOMAIN
from .coordinator import ForaldreIntraCoordinator
from .homework_status import HomeworkStatusStore

SERVICE_MARK_HOMEWORK_DONE = "mark_homework_done"
SERVICE_MARK_HOMEWORK_UNDONE = "mark_homework_undone"
SERVICE_GET_MESSAGE = "get_message"
SERVICE_MARK_MESSAGE_READ = "mark_message_read"
SERVICE_GET_MESSAGE_RECIPIENTS = "get_message_recipients"
SERVICE_REPLY_MESSAGE = "reply_message"
SERVICE_SEND_MESSAGE = "send_message"

ATTR_HOMEWORK_ID = "homework_id"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_THREAD_ID = "thread_id"
ATTR_READ = "read"
ATTR_CHILD = "child"
ATTR_TEXT = "text"
ATTR_SUBJECT = "subject"
ATTR_RECIPIENTS = "recipients"

SUBJECT_MAX_LENGTH = 50
TEXT_MAX_LENGTH = 10000

SERVICE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_HOMEWORK_ID): cv.string,
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
    }
)

GET_MESSAGE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_THREAD_ID): cv.string,
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
    }
)

MARK_MESSAGE_READ_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_THREAD_ID): cv.string,
        vol.Optional(ATTR_READ, default=True): cv.boolean,
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
    }
)


GET_MESSAGE_RECIPIENTS_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CHILD): cv.string,
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
    }
)

_TEXT = vol.All(cv.string, vol.Length(min=1, max=TEXT_MAX_LENGTH))

REPLY_MESSAGE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_THREAD_ID): cv.string,
        vol.Required(ATTR_TEXT): _TEXT,
        vol.Optional(ATTR_CHILD): cv.string,
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
    }
)

SEND_MESSAGE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CHILD): cv.string,
        vol.Required(ATTR_RECIPIENTS): vol.All(cv.ensure_list, [cv.string], vol.Length(min=1)),
        vol.Required(ATTR_SUBJECT): vol.All(
            cv.string, vol.Strip, vol.Length(min=1, max=SUBJECT_MAX_LENGTH)
        ),
        vol.Required(ATTR_TEXT): _TEXT,
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
    }
)

NOT_CONFIRMED = (
    "Beskeden blev ikke bekræftet sendt: {err}. "
    "Tjek Sendte beskeder på ForældreIntra, før du prøver igen."
)


def _get_status_store(hass: HomeAssistant, entry_id: str) -> HomeworkStatusStore | None:
    """Return status store for a config entry."""
    domain_data = hass.data.get(DOMAIN, {})
    status_store_map = domain_data.get(DATA_HOMEWORK_STATUS_STORE, {})
    if not isinstance(status_store_map, dict):
        return None

    store = status_store_map.get(entry_id)
    return store if isinstance(store, HomeworkStatusStore) else None


def _get_coordinator(hass: HomeAssistant, entry_id: str) -> ForaldreIntraCoordinator | None:
    """Return coordinator for a config entry."""
    domain_data = hass.data.get(DOMAIN, {})
    coordinator = domain_data.get(entry_id)
    return coordinator if isinstance(coordinator, ForaldreIntraCoordinator) else None


def _target_entry_ids(hass: HomeAssistant, config_entry_id: str | None) -> list[str]:
    """Resolve which config entries a service call should affect."""
    if config_entry_id:
        return [config_entry_id]

    entries: list[ConfigEntry] = hass.config_entries.async_entries(DOMAIN)
    return [entry.entry_id for entry in entries]


async def _set_homework_completed(
    hass: HomeAssistant,
    homework_id: str,
    completed: bool,
    config_entry_id: str | None,
) -> None:
    """Set completion state for homework and update listeners."""
    entry_ids = _target_entry_ids(hass, config_entry_id)

    for entry_id in entry_ids:
        status_store = _get_status_store(hass, entry_id)
        if status_store is None:
            continue

        await status_store.async_set_completed(homework_id, completed)

        coordinator = _get_coordinator(hass, entry_id)
        if coordinator is not None:
            coordinator.async_update_listeners()


async def _get_message(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Return all messages in a thread from the message list."""
    thread_id = call.data[ATTR_THREAD_ID]
    for entry_id in _target_entry_ids(hass, call.data.get(ATTR_CONFIG_ENTRY_ID)):
        coordinator = _get_coordinator(hass, entry_id)
        extras = getattr(coordinator, "extras", None)
        if extras is None:
            continue
        try:
            thread = await extras.async_find_thread(thread_id)
        except ForaeldreIntraError as err:
            raise HomeAssistantError(f"Kunne ikke hente beskeden: {err}") from err
        if thread is not None:
            return thread
    raise ServiceValidationError(f"Beskedtråden {thread_id} er ikke i beskedlisten")


async def _mark_message_read(hass: HomeAssistant, call: ServiceCall) -> None:
    """Mark a listed thread as read or unread at the school (the only write to the school)."""
    thread_id = call.data[ATTR_THREAD_ID]
    read = call.data[ATTR_READ]
    found = False
    for entry_id in _target_entry_ids(hass, call.data.get(ATTR_CONFIG_ENTRY_ID)):
        coordinator = _get_coordinator(hass, entry_id)
        extras = getattr(coordinator, "extras", None)
        if extras is None:
            continue
        try:
            found = bool(await extras.async_mark_read(thread_id, read=read)) or found
        except ForaeldreIntraError as err:
            raise HomeAssistantError(f"Kunne ikke markere beskeden: {err}") from err
    if not found:
        raise ServiceValidationError(f"Beskedtråden {thread_id} er ikke i beskedlisten")


def _find_child(hass: HomeAssistant, call: ServiceCall) -> tuple[Any, Any]:
    """The extras coordinator and child named in a service call."""
    key = call.data[ATTR_CHILD]
    for entry_id in _target_entry_ids(hass, call.data.get(ATTR_CONFIG_ENTRY_ID)):
        extras = getattr(_get_coordinator(hass, entry_id), "extras", None)
        child = extras.find_child(key) if extras is not None else None
        if child is not None:
            return extras, child
    raise ServiceValidationError(f"Der er intet barn, der hedder {key}")


async def _get_message_recipients(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Staff and school management the parent can write to about a child."""
    extras, child = _find_child(hass, call)
    try:
        recipients = await extras.async_recipients(child)
    except ForaeldreIntraError as err:
        raise HomeAssistantError(f"Kunne ikke hente modtagere: {err}") from err
    return {
        "child": child.name,
        "child_id": child.id,
        "recipients": [r.to_dict() for r in recipients],
    }


async def _reply_message(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Reply once to the sender of a listed thread."""
    thread_id = call.data[ATTR_THREAD_ID]
    child = None
    entry_ids = _target_entry_ids(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
    if ATTR_CHILD in call.data:
        extras, child = _find_child(hass, call)
        candidates = [extras]
    else:
        candidates = [getattr(_get_coordinator(hass, e), "extras", None) for e in entry_ids]
    for extras in candidates:
        if extras is None:
            continue
        try:
            sent_for = await extras.async_reply(thread_id, call.data[ATTR_TEXT], child)
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err
        except ForaeldreIntraError as err:
            raise HomeAssistantError(NOT_CONFIRMED.format(err=err)) from err
        if sent_for is not None:
            return {"child": sent_for}
    raise ServiceValidationError(f"Beskedtråden {thread_id} er ikke i beskedlisten")


async def _send_message(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Write a new message to staff or school management."""
    extras, child = _find_child(hass, call)
    try:
        names = await extras.async_send_message(
            child, call.data[ATTR_RECIPIENTS], call.data[ATTR_SUBJECT], call.data[ATTR_TEXT]
        )
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err
    except ForaeldreIntraError as err:
        raise HomeAssistantError(NOT_CONFIRMED.format(err=err)) from err
    return {"child": child.name, "recipients": names}


async def async_register_services(hass: HomeAssistant) -> None:
    """Register integration services."""
    if hass.services.has_service(DOMAIN, SERVICE_MARK_HOMEWORK_DONE):
        return

    async def async_mark_homework_done(call: ServiceCall) -> None:
        """Mark homework as completed."""
        await _set_homework_completed(
            hass=hass,
            homework_id=call.data[ATTR_HOMEWORK_ID],
            completed=True,
            config_entry_id=call.data.get(ATTR_CONFIG_ENTRY_ID),
        )

    async def async_mark_homework_undone(call: ServiceCall) -> None:
        """Mark homework as not completed."""
        await _set_homework_completed(
            hass=hass,
            homework_id=call.data[ATTR_HOMEWORK_ID],
            completed=False,
            config_entry_id=call.data.get(ATTR_CONFIG_ENTRY_ID),
        )

    hass.services.async_register(
        DOMAIN,
        SERVICE_MARK_HOMEWORK_DONE,
        async_mark_homework_done,
        schema=SERVICE_SCHEMA,
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_MARK_HOMEWORK_UNDONE,
        async_mark_homework_undone,
        schema=SERVICE_SCHEMA,
    )

    async def async_get_message(call: ServiceCall) -> ServiceResponse:
        return await _get_message(hass, call)

    # Messages can be sensitive: only HA administrators may read them.
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_GET_MESSAGE,
        async_get_message,
        schema=GET_MESSAGE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )

    async def async_mark_message_read(call: ServiceCall) -> None:
        await _mark_message_read(hass, call)

    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_MARK_MESSAGE_READ,
        async_mark_message_read,
        schema=MARK_MESSAGE_READ_SCHEMA,
    )

    async def async_get_message_recipients(call: ServiceCall) -> ServiceResponse:
        return await _get_message_recipients(hass, call)

    async def async_reply_message(call: ServiceCall) -> ServiceResponse:
        return await _reply_message(hass, call)

    async def async_send_message(call: ServiceCall) -> ServiceResponse:
        return await _send_message(hass, call)

    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_GET_MESSAGE_RECIPIENTS,
        async_get_message_recipients,
        schema=GET_MESSAGE_RECIPIENTS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    # Sending writes to the school: admins only, never retried.
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_REPLY_MESSAGE,
        async_reply_message,
        schema=REPLY_MESSAGE_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_SEND_MESSAGE,
        async_send_message,
        schema=SEND_MESSAGE_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )


async def async_unregister_services(hass: HomeAssistant) -> None:
    """Unregister integration services."""
    if hass.services.has_service(DOMAIN, SERVICE_MARK_HOMEWORK_DONE):
        hass.services.async_remove(DOMAIN, SERVICE_MARK_HOMEWORK_DONE)

    if hass.services.has_service(DOMAIN, SERVICE_MARK_HOMEWORK_UNDONE):
        hass.services.async_remove(DOMAIN, SERVICE_MARK_HOMEWORK_UNDONE)

    if hass.services.has_service(DOMAIN, SERVICE_GET_MESSAGE):
        hass.services.async_remove(DOMAIN, SERVICE_GET_MESSAGE)

    for service in (
        SERVICE_MARK_MESSAGE_READ,
        SERVICE_GET_MESSAGE_RECIPIENTS,
        SERVICE_REPLY_MESSAGE,
        SERVICE_SEND_MESSAGE,
    ):
        if hass.services.has_service(DOMAIN, service):
            hass.services.async_remove(DOMAIN, service)
