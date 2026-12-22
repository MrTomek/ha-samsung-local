"""Przyciski: start, pauza, stop cyklu prania/suszenia."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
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
        SamsungButton(coordinator, desc)
        for desc in coordinator.present_descriptors("button")
    )


class SamsungButton(SamsungEntity, ButtonEntity):
    async def async_press(self) -> None:
        # Payload deskryptora to „wartość" komendy (np. stan 'Run').
        await self.coordinator.async_send_command(self._desc, self._desc.payload)
