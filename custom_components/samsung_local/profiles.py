"""Opis encji dla każdego typu urządzenia.

Jedna tabela na typ. Każdy wpis mapuje jeden realny zasób OCF na jedną encję
Home Assistanta — encja powstaje tylko wtedy, gdy urządzenie ten zasób zgłasza
(a dla list wyboru: gdy zgłasza też listę opcji). Zero encji „na zapas".

Funkcje wartości są celowo małe i trzymane tutaj, żeby platformy (sensor.py,
number.py, …) pozostały generyczne i krótkie.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .const import (
    INFORMATION_HREF,
    OPERATIONAL_HREF,
    PROFILE_DRYER,
    PROFILE_FRIDGE,
    PROFILE_WASHER,
    REMOTECTRL_HREF,
    VENDOR_TEMPERATURES_HREF,
)

# --- jednostki temperatury czytane żywcem z urządzenia -----------------------
_TEMP_UNITS = {"C": "°C", "CELSIUS": "°C", "F": "°F", "FAHRENHEIT": "°F"}


def temp_unit(rep: dict) -> str:
    return _TEMP_UNITS.get(str(rep.get("units", "")).upper(), "°C")


# --- stan cyklu pralki/suszarki ---------------------------------------------
_STATE = "x.com.samsung.da.state"
_PROGRESS = "x.com.samsung.da.progress"
_PCT = "x.com.samsung.da.progressPercentage"
_REMAINING = "x.com.samsung.da.remainingTime"

# Surowe stany Samsunga → wspólne wartości, które pokazujemy użytkownikowi.
_STATE_MAP = {
    "Ready": "idle",
    "Run": "active",
    "Running": "active",
    "Pause": "pause",
    "Paused": "pause",
    "End": "idle",
    "Stop": "idle",
}


def machine_state(rep: dict) -> str | None:
    raw = rep.get(_STATE)
    return _STATE_MAP.get(raw, raw) if raw is not None else None


def _is_active(rep: dict) -> bool:
    return _STATE_MAP.get(rep.get(_STATE)) == "active"


def is_running(rep: dict) -> bool:
    """Działa, dopóki cykl nie dobiegł końca (firmware trzyma 'Run' po Finish)."""
    return _is_active(rep) and rep.get(_PROGRESS) != "Finish"


def remaining_minutes(rep: dict) -> int | None:
    """'HH:MM:SS' → minuty. 0, gdy urządzenie stoi (firmware zostawia stary czas)."""
    raw = rep.get(_REMAINING)
    if not raw or ":" not in str(raw):
        return None
    if rep.get(_PROGRESS) == "Finish" or _STATE_MAP.get(rep.get(_STATE)) == "idle":
        return 0
    try:
        h, m, *rest = (int(x) for x in str(raw).split(":"))
    except ValueError:
        return None
    s = rest[0] if rest else 0
    return h * 60 + m + (1 if s >= 30 else 0)


def progress_pct(rep: dict) -> int | None:
    if not _is_active(rep):
        return 0
    try:
        return int(rep.get(_PCT))
    except (TypeError, ValueError):
        return None


# --- energia ----------------------------------------------------------------
_INSTANT = "x.com.samsung.da.instantaneousPower"
_CUMULATIVE = "x.com.samsung.da.cumulativePower"
# Wartość-wypełniacz, którą firmware podaje, gdy nie ma pomiaru.
_DEAD_POWER = "-500"


def instant_power(rep: dict) -> float | None:
    raw = rep.get(_INSTANT)
    if raw in (None, _DEAD_POWER):
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def energy_kwh(rep: dict) -> float | None:
    """Licznik żywotny w Wh → kWh. 0/ujemne traktujemy jak brak (chwilowe po
    utracie połączenia), by nie fałszować licznika total_increasing w HA."""
    try:
        wh = float(rep.get(_CUMULATIVE))
    except (TypeError, ValueError):
        return None
    return round(wh / 1000.0, 3) if wh > 0 else None


# --- blokada / sterowanie zdalne --------------------------------------------
def kids_lock_on(rep: dict) -> bool | None:
    v = rep.get("value")
    return bool(v) if v is not None else None


def remote_control_on(rep: dict) -> bool | None:
    v = rep.get("x.com.samsung.da.remoteControlEnabled")
    return str(v).lower() == "true" if v is not None else None


# --- zapisy sterujące pralki/suszarki ---------------------------------------
def _state_write(payload: str):
    def write(value: Any, rep: dict, resources: dict) -> tuple[str, dict]:
        return OPERATIONAL_HREF, {_STATE: payload}

    return write


def _washer_field_write(field_name: str):
    def write(value: Any, rep: dict, resources: dict) -> tuple[str, dict]:
        return "/washer/vs/0", {f"x.com.samsung.da.{field_name}": str(value)}

    return write


def _washer_options(field_name: str):
    # Lista opcji ma klucz z wielką literą pola: waterTemperature →
    # supportedWaterTemperature. Wartość bieżąca zostaje przy małej.
    supported = f"supported{field_name[:1].upper()}{field_name[1:]}"

    def options(rep: dict) -> list[str]:
        raw = rep.get(f"x.com.samsung.da.{supported}") or []
        # „None" na liście to brak wyboru — nie pokazujemy go jako opcji.
        return [str(x) for x in raw if str(x) != "None"]

    return options


def _washer_current(field_name: str):
    def current(rep: dict) -> str | None:
        v = rep.get(f"x.com.samsung.da.{field_name}")
        return str(v) if v is not None else None

    return current


# --- nastawa temperatury lodówki --------------------------------------------
def _setpoint_write(item_id: str):
    def write(value: float, rep: dict, resources: set[str]) -> tuple[str, dict]:
        v = round(float(value))
        # Na płytach TP1X tylko zasób producenta realnie zatwierdza zmianę.
        if VENDOR_TEMPERATURES_HREF in resources:
            return VENDOR_TEMPERATURES_HREF, {
                "x.com.samsung.da.items": [
                    {"x.com.samsung.da.id": item_id, "x.com.samsung.da.desired": str(v)}
                ]
            }
        # Zasób bezpośredni — ścieżka zależna od komory, stąd z reprezentacji.
        return rep["_href"], {"temperature": v}

    return write


@dataclass(frozen=True)
class Desc:
    """Opis jednej encji. Pola nieużywane przez dany typ zostają puste."""

    platform: str
    key: str
    href: str
    translation_key: str
    name: str
    device_class: str | None = None
    state_class: str | None = None
    entity_category: str | None = None
    icon: str | None = None
    # odczyt
    value_fn: Callable[[dict], Any] | None = None
    unit: str | None = None
    unit_fn: Callable[[dict], str] | None = None
    # number: zakres z reprezentacji ([min,max] w polu 'range')
    number_range: bool = False
    step: float | None = None
    # select
    options_fn: Callable[[dict], list[str]] | None = None
    current_fn: Callable[[dict], str | None] | None = None
    # button: payload do przekazania write_fn
    payload: str | None = None
    # zapis sterujący
    write_fn: Callable[..., tuple[str, dict]] | None = None
    needs_remote_control: bool = False


def _temp_sensor(key, segment, name) -> Desc:
    return Desc(
        "sensor", key, f"/temperature/current/{segment}/0", key, name,
        device_class="temperature", state_class="measurement",
        value_fn=lambda rep: rep.get("temperature"), unit_fn=temp_unit,
    )


def _setpoint(key, segment, name, item_id) -> Desc:
    return Desc(
        "number", key, f"/temperature/desired/{segment}/0", key, name,
        device_class="temperature", entity_category="config", step=1.0,
        number_range=True, unit_fn=temp_unit,
        value_fn=lambda rep: rep.get("temperature"),
        write_fn=_setpoint_write(item_id),
    )


def _door(key, segment, name) -> Desc:
    return Desc(
        "binary_sensor", key, f"/door/{segment}/0", key, name,
        device_class="door",
        value_fn=lambda rep: str(rep.get("openState", "")).lower() == "open"
        if rep.get("openState") is not None else None,
    )


FRIDGE: tuple[Desc, ...] = (
    _temp_sensor("fridge_temperature", "cooler", "Temperatura chłodziarki"),
    _temp_sensor("freezer_temperature", "freezer", "Temperatura zamrażalnika"),
    _setpoint("fridge_setpoint", "cooler", "Nastawa chłodziarki", "1"),
    _setpoint("freezer_setpoint", "freezer", "Nastawa zamrażalnika", "0"),
    _door("fridge_door", "cooler", "Drzwi chłodziarki"),
    _door("freezer_door", "freezer", "Drzwi zamrażalnika"),
)


def _laundry_common() -> tuple[Desc, ...]:
    return (
        Desc("sensor", "machine_state", OPERATIONAL_HREF, "machine_state", "Stan",
             device_class="enum", icon="mdi:state-machine", value_fn=machine_state),
        Desc("sensor", "remaining", OPERATIONAL_HREF, "remaining", "Pozostały czas",
             unit="min", device_class="duration", icon="mdi:timer-sand",
             value_fn=remaining_minutes),
        Desc("sensor", "progress", OPERATIONAL_HREF, "progress", "Postęp",
             unit="%", state_class="measurement", icon="mdi:progress-clock",
             value_fn=progress_pct),
        Desc("binary_sensor", "running", OPERATIONAL_HREF, "running", "Pracuje",
             device_class="running", value_fn=is_running),
        Desc("binary_sensor", "remote_control", "/remotectrl/vs/0", "remote_control",
             "Sterowanie zdalne", entity_category="diagnostic",
             value_fn=remote_control_on),
        Desc("binary_sensor", "child_lock", "/kidslock/0", "child_lock",
             "Blokada rodzicielska", icon="mdi:lock", value_fn=kids_lock_on),
        Desc("sensor", "power", "/energy/consumption/vs/0", "power", "Pobór mocy",
             unit="W", device_class="power", state_class="measurement",
             value_fn=instant_power),
        Desc("sensor", "energy", "/energy/consumption/vs/0", "energy", "Zużycie energii",
             unit="kWh", device_class="energy", state_class="total_increasing",
             value_fn=energy_kwh),
        Desc("button", "start", OPERATIONAL_HREF, "start", "Start",
             icon="mdi:play", payload="Run", write_fn=_state_write("Run"),
             needs_remote_control=True),
        Desc("button", "pause", OPERATIONAL_HREF, "pause", "Pauza",
             icon="mdi:pause", payload="Pause", write_fn=_state_write("Pause"),
             needs_remote_control=True),
        # Zatrzymanie to kierunek bezpieczny — nie wymaga sterowania zdalnego.
        Desc("button", "stop", OPERATIONAL_HREF, "stop", "Stop",
             icon="mdi:stop", payload="Ready", write_fn=_state_write("Ready"),
             needs_remote_control=False),
    )


def _washer_select(key, field_name, name, icon) -> Desc:
    return Desc(
        "select", key, "/washer/vs/0", key, name, icon=icon,
        entity_category="config", needs_remote_control=True,
        options_fn=_washer_options(field_name),
        current_fn=_washer_current(field_name),
        write_fn=_washer_field_write(field_name),
    )


WASHER: tuple[Desc, ...] = _laundry_common() + (
    _washer_select("water_temperature", "waterTemperature",
                   "Temperatura prania", "mdi:thermometer-water"),
    _washer_select("spin_level", "spinLevel", "Wirowanie", "mdi:rotate-3d-variant"),
)

DRYER: tuple[Desc, ...] = _laundry_common() + (
    _washer_select("dry_level", "dryLevel", "Poziom suszenia", "mdi:tumble-dryer"),
)

TABLES: dict[str, tuple[Desc, ...]] = {
    PROFILE_FRIDGE: FRIDGE,
    PROFILE_WASHER: WASHER,
    PROFILE_DRYER: DRYER,
}


def resolve_laundry_kind(washer_rep: dict | None) -> str:
    """Rozróżnij pralkę od suszarki po polach /washer/vs/0, gdy opis nie pomógł."""
    if washer_rep and "x.com.samsung.da.dryLevel" in washer_rep:
        return PROFILE_DRYER
    return PROFILE_WASHER


def descriptors_for(profile: str) -> tuple[Desc, ...]:
    return TABLES.get(profile, ())


def candidate_hrefs() -> list[str]:
    """Wszystkie zasoby, których dotyka którykolwiek profil.

    Używane do wykrywania przez bezpośrednie sondowanie: niektóre urządzenia
    (np. Family Hub) nie wymieniają wszystkiego w /oic/res albo zwracają je w
    formacie, którego nie da się jednoznacznie sparsować. Pytamy więc wprost —
    co odpowie sukcesem, to istnieje.
    """
    hrefs = {
        OPERATIONAL_HREF,
        REMOTECTRL_HREF,
        VENDOR_TEMPERATURES_HREF,
        INFORMATION_HREF,
    }
    for table in TABLES.values():
        for desc in table:
            hrefs.add(desc.href)
    return sorted(hrefs)
