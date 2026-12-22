"""Liczby: nastawy temperatury komór lodówki. Zakres z urządzenia."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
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
        SamsungNumber(coordinator, desc)
        for desc in coordinator.present_descriptors("number")
    )


class SamsungNumber(SamsungEntity, NumberEntity):
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, desc) -> None:
        super().__init__(coordinator, desc)
        self._attr_device_class = desc.device_class
        if desc.step is not None:
            self._attr_native_step = desc.step

    @property
    def native_value(self):
        rep = self._rep
        return self._desc.value_fn(rep) if rep and self._desc.value_fn else None

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self._desc.unit_fn and self._rep:
            return self._desc.unit_fn(self._rep)
        return self._desc.unit

    def _range(self):
        rng = (self._rep or {}).get("range")
        if isinstance(rng, (list, tuple)) and len(rng) == 2:
            return float(rng[0]), float(rng[1])
        return None

    @property
    def native_min_value(self) -> float:
        rng = self._range()
        return rng[0] if rng else -30.0

    @property
    def native_max_value(self) -> float:
        rng = self._range()
        return rng[1] if rng else 50.0

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_send_command(self._desc, value)
