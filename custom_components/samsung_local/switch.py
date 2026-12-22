"""Przełączniki: szybkie chłodzenie/mrożenie, kostkarki."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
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
        SamsungSwitch(coordinator, desc)
        for desc in coordinator.present_descriptors("switch")
    )


class SamsungSwitch(SamsungEntity, SwitchEntity):
    @property
    def is_on(self) -> bool | None:
        rep = self._rep
        return self._desc.value_fn(rep) if rep and self._desc.value_fn else None

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_send_command(self._desc, True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_send_command(self._desc, False)
