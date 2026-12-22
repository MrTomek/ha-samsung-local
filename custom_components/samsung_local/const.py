"""Stałe integracji Samsung Local.

Wartości wynikają z realnych zrzutów urządzeń rodziny TP1X_REF (lodówki) oraz
DA_WM_TP1_21_COMMON (pralki i suszarki), zebranych w projekcie SmartThings-Local.
Nic tu nie jest spekulacją „na zapas".
"""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "samsung_local"

# Tożsamość, którą fabryczna lista ACL urządzenia autoryzuje z pełnym dostępem.
# Stała opublikowana w podmiocie publicznego certyfikatu Samsunga; nie rotuje,
# więc wtyczka nie musi kontaktować się z chmurą. Źródło: setup_cert.py.
DEFAULT_CLIENT_UUID: Final = "ab0b0ac4-aae9-4958-a04d-8ec36fe1b2f9"

# Jawny kanał wykrywania OCF (CoAP bez szyfrowania) — tylko tożsamość i port.
PLAINTEXT_COAP_PORT: Final = 5683
# Serwer DTLS nasłuchuje na jednym z tych portów UDP; najczęściej 49154.
FALLBACK_SECURE_PORTS: Final = (49154, 49155, 49153)

CONF_SECURE_PORT: Final = "secure_port"
CONF_CLIENT_UUID: Final = "client_uuid"
CONF_CERT_PEM: Final = "cert_pem"
CONF_KEY_PEM: Final = "key_pem"
CONF_DEVICE_ID: Final = "device_id"
CONF_MODEL: Final = "model"
CONF_PROFILE: Final = "profile"

# Odpyt zabezpieczający, gdy nie przyjdzie push OBSERVE.
POLL_INTERVAL_SECONDS: Final = 30

# Typy urządzeń, które wtyczka rozumie.
PROFILE_FRIDGE: Final = "fridge"
PROFILE_WASHER: Final = "washer"
PROFILE_DRYER: Final = "dryer"

INFORMATION_HREF: Final = "/information/vs/0"
VENDOR_TEMPERATURES_HREF: Final = "/temperatures/vs/0"
OPERATIONAL_HREF: Final = "/operational/state/vs/0"
REMOTECTRL_HREF: Final = "/remotectrl/vs/0"


def detect_profile(resources: set[str], info: dict | None) -> str | None:
    """Rozpoznaj typ urządzenia po zasobach i numerze modelu.

    Zwraca PROFILE_* albo None, gdy to nie jest urządzenie, które wtyczka
    obsługuje. Lodówkę poznajemy po zasobach temperatury/drzwi; pralkę i
    suszarkę po zasobie stanu cyklu, a między sobą — po opisie modelu
    (DA_WM..._DVxxxx = suszarka) lub polu dryLevel.
    """
    if any(h.startswith("/temperature/desired/") for h in resources) or any(
        h.startswith("/door/") for h in resources
    ):
        return PROFILE_FRIDGE
    if OPERATIONAL_HREF in resources:
        desc = ""
        if info:
            desc = (
                str(info.get("x.com.samsung.da.description", ""))
                + " "
                + str(info.get("x.com.samsung.da.modelNum", ""))
            ).upper()
        if "_DV" in desc or "DRYER" in desc:
            return PROFILE_DRYER
        if "_WW" in desc or "_WD" in desc or "_WF" in desc or "WASHER" in desc:
            return PROFILE_WASHER
        # Gdy opis nie rozstrzyga, zdecyduje obecność pól przy pierwszym
        # odczycie (patrz profiles.resolve_laundry_kind).
        return PROFILE_WASHER
    return None
