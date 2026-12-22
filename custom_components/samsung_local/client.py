"""Blokujący klient DTLS-CoAP do urządzenia Samsung (lodówka/pralka/suszarka).

Cała praca biblioteki `smartthings-local` jest zamknięta tutaj i wołana
wyłącznie z egzekutora Home Assistanta (nigdy z pętli zdarzeń). Jedna sesja
na urządzenie, chroniona blokadą, bo biblioteka utrzymuje pojedyncze trwałe
połączenie, a urządzenie przyjmuje tylko jedno naraz.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

import cbor2
from smartthings_local import errors
from smartthings_local.protocol import ocf_discovery
from smartthings_local.protocol.auth import CertificateAuth
from smartthings_local.protocol.dtls_session import DtlsCoapSession

from .const import FALLBACK_SECURE_PORTS, INFORMATION_HREF, PLAINTEXT_COAP_PORT

_LOGGER = logging.getLogger(__name__)

# Wyjątki biblioteki, które oznaczają „urządzenie/sieć zawiodły" — łapiemy
# tylko klasę bazową, więc nie przeoczymy żadnej podklasy.
TransportError = errors.SmartThingsLocalError


class DeviceError(errors.SmartThingsLocalError):
    """Nasz błąd z czytelnym komunikatem.

    Wyjątki biblioteki są celowo „zredagowane" i nie przyjmują tekstu, więc
    dla własnych warunków (brak sukcesu odczytu, odrzucony zapis) używamy tej
    podklasy — łapie ją ten sam `except TransportError`.
    """

    code = "device"

    def __init__(self, message: str) -> None:
        self.message = message
        Exception.__init__(self, message)


def _rep_from_response(code: int, body: bytes) -> dict | None:
    """Zdekoduj reprezentację OCF z odpowiedzi, albo None gdy nie sukces."""
    if code >> 5 != 2:
        return None
    try:
        value = cbor2.loads(body) if body else {}
    except (cbor2.CBORDecodeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _hrefs_in_links(value: object) -> set[str]:
    """Wyciągnij wszystkie href z odpowiedzi /oic/res (rekurencyjnie)."""
    found: set[str] = set()
    if isinstance(value, dict):
        href = value.get("href")
        if isinstance(href, str):
            found.add(href)
        for item in value.values():
            found |= _hrefs_in_links(item)
    elif isinstance(value, list):
        for item in value:
            found |= _hrefs_in_links(item)
    return found


def read_identity(host: str) -> dict:
    """Odczytaj tożsamość jawnym CoAP (bez certyfikatu, bez chmury).

    Zwraca {'device_id', 'name', 'model', 'info'} z /oic/d i /information/vs/0.
    `info` to surowa reprezentacja /information/vs/0 — służy do rozpoznania
    typu urządzenia. Rzuca TransportError, gdy urządzenie nie odpowie.
    """
    result = ocf_discovery.read_plaintext_ocf_resource(
        host, "/oic/d", port=PLAINTEXT_COAP_PORT
    )
    if not result.successful:
        raise DeviceError(f"{host} nie odpowiedzial na jawny odczyt /oic/d")
    oic_d = _rep_from_response(result.code, result.payload) or {}
    identity = {
        "device_id": oic_d.get("di"),
        "name": oic_d.get("n") or "Urządzenie Samsung",
        "model": None,
        "info": {},
    }

    info_res = ocf_discovery.read_plaintext_ocf_resource(
        host, INFORMATION_HREF, port=PLAINTEXT_COAP_PORT
    )
    if info_res.successful:
        rep = _rep_from_response(info_res.code, info_res.payload) or {}
        identity["info"] = rep
        model = rep.get("x.com.samsung.da.modelNum") or ""
        identity["model"] = model.split("|", 1)[0] or rep.get(
            "x.com.samsung.da.description"
        )
    return identity


def discover_secure_port(host: str) -> int:
    """Znajdź port serwera DTLS, albo zwróć pierwszy z portów awaryjnych."""
    result = ocf_discovery.discover_ocf_secure_ports(
        host, discovery_port=PLAINTEXT_COAP_PORT
    )
    if result.found:
        return result.ports[0]
    return FALLBACK_SECURE_PORTS[0]


class DeviceClient:
    """Trwała sesja DTLS do jednego urządzenia. Wszystkie metody blokujące."""

    def __init__(
        self,
        host: str,
        port: int,
        cert_pem: str,
        key_pem: str,
        *,
        on_push: Callable[[str, dict], None] | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._cert_pem = cert_pem
        self._key_pem = key_pem
        self._on_push = on_push
        self._lock = threading.Lock()
        self._session: DtlsCoapSession | None = None

    def _ensure_session(self) -> DtlsCoapSession:
        if self._session is not None:
            return self._session
        auth = CertificateAuth.from_memory(self._cert_pem, self._key_pem)
        session = DtlsCoapSession(
            self._host,
            self._port,
            auth=auth,
            on_observe_delivery=self._handle_delivery,
        )
        session.connect()
        session.start_reader()
        self._session = session
        return session

    def _handle_delivery(self, delivery) -> None:
        if self._on_push is None:
            return
        rep = delivery.payload
        if isinstance(rep, dict):
            self._on_push(delivery.href, rep)

    def connect(self) -> None:
        with self._lock:
            self._ensure_session()

    def read(self, hrefs: list[str]) -> dict[str, dict]:
        """Odczytaj podane zasoby. Zwraca {href: reprezentacja}."""
        with self._lock:
            session = self._ensure_session()
            data: dict[str, dict] = {}
            for href in hrefs:
                segs = [s for s in href.strip("/").split("/") if s]
                try:
                    code, body = session.get(segs)
                except TransportError:
                    self._close_locked()
                    raise
                rep = _rep_from_response(code, body)
                if rep is not None:
                    data[href] = rep
            return data

    def list_resources(self) -> set[str]:
        """Zbiór href, które urządzenie ogłasza w /oic/res."""
        with self._lock:
            session = self._ensure_session()
            code, body = session.get(["oic", "res"])
        if code >> 5 != 2:
            return set()
        try:
            value = cbor2.loads(body)
        except (cbor2.CBORDecodeError, ValueError):
            return set()
        return _hrefs_in_links(value)

    def discover_resources(self, candidates: list[str]) -> set[str]:
        """Zbiór zasobów urządzenia: z /oic/res plus bezpośrednio sprawdzone.

        /oic/res bywa niepełne lub w formacie nie do sparsowania (Family Hub),
        więc dodatkowo pytamy wprost o znane zasoby — co odpowie sukcesem, to
        istnieje. Dzięki temu wykrywanie nie zależy od kształtu /oic/res.
        """
        found = self.list_resources()
        try:
            probed = self.read(candidates)
        except TransportError:
            probed = {}
        return found | set(probed)

    def subscribe(self, hrefs: list[str]) -> None:
        with self._lock:
            session = self._ensure_session()
            for href in hrefs:
                segs = [s for s in href.strip("/").split("/") if s]
                try:
                    session.subscribe(segs)
                except TransportError as err:
                    _LOGGER.debug("Nie udalo sie zasubskrybowac %s: %s", href, err)

    def write(self, href: str, body: dict) -> None:
        """Zapisz reprezentację do zasobu (komenda sterująca)."""
        segs = [s for s in href.strip("/").split("/") if s]
        with self._lock:
            session = self._ensure_session()
            try:
                code, _ = session.post(segs, cbor2.dumps(body))
            except TransportError:
                self._close_locked()
                raise
        if code >> 5 != 2:
            raise DeviceError(
                f"Urzadzenie odrzucilo zapis do {href} "
                f"(kod CoAP {code >> 5}.{code & 0x1F:02d})"
            )

    def _close_locked(self) -> None:
        session, self._session = self._session, None
        if session is not None:
            try:
                session.abort()
            except Exception:  # noqa: BLE001
                _LOGGER.debug("Blad przy zamykaniu sesji", exc_info=True)

    def close(self) -> None:
        with self._lock:
            session, self._session = self._session, None
        if session is None:
            return
        try:
            session.quiesce_for_close()
            session.close()
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Blad przy zamykaniu sesji", exc_info=True)
            try:
                session.abort()
            except Exception:  # noqa: BLE001
                pass
