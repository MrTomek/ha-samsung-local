#!/usr/bin/env python3
"""Sprawdza, czy lodówka Samsung przyjmie lokalne sterowanie — zanim
zainstalujesz wtyczkę w Home Assistant.

Robi dokładnie to, co robi przepływ konfiguracji wtyczki:
  1. jawny odczyt tożsamości (/oic/d) po CoAP,
  2. znalezienie bezpiecznego portu DTLS,
  3. wygenerowanie samopodpisanego certyfikatu ze stałym UUID,
  4. uścisk DTLS + uwierzytelniony odczyt — to jedyny dowód, że certyfikat
     został zaakceptowany.

Nic nie zmienia w lodówce. Nie łączy się z chmurą Samsunga.

Użycie:
    pip install smartthings-local cbor2 cryptography
    python probe_fridge.py <IP-lodówki>
"""

from __future__ import annotations

import datetime
import sys

DEFAULT_CLIENT_UUID = "ab0b0ac4-aae9-4958-a04d-8ec36fe1b2f9"
FALLBACK_PORTS = (49154, 49155, 49153)


def mint_self_signed(uuid: str) -> tuple[str, str]:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "KR"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Samsung Electronics"),
            x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, f"uuid:{uuid}"),
            x509.NameAttribute(NameOID.COMMON_NAME, f"urn:uuid:{uuid}"),
        ]
    )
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


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Użycie: python probe_fridge.py <IP-lodówki> [UUID]")
        return 2
    host = argv[1]
    uuid = argv[2] if len(argv) > 2 else DEFAULT_CLIENT_UUID

    import cbor2
    from smartthings_local import errors
    from smartthings_local.protocol import ocf_discovery
    from smartthings_local.protocol.auth import CertificateAuth
    from smartthings_local.protocol.dtls_session import DtlsCoapSession

    # 1. Tożsamość jawnym CoAP
    print(f"[1/4] Jawny odczyt /oic/d z {host}:5683 …")
    res = ocf_discovery.read_plaintext_ocf_resource(host, "/oic/d", port=5683)
    if not res.successful:
        print("  ✖ Brak odpowiedzi. Pod tym adresem nie ma lokalnego API OCF.")
        print("    Sprawdź IP i czy lodówka jest w Wi-Fi.")
        return 1
    oic_d = cbor2.loads(res.payload) if res.payload else {}
    print(f"  ✔ Odpowiedziała: di={oic_d.get('di')}  n={oic_d.get('n')!r}")

    # 2. Bezpieczny port
    print("[2/4] Szukam portu DTLS …")
    ports = ocf_discovery.discover_ocf_secure_ports(host, discovery_port=5683)
    port = ports.ports[0] if ports.found else FALLBACK_PORTS[0]
    print(f"  ✔ Port: {port}")

    # 3. Certyfikat
    print("[3/4] Generuję samopodpisany certyfikat …")
    cert_pem, key_pem = mint_self_signed(uuid)
    print("  ✔ Gotowy (nic nie wysłano do lodówki).")

    # 4. Uścisk + uwierzytelniony odczyt
    print(f"[4/4] Łączę DTLS i próbuję uwierzytelnionego odczytu …")
    auth = CertificateAuth.from_memory(cert_pem, key_pem)
    sess = DtlsCoapSession(host, port, auth=auth)
    try:
        sess.connect(timeout=12.0)
        sess.start_reader()
        code, body = sess.get(["oic", "d"])
    except errors.SmartThingsLocalError as err:
        print(f"  ✖ Uścisk/odczyt nie powiódł się: {type(err).__name__}: {err}")
        print()
        print("WERDYKT: lodówka NIE przyjmuje tego certyfikatu lokalnie.")
        print("To znane ograniczenie części modeli Family Hub (TP1X_REF).")
        return 1
    finally:
        try:
            sess.abort()
        except Exception:
            pass

    if code >> 5 == 2:
        print("  ✔ Uwierzytelniony odczyt OK (kod 2.xx).")
        print()
        print("WERDYKT: ✅ lodówka przyjmuje lokalne sterowanie. Śmiało instaluj wtyczkę.")
        return 0
    print(f"  ✖ Odczyt zwrócił kod {code >> 5}.{code & 0x1F:02d} (nie sukces).")
    print()
    print("WERDYKT: połączenie weszło, ale odczyt odrzucony — sterowanie wątpliwe.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
