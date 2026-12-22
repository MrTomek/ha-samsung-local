"""Konfiguracja testów: custom_components + atrapa klienta z realnych zrzutów."""

import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    yield


# --- Lodówka TP1X_REF_21K (EU) — fragmenty prawdziwego zrzutu --------------
FRIDGE = {
    "resources": {
        "/temperature/current/cooler/0", "/temperature/current/freezer/0",
        "/temperature/desired/cooler/0", "/temperature/desired/freezer/0",
        "/door/cooler/0", "/door/freezer/0",
        "/temperatures/vs/0", "/information/vs/0",
    },
    "reps": {
        "/temperature/current/cooler/0": {"temperature": 6.0, "range": [1.0, 7.0], "units": "C"},
        "/temperature/current/freezer/0": {"temperature": -17.0, "range": [-23.0, -15.0], "units": "C"},
        "/temperature/desired/cooler/0": {"temperature": 6.0, "range": [1.0, 7.0], "units": "C"},
        "/temperature/desired/freezer/0": {"temperature": -17.0, "range": [-23.0, -15.0], "units": "C"},
        "/door/cooler/0": {"openState": "Close"},
        "/door/freezer/0": {"openState": "Open"},
        "/temperatures/vs/0": {"x.com.samsung.da.items": []},
        "/information/vs/0": {"x.com.samsung.da.modelNum": "TP1X_REF_21K|00175941|000",
                              "x.com.samsung.da.description": "TP1X_REF_21K"},
    },
    "identity": {"device_id": "fridge-di-0001", "name": "Lodówka",
                 "model": "TP1X_REF_21K",
                 "info": {"x.com.samsung.da.description": "TP1X_REF_21K"}},
}

# --- Pralka DA_WM_TP1_21_COMMON (WW5000C) — fragmenty prawdziwego zrzutu ----
WASHER = {
    "resources": {
        "/operational/state/vs/0", "/washer/vs/0", "/remotectrl/vs/0",
        "/kidslock/0", "/energy/consumption/vs/0", "/information/vs/0",
    },
    "reps": {
        "/operational/state/vs/0": {"x.com.samsung.da.state": "Run",
            "x.com.samsung.da.remainingTime": "01:14:00",
            "x.com.samsung.da.progressPercentage": "35",
            "x.com.samsung.da.progress": "Wash"},
        "/washer/vs/0": {"x.com.samsung.da.waterTemperature": "40",
            "x.com.samsung.da.supportedWaterTemperature": ["None", "Cold", "20", "30", "40", "60", "90"],
            "x.com.samsung.da.spinLevel": "800",
            "x.com.samsung.da.supportedSpinLevel": ["RinseHold", "NoSpin", "400", "800", "1000", "1200", "1400"]},
        "/remotectrl/vs/0": {"x.com.samsung.da.remoteControlEnabled": "true"},
        "/kidslock/0": {"value": False},
        "/energy/consumption/vs/0": {"x.com.samsung.da.instantaneousPower": "120",
            "x.com.samsung.da.cumulativePower": "74800"},
        "/information/vs/0": {"x.com.samsung.da.modelNum": "DA_WM_TP1_21_COMMON|20348141|200",
            "x.com.samsung.da.description": "DA_WM_TP1_21_COMMON_WW5000C/DC92-03495A_B06C"},
    },
    "identity": {"device_id": "washer-di-0001", "name": "Pralka",
                 "model": "DA_WM_TP1_21_COMMON",
                 "info": {"x.com.samsung.da.description": "DA_WM_TP1_21_COMMON_WW5000C"}},
}


class FakeDeviceClient:
    """Atrapa DeviceClient — zwraca dane wybranego urządzenia."""

    dataset = FRIDGE
    last_write = None

    def __init__(self, host, port, cert_pem, key_pem, *, on_push=None):
        self.on_push = on_push

    def connect(self):
        return None

    def list_resources(self):
        return set(type(self).dataset["resources"])

    def read(self, hrefs):
        reps = type(self).dataset["reps"]
        return {h: dict(reps[h]) for h in hrefs if h in reps}

    def discover_resources(self, candidates):
        ds = type(self).dataset
        reps = ds["reps"]
        return set(ds["resources"]) | {h for h in candidates if h in reps}

    def subscribe(self, hrefs):
        return None

    def write(self, href, body):
        type(self).last_write = (href, body)

    def close(self):
        return None


# --- Lodówka z pełnym wyposażeniem (kostkarki, filtr, tryby, energia) -------
import copy as _copy
FRIDGE_FULL = _copy.deepcopy(FRIDGE)
FRIDGE_FULL["resources"] |= {
    "/refrigeration/vs/0", "/icemaker/one/vs/0", "/icemaker/two/vs/0",
    "/filter/waterfilter/vs/0", "/energy/consumption/vs/0",
}
FRIDGE_FULL["reps"].update({
    "/refrigeration/vs/0": {"x.com.samsung.da.rapidFridge": "Off",
                            "x.com.samsung.da.rapidFreezing": "Off"},
    "/icemaker/one/vs/0": {"x.com.samsung.da.iceMaker.state": "On",
                           "x.com.samsung.da.iceMaker.name": "CUBED_ICE"},
    "/icemaker/two/vs/0": {"x.com.samsung.da.iceMaker.state": "Off",
                           "x.com.samsung.da.iceMaker.name": "ICE_BITES"},
    "/filter/waterfilter/vs/0": {"x.com.samsung.da.filterUsage": "42",
                                 "x.com.samsung.da.filterStatus": "normal",
                                 "x.com.samsung.da.filterResetType": ["replaceable"]},
    "/energy/consumption/vs/0": {"x.com.samsung.da.instantaneousPower": "48",
                                 "x.com.samsung.da.cumulativePower": "216620",
                                 "x.com.samsung.da.cumulativeSavedPower": "1500"},
})
FRIDGE_FULL["identity"] = dict(FRIDGE["identity"], device_id="fridge-full-0001")
