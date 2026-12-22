"""Koordynator: jedna sesja DTLS, odpyt co 30 s + push OBSERVE.

Sterowany tabelami z profiles.py — nie wie nic o konkretnym typie urządzenia
poza tym, które deskryptory do niego pasują.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import profiles
from .client import DeviceClient, TransportError
from .const import (
    CONF_CERT_PEM,
    CONF_KEY_PEM,
    CONF_PROFILE,
    CONF_SECURE_PORT,
    DOMAIN,
    POLL_INTERVAL_SECONDS,
    REMOTECTRL_HREF,
)

_LOGGER = logging.getLogger(__name__)

type SamsungConfigEntry = ConfigEntry[SamsungCoordinator]


class SamsungCoordinator(DataUpdateCoordinator[dict[str, dict]]):
    """Utrzymuje {href: reprezentacja} dla zasobów, które urządzenie zgłasza."""

    def __init__(self, hass: HomeAssistant, entry: SamsungConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.data['host']}",
            update_interval=timedelta(seconds=POLL_INTERVAL_SECONDS),
        )
        self.host: str = entry.data["host"]
        self.profile: str = entry.data[CONF_PROFILE]
        self.client = DeviceClient(
            self.host,
            entry.data[CONF_SECURE_PORT],
            entry.data[CONF_CERT_PEM],
            entry.data[CONF_KEY_PEM],
            on_push=self._on_push,
        )
        self.available_resources: set[str] = set()
        # Zasoby czytane przy każdym odpycie — tylko te, których dotyka
        # któryś deskryptor tego profilu i które urządzenie ogłasza.
        self._polled: list[str] = []

    @property
    def _table(self) -> tuple[profiles.Desc, ...]:
        return profiles.descriptors_for(self.profile)

    async def async_discover(self) -> None:
        """Ustal raz obecne zasoby i listę do odpytywania."""
        resources = await self.hass.async_add_executor_job(
            self.client.discover_resources, profiles.candidate_hrefs()
        )
        self.available_resources = resources
        _LOGGER.debug(
            "%s: profil=%s, wykryte zasoby=%s", self.host, self.profile, sorted(resources)
        )
        wanted = {d.href for d in self._table if d.href in resources}
        # Stan sterowania zdalnego potrzebny do bramkowania zapisów.
        if REMOTECTRL_HREF in resources:
            wanted.add(REMOTECTRL_HREF)
        self._polled = sorted(wanted)

    async def _async_update_data(self) -> dict[str, dict]:
        if not self._polled:
            try:
                await self.async_discover()
            except TransportError as err:
                raise UpdateFailed(str(err)) from err
        try:
            fresh = await self.hass.async_add_executor_job(
                self.client.read, self._polled
            )
        except TransportError as err:
            raise UpdateFailed(str(err)) from err
        merged = dict(self.data or {})
        merged.update(fresh)
        return merged

    def present_descriptors(self, platform: str) -> list[profiles.Desc]:
        """Deskryptory danej platformy, które urządzenie faktycznie obsługuje.

        Zasób musi być ogłoszony; dla list wyboru musi też zgłaszać niepustą
        listę opcji (inaczej byłby to martwy select).
        """
        out: list[profiles.Desc] = []
        for desc in self._table:
            if desc.platform != platform or desc.href not in self.available_resources:
                continue
            if desc.platform == "select":
                rep = (self.data or {}).get(desc.href) or {}
                if not (desc.options_fn(rep) if desc.options_fn else []):
                    continue
            out.append(desc)
        return out

    def remote_control_on(self) -> bool:
        """True, gdy sterowanie zdalne jest włączone (lub urządzenie go nie zgłasza)."""
        rep = (self.data or {}).get(REMOTECTRL_HREF)
        if rep is None:
            return True
        return profiles.remote_control_on(rep) is not False

    async def async_send_command(self, desc: profiles.Desc, value: object) -> None:
        """Wyślij komendę opisaną deskryptorem, po zbramkowaniu."""
        if desc.needs_remote_control and not self.remote_control_on():
            raise HomeAssistantError(
                "Włącz sterowanie zdalne na urządzeniu (Smart Control), "
                "żeby móc nim sterować z Home Assistant."
            )
        rep = dict((self.data or {}).get(desc.href) or {})
        rep["_href"] = desc.href
        href, body = desc.write_fn(value, rep, self.available_resources)
        try:
            await self.hass.async_add_executor_job(self.client.write, href, body)
        except TransportError as err:
            raise HomeAssistantError(f"Nie udało się wysłać komendy: {err}") from err
        await self.async_request_refresh()

    @callback
    def _on_push(self, href: str, rep: dict) -> None:
        self.hass.loop.call_soon_threadsafe(self._apply_push, href, rep)

    @callback
    def _apply_push(self, href: str, rep: dict) -> None:
        merged = dict(self.data or {})
        merged[href] = rep
        self.async_set_updated_data(merged)

    async def async_subscribe(self) -> None:
        if self._polled:
            await self.hass.async_add_executor_job(self.client.subscribe, self._polled)

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        await self.hass.async_add_executor_job(self.client.close)
