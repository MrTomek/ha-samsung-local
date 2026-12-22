"""Wspólna baza encji — jedno urządzenie HA, jedna encja na deskryptor."""

from __future__ import annotations

from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import profiles
from .const import CONF_DEVICE_ID, CONF_MODEL, DOMAIN
from .coordinator import SamsungCoordinator


class SamsungEntity(CoordinatorEntity[SamsungCoordinator]):
    """Baza: wiąże encję z urządzeniem i z jednym deskryptorem zasobu."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SamsungCoordinator, desc: profiles.Desc) -> None:
        super().__init__(coordinator)
        self._desc = desc
        entry = coordinator.config_entry
        device_id = entry.data.get(CONF_DEVICE_ID) or entry.entry_id
        self._attr_unique_id = f"{device_id}_{desc.key}"
        if desc.name_field:
            # Nazwę podaje urządzenie (np. kostkarka: "Cubed ice" / "Ice Bites").
            rep = (coordinator.data or {}).get(desc.href) or {}
            raw = rep.get(desc.name_field)
            mapped = (desc.name_map or {}).get(raw) if raw else None
            self._attr_name = mapped or desc.name
        else:
            # Nazwa pochodzi z tłumaczeń (translations/*.json) po tym kluczu.
            self._attr_translation_key = desc.translation_key
        self._attr_icon = desc.icon
        if desc.entity_category:
            from homeassistant.const import EntityCategory

            self._attr_entity_category = EntityCategory(desc.entity_category)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            manufacturer="Samsung",
            model=entry.data.get(CONF_MODEL),
            name=entry.title,
        )

    @property
    def _rep(self) -> dict | None:
        """Aktualna reprezentacja zasobu tej encji, albo None."""
        return (self.coordinator.data or {}).get(self._desc.href)

    @property
    def available(self) -> bool:
        # Przyciski działają także bez świeżego odczytu (to komendy).
        if self._desc.platform == "button":
            return super().available
        return super().available and self._rep is not None
