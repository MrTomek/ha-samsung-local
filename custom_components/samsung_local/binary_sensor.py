"""Czujniki binarne: drzwi, pracuje, sterowanie zdalne, blokada."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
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
        SamsungBinarySensor(coordinator, desc)
        for desc in coordinator.present_descriptors("binary_sensor")
    )


class SamsungBinarySensor(SamsungEntity, BinarySensorEntity):
    def __init__(self, coordinator, desc) -> None:
        super().__init__(coordinator, desc)
        self._attr_device_class = desc.device_class

    @property
    def is_on(self) -> bool | None:
        rep = self._rep
        return self._desc.value_fn(rep) if rep and self._desc.value_fn else None
