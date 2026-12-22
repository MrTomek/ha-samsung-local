"""Przepływ konfiguracji: rozpoznanie typu, błędy, brak duplikatów."""

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.data_entry_flow import FlowResultType

from custom_components.samsung_local.const import CONF_DEVICE_ID, CONF_PROFILE, DOMAIN

from .conftest import FRIDGE, WASHER, FakeDeviceClient

CF = "custom_components.samsung_local.config_flow"


async def _run(hass, dataset):
    FakeDeviceClient.dataset = dataset
    with (
        patch(f"{CF}.read_identity", return_value=dataset["identity"]),
        patch(f"{CF}.discover_secure_port", return_value=49154),
        patch(f"{CF}.DeviceClient", FakeDeviceClient),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        return await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: "192.0.2.16"}
        )


async def test_detects_fridge(hass):
    result = await _run(hass, FRIDGE)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_PROFILE] == "fridge"
    assert "TP1X_REF_21K" in result["title"]


async def test_detects_washer(hass):
    result = await _run(hass, WASHER)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_PROFILE] == "washer"
    assert result["title"].startswith("Pralka")


async def test_unsupported_device(hass):
    empty = {"resources": {"/oic/d"}, "reps": {}, "identity": FRIDGE["identity"]}
    result = await _run(hass, empty)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "unsupported_device"}


async def test_no_local_api(hass):
    from custom_components.samsung_local.client import DeviceError

    with patch(f"{CF}.read_identity", side_effect=DeviceError("brak")):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: "192.0.2.16"}
        )
    assert result["errors"] == {"base": "no_local_api"}


async def test_duplicate_aborts(hass):
    await _run(hass, FRIDGE)
    result = await _run(hass, FRIDGE)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_detects_fridge_when_oicres_empty(hass):
    """Family Hub: /oic/res pusty/nieparsowalny, ale sondowanie znajduje zasoby."""
    data = {"resources": set(), "reps": FRIDGE["reps"], "identity": FRIDGE["identity"]}
    result = await _run(hass, data)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_PROFILE] == "fridge"
