<p align="center"><img src="assets/logo.png" alt="Samsung Local" width="520"></p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=MrTomek&repository=ha-samsung-local&category=integration">
    <img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Dodaj repozytorium do HACS">
  </a>
</p>
<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg" alt="HACS Custom"></a>
  <img src="https://img.shields.io/badge/wersja-0.1.2-informational.svg" alt="Wersja 0.1.2">
  <img src="https://img.shields.io/badge/licencja-MIT-green.svg" alt="Licencja MIT">
</p>

# Samsung Local

Lokalne sterowanie urządzeniami Samsung w Home Assistant — **bez chmury
SmartThings i bez płatnego planu API**. Wtyczka łączy się z urządzeniem
bezpośrednio w Twojej sieci (protokół OCF po CoAP-over-DTLS), tym samym,
którego używa aplikacja SmartThings do sterowania lokalnego.

Obsługuje **lodówki, pralki i suszarki** Samsunga nowszej generacji
(rodziny `TP1X_REF` oraz `DA_WM_TP1_21`/`TP2_20`). Wtyczka jest celowo lekka:
tworzy tylko te encje, dla których urządzenie zgłasza odpowiedni zasób — zero
encji „na zapas". Dla pełnej obsługi wielu typów sprzętu (piekarniki,
klimatyzacja, zmywarki…) użyj [LocalThings](https://github.com/mbillow/localthings).

## Co dostajesz

Encje powstają **tylko** dla zasobów, które dane urządzenie faktycznie zgłasza.

**Lodówka**

| Encja | Typ | Działanie |
|---|---|---|
| Temperatura chłodziarki / zamrażalnika | sensor | odczyt |
| Nastawa chłodziarki / zamrażalnika | number | **sterowanie** |
| Drzwi chłodziarki / zamrażalnika | binary_sensor | odczyt |
| Szybkie chłodzenie / mrożenie (Power Cool/Freeze) | switch | **sterowanie** |
| Kostkarki (np. „Cubed ice", „Ice Bites") | switch | **sterowanie** |
| Pobór mocy, zużycie energii, zaoszczędzona energia | sensor | odczyt |
| Zużycie i status filtra wody | sensor | odczyt |
| Reset filtra wody | button | **sterowanie** |

Nazwy kostkarek bierzemy wprost z urządzenia. Każda z powyższych encji pojawia
się tylko, jeśli Twój model zgłasza odpowiedni zasób. (Analityka chmury
„Energy difference" oraz drzwi „CoolSelect+" nie są jeszcze mapowane — pierwsze
jest liczone w chmurze Samsunga, drugie wymaga dopasowania do zrzutu konkretnego
modelu.)

**Pralka i suszarka**

| Encja | Typ | Działanie |
|---|---|---|
| Stan (bezczynny/pracuje/pauza) | sensor | odczyt |
| Pozostały czas, postęp | sensor | odczyt |
| Pobór mocy, zużycie energii | sensor | odczyt |
| Pracuje | binary_sensor | odczyt |
| Sterowanie zdalne, blokada rodzicielska | binary_sensor | odczyt |
| Temperatura prania, wirowanie (pralka) | select | **sterowanie** |
| Poziom suszenia (suszarka) | select | **sterowanie** |
| Start, Pauza, Stop | button | **sterowanie** |

Zakresy nastaw i listy opcji (temperatura, wirowanie…) są czytane **żywcem z
urządzenia**, nie zakładane z góry. Aktualizacje przychodzą natychmiast przez
OBSERVE (push); gdy firmware go pominie, stan odświeża odpyt co 30 s.

Sterowanie cyklem i nastawami wymaga włączonego **Sterowania zdalnego**
(Smart Control) na urządzeniu — inaczej wtyczka zgłosi błąd zamiast po cichu
zignorować komendę. Zatrzymanie (Stop) działa zawsze.

## Jak to działa (i dlaczego bez opłaty)

- Protokół realizuje biblioteka [`smartthings-local`](https://github.com/QuiteYellow/SmartThings-Local)
  (MIT); wtyczka to cienka warstwa Home Assistanta nad nią.
- Urządzenie autoryzuje klienta po **UUID** z fabrycznej listy ACL, wpisanym w
  podmiot certyfikatu. To stała opublikowana przez Samsunga, więc wtyczka
  generuje **samopodpisany** certyfikat lokalnie — bez prywatnego klucza
  Samsunga i bez kontaktu z chmurą.
- Po dodaniu wtyczka nie łączy się z serwerami Samsunga. (Samo urządzenie nadal
  utrzymuje swoje połączenie z chmurą — tego wtyczka nie zmienia.)

## Wymagania wstępne

1. Urządzenie i Home Assistant w tej samej sieci LAN.
2. **Stały adres IP** urządzenia (rezerwacja w routerze — zalecane).
3. Firmware wspierający lokalne DTLS (większość sprzętu od ~2022). Szybki test
   z dowolnego komputera w sieci:

   ```sh
   nmap -Pn -sU -p 49152-49160 <IP-urządzenia>
   ```

   Port **49154** (lub 49153/49155) w stanie `open` oznacza, że lokalne API
   prawdopodobnie jest dostępne. Pełny, rozstrzygający test (czy uścisk DTLS się
   powiedzie) daje skrypt [`tools/probe_fridge.py`](tools/probe_fridge.py).

> **Uwaga o najnowszych pralkach/suszarkach (seria „C", 2024+).** Część z nich
> to generacja **OCF-PKI**, która odrzuca samopodpisany certyfikat
> (`alert=unknown_ca`) — wtedy sterowanie lokalne tą wtyczką nie wejdzie. To
> ograniczenie firmware, nie wtyczki. Sprawdź skryptem wyżej, zanim wrzucisz
> sprzęt do automatyzacji.

## Instalacja (HACS)

**Najszybciej:** kliknij przycisk **„Dodaj repozytorium do HACS"** na górze tego README — otworzy on Twój Home Assistant i doda to repozytorium. Potem tylko **Download** i restart.

Ręcznie:

1. HACS → menu (⋮) → **Custom repositories** → wklej adres tego repo, kategoria
   **Integration**.
2. Wyszukaj **Samsung Local**, pobierz, zrestartuj Home Assistant.
3. **Ustawienia → Urządzenia i usługi → Dodaj integrację → Samsung Local**,
   podaj adres IP urządzenia.

Bez HACS: skopiuj `custom_components/samsung_local/` do katalogu
`custom_components/` swojej instalacji i zrestartuj.

## Rozwiązywanie problemów

| Komunikat | Znaczenie | Co zrobić |
|---|---|---|
| „Pod tym adresem nie ma lokalnego API" | jawny CoAP (5683) nie odpowiedział | sprawdź IP; upewnij się, że sprzęt jest w Wi-Fi |
| „szyfrowana sesja (DTLS) się nie powiodła" | port jest, ale uścisk padł | inny klient może być połączony; przy serii „C" patrz uwaga wyżej |
| „to nie jest lodówka, pralka ani suszarka" | urządzenie działa, ale nie ma profilu | zgłoś w Issues ze zrzutem `/oic/res` |
| trzeba włączyć Sterowanie zdalne | komenda zablokowana | włącz Smart Control na urządzeniu |

## Podziękowania i licencja

Wiedza o protokole pochodzi z projektów
[SmartThings-Local](https://github.com/QuiteYellow/SmartThings-Local) i
[LocalThings](https://github.com/mbillow/localthings) (oba MIT). Ta wtyczka: MIT.
Niepowiązana z Samsungiem ani Home Assistant. Używasz na własną odpowiedzialność.

## Wersjonowanie

Wersje numerujemy wg [SemVer](https://semver.org) (`MAJOR.MINOR.PATCH`) w polu
`version` w `manifest.json`. Każde wydanie ma tag `vX.Y.Z`; po wypchnięciu taga
workflow „Release" sam publikuje wydanie na GitHubie, a HACS pokazuje je jako
dostępną aktualizację. Pełna historia zmian jest w wydaniach repozytorium.
