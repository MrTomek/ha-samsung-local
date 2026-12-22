"""Sensory: temperatury, stan cyklu, pozostały czas, postęp, energia."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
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
        SamsungSensor(coordinator, desc)
        for desc in coordinator.present_descriptors("sensor")
    )


class SamsungSensor(SamsungEntity, SensorEntity):
    def __init__(self, coordinator, desc) -> None:
        super().__init__(coordinator, desc)
        self._attr_device_class = desc.device_class
        self._attr_state_class = desc.state_class
        if desc.unit:
            self._attr_native_unit_of_measurement = desc.unit

    @property
    def native_value(self):
        rep = self._rep
        return self._desc.value_fn(rep) if rep and self._desc.value_fn else None

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self._desc.unit_fn and self._rep:
            return self._desc.unit_fn(self._rep)
        return self._desc.unit
