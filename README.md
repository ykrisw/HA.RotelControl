# HA.RotelControl

**1.1.0 FINAL STABLE** · Home Assistant Core **2026.12.2** · Apache 2.0

[Polski](#polski) · [English](#english)

## Polski

HA.RotelControl steruje urządzeniem ROTEL przez lokalne połączenie TCP.
Panel, kreator i ustawienia używają języka interfejsu Home Assistant.
Angielski jest językiem awaryjnym. Panel obsługuje zasilanie, wybór źródła,
głośność 0–96, wyciszenie i odczyt częstotliwości cyfrowej. Wyświetla MIN
przy 0 oraz MAX przy 96. Model docelowy to RC‑1572MKII. Użytkownik potwierdził działanie Preview 2
na tym modelu. Wersja 1.1.0 zachowuje funkcje i wygląd Preview 2.

[Archiwalna procedura migracji z integracji `rotel`](docs/preview-1-migracja.md).

### Instalacja i ustawienia

1. W Marketplace wybierz repozytorium `ykrisw/HA.RotelControl` w kategorii
   **Integracja**. W razie potrzeby dodaj jego adres w menu repozytoriów
   niestandardowych. Wybierz stabilną wersję **v1.1.0**.
2. Zainstaluj integrację. Jeśli Marketplace poprosi o restart Core, wykonaj
   go w interfejsie Home Assistant.
3. W **Ustawienia → Urządzenia oraz usługi → Dodaj integrację** wybierz
   **HA.RotelControl**. Podaj IP i port TCP skonfigurowane w urządzeniu.
   Pola IP i portu są początkowo puste. Limit głośności domyślnie wynosi
   96. Panel i pozycja w menu bocznym są domyślnie włączone.
4. Aby później zmienić IP, port, limit lub ustawienia panelu, otwórz
   **Konfiguruj** na wpisie integracji. Wyłączenie menu bocznego pozostawia
   panel dostępny pod dotychczasowym adresem. Wyłączenie tworzenia panelu
   usuwa panel przypisany do tego wpisu.

Plus i minus zmieniają głośność o jeden stopień. Po przytrzymaniu przycisku
polecenie jest powtarzane co 250 ms, gdy poprzednie zostało obsłużone. Jeśli
pokrętło urządzenia ustawiło głośność powyżej limitu, minus nadal ją obniża
stopniowo, a plus nie zwiększa jej dalej. Polecenia ustawienia głośności
powyżej limitu są odrzucane. Integracja przyjmuje jedno polecenie sterujące
naraz i weryfikuje bieżący stan przed regulacją głośności.

### Aktualizacja i odinstalowanie

Zaktualizuj Preview 1 lub Preview 2 przez Marketplace, wybierając
**v1.1.0**. Zachowaj istniejący wpis **HA.RotelControl**. Home Assistant
przechowuje wpis konfiguracji, ustawienia panelu i identyfikator encji. Usunięcie
integracji zacznij od usunięcia jej wpisów w **Urządzenia oraz usługi**.
Następnie odinstaluj pakiet w Marketplace. Home Assistant może poprosić
o restart Core. Po aktualizacji i restarcie odśwież kartę przeglądarki z panelem.

Jeżeli ROTEL przestanie odpowiadać, encja przejdzie w stan niedostępności.
Integracja automatycznie wznowi komunikację i odczyta bieżący stan urządzenia.
Polecenie wysłane bez potwierdzenia nie zostanie automatycznie ponowione.

## English

HA.RotelControl operates a ROTEL device on the local network over TCP.
The panel, setup wizard, and options follow the Home Assistant interface
language and fall back to English. The panel supports power, source selection,
volume in ROTEL units from 0 to 96, mute, and digital sample rate. It displays
MIN at 0 and MAX at 96. The target model is the RC‑1572MKII. The user confirmed
Preview 2 on this model. Version 1.1.0 retains Preview 2's features and appearance.

### Installation and settings

1. In Marketplace, choose
   `ykrisw/HA.RotelControl` in the **Integration** category. Use the
   Marketplace menu to add it as a custom repository if needed. Select
   the stable version **v1.1.0**.
2. Install the package and restart Home Assistant Core from the UI if
   Marketplace prompts you to do so.
3. In **Settings → Devices & services → Add integration**, choose
   **HA.RotelControl**. Enter the IP address and TCP port configured on the
   device. Both fields are initially empty. Maximum volume defaults to 96.
   The panel and its sidebar entry are enabled by default.
4. Open **Configure** on the integration entry to edit these settings.
   Hiding the sidebar entry preserves the panel's URL. Turning off panel
   creation removes the panel associated with the entry.

Plus and minus move the volume by one ROTEL unit. Holding either button
repeats the action every 250 ms when the previous action has completed.
If the hardware dial sets a volume above the configured cap, minus can
still lower it by one unit and plus cannot raise it further. Absolute
volume requests above the cap are rejected. The integration accepts one
control command at a time and verifies device state before adjusting volume.

### Upgrade and removal

To upgrade from Preview 1 or Preview 2, select **v1.1.0** in Marketplace
and keep the existing **HA.RotelControl** entry. Home Assistant keeps your
config entry, panel preferences and entity ID. To uninstall, remove the integration entries in
**Devices & services**, then uninstall the package in Marketplace. Home
Assistant may prompt for a Core restart. Reload the browser tab with the panel
after the update and restart.

If the device stops responding, the entity becomes unavailable. The
integration reconnects and reads the current device state automatically.
Commands whose results cannot be confirmed are never replayed automatically.

### Development

Run the automated loopback and Home Assistant lifecycle tests in an environment
with Home Assistant Core 2026.12.2 and Python 3.14.2.

```sh
python -m unittest discover -s tests -v
```

The Marketplace test substitutes local repository archives for GitHub responses.
It uses HA's Marketplace extraction, validation and uninstall code. The
simulator binds to loopback. See [UPSTREAM.md](UPSTREAM.md) for attribution.
