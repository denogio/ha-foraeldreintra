"""Set up the integration against the invented demo school.

Verifies the demo works and, with ``FORAELDREINTRA_DUMP_STATES=path.json``,
writes all entity states to a file (used by tools/screenshots).
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from unittest.mock import patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.foraeldreintra.const import DOMAIN

from .demo_school import DEMO_NOW, DemoSchool, demo_plan


async def test_demo_states(hass: HomeAssistant, enable_integration, freezer) -> None:
    freezer.move_to(DEMO_NOW)
    hass.config.language = "da"
    await hass.config.async_set_time_zone("Europe/Copenhagen")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="ForældreIntra",
        data={"school_url": "demo", "username": "demo", "password": "demo"},
        options={"weekplan_derived_homework_enabled": True, "add_homework_markdown": True},
        unique_id="demo::demo",
    )
    entry.add_to_hass(hass)
    with (
        patch("custom_components.foraeldreintra.api.ForaeldreIntraClient", DemoSchool),
        patch("custom_components.foraeldreintra.extras._parse_pdf", demo_plan),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        await hass.data[DOMAIN][entry.entry_id].extras.async_refresh()
        await hass.async_block_till_done()

    states = {
        s.entity_id: {"state": s.state, "attributes": dict(s.attributes)}
        for s in hass.states.async_all()
        if "foraeldreintra" in s.entity_id
    }
    # Calendar events for the next 6 weeks, as the frontend would fetch them.
    start, end = DEMO_NOW - timedelta(days=1), DEMO_NOW + timedelta(days=42)
    component = hass.data["calendar"]
    for entity_id, value in states.items():
        if entity_id.startswith("calendar."):
            entity = component.get_entity(entity_id)
            events = await entity.async_get_events(hass, start, end)
            value["events"] = [
                {
                    "summary": e.summary,
                    "start": e.start.isoformat(),
                    "end": e.end.isoformat(),
                    "all_day": not isinstance(e.start, datetime),
                    "description": e.description,
                    "location": e.location,
                }
                for e in events
            ]
    assert states["sensor.foraeldreintra_lars_bogh_beskeder"]["state"] == "1"

    # Opened threads, as the messages card fetches them.
    extras = hass.data[DOMAIN][entry.entry_id].extras
    for entity_id, value in states.items():
        for conv in value["attributes"].get("conversations") or []:
            thread = await extras.async_get_thread(conv["child_id"], conv["thread_id"])
            value.setdefault("threads", {})[conv["thread_path"]] = thread
    lars = states["sensor.foraeldreintra_lars_bogh_beskeder"]["threads"]
    packing = next(t for t in lars.values() if t["subject"] == "Pakkeliste til lejrskolen")
    assert [m["sender"] for m in packing["messages"]] == ["Mette Madsen", "Mette Madsen"]
    assert packing["messages"][0]["attachments"][0]["title"] == "Pakkeliste.pdf"
    assert any(
        e["summary"] == "Lejrskole til Bornholm"
        for e in states["calendar.foraeldreintra_lars_bogh_skolekalender"]["events"]
    )
    assert states["sensor.foraeldreintra_anna_bogh_manedsplan"]["state"].startswith("SFO")

    # Registry info as the frontend sees it in hass.entities / hass.devices.
    ent_reg, dev_reg = er.async_get(hass), dr.async_get(hass)
    for entity_id, value in states.items():
        reg = ent_reg.async_get(entity_id)
        device = dev_reg.async_get(reg.device_id) if reg and reg.device_id else None
        value["registry"] = {
            "platform": reg.platform if reg else None,
            "translation_key": reg.translation_key if reg else None,
            "device_id": reg.device_id if reg else None,
            "device_name": device.name if device else None,
        }
    assert states["sensor.foraeldreintra_anna_bogh_lektier"]["registry"]["translation_key"] == "homework"

    if target := os.environ.get("FORAELDREINTRA_DUMP_STATES"):
        with open(target, "w", encoding="utf-8") as fh:
            json.dump(states, fh, ensure_ascii=False, indent=1, default=str)
