"""Listy wyboru: temperatura prania, wirowanie, poziom suszenia.

Opcje czytane żywcem z urządzenia (lista supported...), nie zakładane.
"""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SamsungConfigEntry
from .entity import SamsungEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SamsungConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        SamsungSelect(coordinator, desc)
        for desc in coordinator.present_descriptors("select")
    )


class SamsungSelect(SamsungEntity, SelectEntity):
    @property
    def options(self) -> list[str]:
        rep = self._rep
        return self._desc.options_fn(rep) if rep and self._desc.options_fn else []

    @property
    def current_option(self) -> str | None:
        rep = self._rep
        value = self._desc.current_fn(rep) if rep and self._desc.current_fn else None
        # HA odrzuca wartość spoza listy opcji — pokaż ją tylko, gdy pasuje.
        return value if value in self.options else None

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_send_command(self._desc, option)
