"""Nowe encje lodówki: tryby szybkie, kostkarki, filtr wody, energia."""

from unittest.mock import patch

import pytest
from homeassistant.const import CONF_HOST
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.samsung_local.const import (
    CONF_CERT_PEM, CONF_CLIENT_UUID, CONF_DEVICE_ID, CONF_KEY_PEM,
    CONF_MODEL, CONF_PROFILE, CONF_SECURE_PORT, DEFAULT_CLIENT_UUID, DOMAIN,
)

from .conftest import FRIDGE_FULL, FakeDeviceClient

DEV = FRIDGE_FULL["identity"]["device_id"]


@pytest.fixture
async def entry(hass):
    FakeDeviceClient.dataset = FRIDGE_FULL
    FakeDeviceClient.last_write = None
    e = MockConfigEntry(
        domain=DOMAIN, unique_id=DEV, title="Lodówka (TP1X_REF_21K)",
        data={CONF_HOST: "192.0.2.16", CONF_SECURE_PORT: 49154,
              CONF_CLIENT_UUID: DEFAULT_CLIENT_UUID, CONF_CERT_PEM: "x", CONF_KEY_PEM: "y",
              CONF_DEVICE_ID: DEV, CONF_MODEL: "TP1X_REF_21K", CONF_PROFILE: "fridge"},
    )
    e.add_to_hass(hass)
    with patch("custom_components.samsung_local.coordinator.DeviceClient", FakeDeviceClient):
        assert await hass.config_entries.async_setup(e.entry_id)
        await hass.async_block_till_done()
    return e


def _find(hass, suffix):
    reg = er.async_get(hass)
    for ent in reg.entities.values():
        if ent.unique_id == f"{DEV}_{suffix}":
            return ent
    return None


async def test_rapid_switches_write_onoff(hass, entry):
    sw = _find(hass, "power_cool")
    assert hass.states.get(sw.entity_id).state == "off"
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": sw.entity_id}, blocking=True
    )
    href, body = FakeDeviceClient.last_write
    assert href == "/refrigeration/vs/0"
    assert body == {"x.com.samsung.da.rapidFridge": "On"}


async def test_icemakers_named_from_device(hass, entry):
    one = _find(hass, "icemaker_one")
    two = _find(hass, "icemaker_two")
    # Nazwa pochodzi z pola urządzenia iceMaker.name.
    assert one.original_name == "Cubed ice"
    assert two.original_name == "Ice Bites"
    assert hass.states.get(one.entity_id).state == "on"


async def test_water_filter_sensors_and_reset(hass, entry):
    usage = _find(hass, "water_filter_usage")
    status = _find(hass, "filter_status")
    assert hass.states.get(usage.entity_id).state == "42"
    assert hass.states.get(status.entity_id).state == "normal"
    reset = _find(hass, "water_filter_reset")
    await hass.services.async_call(
        "button", "press", {"entity_id": reset.entity_id}, blocking=True
    )
    href, body = FakeDeviceClient.last_write
    assert href == "/filter/waterfilter/vs/0"
    assert body == {"x.com.samsung.da.filterReset": "On"}


async def test_energy_saved(hass, entry):
    saved = _find(hass, "energy_saved")
    assert float(hass.states.get(saved.entity_id).state) == 1.5
