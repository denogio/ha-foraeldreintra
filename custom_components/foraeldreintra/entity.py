"""Shared entity helpers."""

from __future__ import annotations

from foraeldreintra import normalize_school_url

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.util import slugify

from .const import DOMAIN


def _school_url(entry: ConfigEntry) -> str | None:
    try:
        return normalize_school_url(str(entry.data.get("school_url") or ""))
    except ValueError:
        return None


def child_device_info(entry: ConfigEntry, child_name: str) -> DeviceInfo:
    """One service device per child, so all of a child's entities are grouped."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry.entry_id}_{slugify(child_name)}")},
        name=f"ForældreIntra {child_name}",
        manufacturer="Skoleintra",
        model="ForældreIntra",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=_school_url(entry),
    )


def account_device_info(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name="ForældreIntra",
        manufacturer="Skoleintra",
        model="ForældreIntra",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=_school_url(entry),
    )
