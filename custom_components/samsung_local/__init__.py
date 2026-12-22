"""Samsung Local — lokalne sterowanie urządzeniami Samsung bez chmury."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .client import TransportError
from .coordinator import SamsungConfigEntry, SamsungCoordinator

# Platformy, których w ogóle używamy. Która encja powstanie, decyduje profil
# urządzenia i to, czy zgłasza dany zasób (patrz coordinator.present_descriptors).
PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(hass: HomeAssistant, entry: SamsungConfigEntry) -> bool:
    """Uruchom wpis: połącz, wykryj zasoby, pierwszy odczyt, subskrypcja."""
    coordinator = SamsungCoordinator(hass, entry)
    try:
        await coordinator.async_discover()
    except TransportError as err:
        raise ConfigEntryNotReady(
            f"Urządzenie {coordinator.host} nie odpowiada: {err}"
        ) from err

    await coordinator.async_config_entry_first_refresh()
    # Push jest dodatkiem do odpytu; jego brak nie blokuje startu.
    await coordinator.async_subscribe()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SamsungConfigEntry) -> bool:
    """Zatrzymaj wpis i zamknij sesję."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_shutdown()
    return unloaded
