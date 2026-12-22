"""Start wpisu w prawdziwym HA: encje i sterowanie dla lodówki i pralki."""

from unittest.mock import patch

import pytest
from homeassistant.const import CONF_HOST
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.samsung_local.const import (
    CONF_CERT_PEM, CONF_CLIENT_UUID, CONF_DEVICE_ID, CONF_KEY_PEM,
    CONF_MODEL, CONF_PROFILE, CONF_SECURE_PORT, DEFAULT_CLIENT_UUID, DOMAIN,
)

from .conftest import FRIDGE, WASHER, FakeDeviceClient


async def _setup(hass, dataset, profile):
    FakeDeviceClient.dataset = dataset
    FakeDeviceClient.last_write = None
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=dataset["identity"]["device_id"],
        title=f"{profile} test",
        data={
            CONF_HOST: "192.0.2.16", CONF_SECURE_PORT: 49154,
            CONF_CLIENT_UUID: DEFAULT_CLIENT_UUID, CONF_CERT_PEM: "x", CONF_KEY_PEM: "y",
            CONF_DEVICE_ID: dataset["identity"]["device_id"],
            CONF_MODEL: dataset["identity"]["model"], CONF_PROFILE: profile,
        },
    )
    entry.add_to_hass(hass)
    with patch("custom_components.samsung_local.coordinator.DeviceClient", FakeDeviceClient):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


def _state(hass, entry, suffix):
    reg = er.async_get(hass)
    dev = entry.data[CONF_DEVICE_ID]
    for e in reg.entities.values():
        if e.unique_id == f"{dev}_{suffix}":
            return hass.states.get(e.entity_id), e.entity_id
    return None, None


async def test_fridge_entities(hass):
    entry = await _setup(hass, FRIDGE, "fridge")
    reg = er.async_get(hass)
    ours = [e for e in reg.entities.values() if e.config_entry_id == entry.entry_id]
    assert len(ours) == 6  # 2 temp + 2 setpoint + 2 door
    st, _ = _state(hass, entry, "fridge_temperature")
    assert float(st.state) == 6.0 and st.attributes["unit_of_measurement"] == "°C"
    assert _state(hass, entry, "fridge_door")[0].state == "off"
    assert _state(hass, entry, "freezer_door")[0].state == "on"
    sp, _ = _state(hass, entry, "fridge_setpoint")
    assert sp.attributes["min"] == 1.0 and sp.attributes["max"] == 7.0


async def test_fridge_setpoint_write(hass):
    entry = await _setup(hass, FRIDGE, "fridge")
    _, eid = _state(hass, entry, "fridge_setpoint")
    await hass.services.async_call(
        "number", "set_value", {"entity_id": eid, "value": 4}, blocking=True
    )
    href, body = FakeDeviceClient.last_write
    assert href == "/temperatures/vs/0"
    item = body["x.com.samsung.da.items"][0]
    assert item["x.com.samsung.da.id"] == "1" and item["x.com.samsung.da.desired"] == "4"


async def test_washer_entities_and_start(hass):
    entry = await _setup(hass, WASHER, "washer")
    # stan cyklu z 'Run' → 'active'; pracuje = on
    assert _state(hass, entry, "machine_state")[0].state == "active"
    assert _state(hass, entry, "running")[0].state == "on"
    # pozostały czas 01:14:00 → 74 min
    assert _state(hass, entry, "remaining")[0].state == "74"
    # select temperatury prania ma opcje z urządzenia (bez 'None')
    temp, _ = _state(hass, entry, "water_temperature")
    assert "40" in temp.attributes["options"] and "None" not in temp.attributes["options"]
    assert temp.state == "40"
    # Start: sterowanie zdalne włączone → komenda idzie
    _, start_eid = _state(hass, entry, "start")
    await hass.services.async_call(
        "button", "press", {"entity_id": start_eid}, blocking=True
    )
    href, body = FakeDeviceClient.last_write
    assert href == "/operational/state/vs/0"
    assert body["x.com.samsung.da.state"] == "Run"


async def test_write_blocked_when_remote_control_off(hass):
    data = {**WASHER, "reps": dict(WASHER["reps"])}
    data["reps"]["/remotectrl/vs/0"] = {"x.com.samsung.da.remoteControlEnabled": "false"}
    entry = await _setup(hass, data, "washer")
    _, start_eid = _state(hass, entry, "start")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "button", "press", {"entity_id": start_eid}, blocking=True
        )
    assert FakeDeviceClient.last_write is None
