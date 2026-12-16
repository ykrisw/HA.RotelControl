# HA.RotelControl

**1.1.1 FINAL STABLE** · Home Assistant Core **2026.12.2** · Apache 2.0

[Polski](#polski) · [English](#english)

## Polski

HA.RotelControl steruje urządzeniem ROTEL przez lokalne połączenie TCP.
Panel, kreator i ustawienia używają języka interfejsu Home Assistant.
Angielski jest językiem awaryjnym. Panel obsługuje zasilanie, wybór źródła,
głośność 0–96, wyciszenie i odczyt częstotliwości cyfrowej. Wyświetla MIN
przy 0 oraz MAX przy 96. Model docelowy to RC‑1572MKII. Użytkownik potwierdził działanie Preview 2
na tym modelu. Wersja 1.1.1 pozwala zmienić nazwę panelu w menu bocznym.

[Archiwalna procedura migracji z integracji `rotel`](docs/preview-1-migracja.md).

### Instalacja i ustawienia

1. W Marketplace wybierz repozytorium `ykrisw/HA.RotelControl` w kategorii
   **Integracja**. W razie potrzeby dodaj jego adres w menu repozytoriów
   niestandardowych. Wybierz stabilną wersję **v1.1.1**.
2. Zainstaluj integrację. Jeśli Marketplace poprosi o restart Core, wykonaj
   go w interfejsie Home Assistant.
3. W **Ustawienia → Urządzenia oraz usługi → Dodaj integrację** wybierz
   **HA.RotelControl**. Podaj IP i port TCP skonfigurowane w urządzeniu.
   Pola IP i portu są początkowo puste. Limit głośności domyślnie wynosi
   96. Panel i pozycja w menu bocznym są domyślnie włączone.
4. Aby później zmienić IP, port, limit lub ustawienia panelu, otwórz
   **Konfiguruj** na wpisie integracji. Nazwę panelu w menu bocznym można
   ustawić podczas instalacji i zmienić później bez restartu Home Assistant.
   Domyślna nazwa to **ROTEL**. Wyczyszczenie pola przywraca nazwę domyślną.
   Wyłączenie menu bocznego pozostawia
   panel dostępny pod dotychczasowym adresem. Wyłączenie tworzenia panelu
   usuwa panel przypisany do tego wpisu.

Plus i minus zmieniają głośność o jeden stopień. Po przytrzymaniu przycisku
polecenie jest powtarzane co 250 ms, gdy poprzednie zostało obsłużone. Jeśli
pokrętło urządzenia ustawiło głośność powyżej limitu, minus nadal ją obniża
stopniowo, a plus nie zwiększa jej dalej. Polecenia ustawienia głośności
powyżej limitu są odrzucane. Integracja przyjmuje jedno polecenie sterujące
naraz i weryfikuje bieżący stan przed regulacją głośności.

### Aktualizacja i odinstalowanie

Zaktualizuj wersję 1.1.0, Preview 1 lub Preview 2 przez Marketplace, wybierając
**v1.1.1**. Zachowaj istniejący wpis **HA.RotelControl**. Home Assistant
przechowuje wpis konfiguracji, ustawienia panelu i identyfikator encji.
Po aktualizacji i ewentualnym restarcie odśwież kartę przeglądarki z panelem.

Pełne odinstalowanie z interfejsu Home Assistant:

1. W **Ustawienia → Urządzenia oraz usługi** usuń wpisy **HA.RotelControl**.
   Home Assistant usuwa powiązane encje, urządzenia i ustawienia. Integracja
   usuwa swoje panele z menu bocznego i zamyka połączenia z ROTEL.
2. W Marketplace wybierz **HA.RotelControl → Odinstaluj**, aby usunąć pliki.
   Uruchom ponownie Core, jeśli Marketplace o to poprosi.

Aby ponownie zainstalować integrację, wybierz **Zainstaluj** w Marketplace
i dodaj nowy wpis w **Urządzenia oraz usługi**.

Jeżeli ROTEL przestanie odpowiadać, encja przejdzie w stan niedostępności.
Integracja automatycznie wznowi komunikację i odczyta bieżący stan urządzenia.
Polecenie wysłane bez potwierdzenia nie zostanie automatycznie ponowione.

## English

HA.RotelControl operates a ROTEL device on the local network over TCP.
The panel, setup wizard, and options follow the Home Assistant interface
language and fall back to English. The panel supports power, source selection,
volume in ROTEL units from 0 to 96, mute, and digital sample rate. It displays
MIN at 0 and MAX at 96. The target model is the RC‑1572MKII. The user confirmed
Preview 2 on this model. Version 1.1.1 lets you change the name shown in the sidebar.

### Installation and settings

1. In Marketplace, choose
   `ykrisw/HA.RotelControl` in the **Integration** category. Use the
   Marketplace menu to add it as a custom repository if needed. Select
   the stable version **v1.1.1**.
2. Install the package and restart Home Assistant Core from the UI if
   Marketplace prompts you to do so.
3. In **Settings → Devices & services → Add integration**, choose
   **HA.RotelControl**. Enter the IP address and TCP port configured on the
   device. Both fields are initially empty. Maximum volume defaults to 96.
   The panel and its sidebar entry are enabled by default.
4. Open **Configure** on the integration entry to edit these settings.
   You can set the sidebar panel name during setup or change it later without
   restarting Home Assistant. The default is **ROTEL**. Clearing the field
   restores the default name.
   Hiding the sidebar entry preserves the panel's URL. Turning off panel
   creation removes the panel associated with the entry.

Plus and minus move the volume by one ROTEL unit. Holding either button
repeats the action every 250 ms when the previous action has completed.
If the hardware dial sets a volume above the configured cap, minus can
still lower it by one unit and plus cannot raise it further. Absolute
volume requests above the cap are rejected. The integration accepts one
control command at a time and verifies device state before adjusting volume.

### Upgrade and removal

To upgrade from 1.1.0, Preview 1, or Preview 2, select **v1.1.1** in Marketplace
and keep the existing **HA.RotelControl** entry. Home Assistant keeps your
config entry, panel preferences and entity ID. Reload the browser tab with the
panel after the update and any requested restart.

To uninstall completely from the Home Assistant interface:

1. In **Settings → Devices & services**, remove the **HA.RotelControl** entries.
   Home Assistant removes their entities, devices, and settings. The integration
   removes its sidebar panels and closes its connections to ROTEL.
2. In Marketplace, select **HA.RotelControl → Uninstall** to remove its files.
   Restart Core if Marketplace asks you to.

To reinstall, select **Install** in Marketplace and add a fresh entry in
**Devices & services**.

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
