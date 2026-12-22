"""Przepływ konfiguracji: adres IP → działające połączenie lokalne."""

from __future__ import annotations

import datetime
import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST

from . import profiles
from .client import (
    DeviceClient,
    TransportError,
    discover_secure_port,
    read_identity,
)
from .const import (
    CONF_CERT_PEM,
    CONF_CLIENT_UUID,
    CONF_DEVICE_ID,
    CONF_KEY_PEM,
    CONF_MODEL,
    CONF_PROFILE,
    CONF_SECURE_PORT,
    DEFAULT_CLIENT_UUID,
    DOMAIN,
    PROFILE_DRYER,
    PROFILE_WASHER,
    detect_profile,
)

_LOGGER = logging.getLogger(__name__)

# Nazwa typu urządzenia pokazywana w tytule wpisu.
_PROFILE_NAME = {
    "fridge": "Lodówka",
    PROFILE_WASHER: "Pralka",
    PROFILE_DRYER: "Suszarka",
}


def _uuid_subject(uuid: str):
    """Podmiot X.509, po którym urządzenie autoryzuje klienta.

    TizenRT szuka tożsamości przez memmem(subject, "uuid:"), więc token
    `uuid:` musi znaleźć się w RDN. (Kształt za SmartThings-Local/setup_cert.py.)
    """
    from cryptography import x509
    from cryptography.x509.oid import NameOID

    return x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "KR"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Samsung Electronics"),
            x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, f"uuid:{uuid}"),
            x509.NameAttribute(NameOID.COMMON_NAME, f"urn:uuid:{uuid}"),
        ]
    )


def mint_self_signed(uuid: str) -> tuple[str, str]:
    """Świeży, samopodpisany certyfikat klienta z UUID w podmiocie.

    Urządzenia rodziny AC14K_M/TP1X autoryzują po UUID z listy ACL i nie
    sprawdzają wystawcy ani podpisu, więc samopodpisany wystarcza. Bez CA
    Samsunga i bez kontaktu z chmurą. Zwraca (certyfikat_pem, klucz_pem).
    """
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = _uuid_subject(uuid)
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=3650))
        .sign(key, hashes.SHA256())
    )
    return (
        cert.public_bytes(serialization.Encoding.PEM).decode(),
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode(),
    )


class SamsungLocalConfigFlow(ConfigFlow, domain=DOMAIN):
    """Dodawanie urządzenia po adresie IP."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            uuid = (user_input.get(CONF_CLIENT_UUID) or DEFAULT_CLIENT_UUID).strip()
            try:
                info = await self._async_validate(host, uuid)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except NoLocalApi:
                errors["base"] = "no_local_api"
            except UnsupportedDevice:
                errors["base"] = "unsupported_device"
            else:
                await self.async_set_unique_id(info[CONF_DEVICE_ID])
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                return self.async_create_entry(title=info["title"], data=info["data"])

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Optional(CONF_CLIENT_UUID, default=DEFAULT_CLIENT_UUID): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def _async_validate(self, host: str, uuid: str) -> dict[str, Any]:
        """Potwierdź, że pod adresem jest obsługiwane urządzenie."""
        # 1. Tożsamość jawnym CoAP — brak odpowiedzi = brak lokalnego API.
        try:
            identity = await self.hass.async_add_executor_job(read_identity, host)
        except TransportError as err:
            raise NoLocalApi(str(err)) from err
        if not identity.get("device_id"):
            raise NoLocalApi("Urządzenie nie podało identyfikatora /oic/d")

        # 2. Port + 3. certyfikat + 4. połączenie i odczyt listy zasobów.
        port = await self.hass.async_add_executor_job(discover_secure_port, host)
        cert_pem, key_pem = await self.hass.async_add_executor_job(mint_self_signed, uuid)
        client = DeviceClient(host, port, cert_pem, key_pem)
        try:
            await self.hass.async_add_executor_job(client.connect)
            resources = await self.hass.async_add_executor_job(
                client.discover_resources, profiles.candidate_hrefs()
            )
        except TransportError as err:
            raise CannotConnect(str(err)) from err
        finally:
            await self.hass.async_add_executor_job(client.close)

        # 5. Rozpoznaj typ urządzenia — inaczej nie wiemy, jakie encje tworzyć.
        profile = detect_profile(resources, identity.get("info"))
        if profile is None:
            raise UnsupportedDevice(f"{host} to nieobsługiwany typ urządzenia")

        model = identity.get("model")
        base = _PROFILE_NAME.get(profile, "Urządzenie Samsung")
        title = f"{base} ({model})" if model else base
        return {
            "title": title,
            CONF_DEVICE_ID: identity["device_id"],
            "data": {
                CONF_HOST: host,
                CONF_SECURE_PORT: port,
                CONF_CLIENT_UUID: uuid,
                CONF_CERT_PEM: cert_pem,
                CONF_KEY_PEM: key_pem,
                CONF_DEVICE_ID: identity["device_id"],
                CONF_MODEL: model,
                CONF_PROFILE: profile,
            },
        }


class CannotConnect(Exception):
    """Urządzenie ma lokalne API, ale sesja DTLS się nie powiodła."""


class NoLocalApi(Exception):
    """Pod adresem nie ma lokalnego API OCF."""


class UnsupportedDevice(Exception):
    """To nie jest lodówka, pralka ani suszarka, którą wtyczka obsługuje."""
