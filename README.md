# HA.RotelControl 1.1.1

Home Assistant Core 2026.12.2 · [Apache 2.0](LICENSE) · [Official release](https://github.com/ykrisw/HA.RotelControl/releases/tag/v1.1.1) · [Support](https://github.com/ykrisw/HA.RotelControl/issues)

HA.RotelControl operates a ROTEL device on the local network over TCP.
The panel, setup wizard, and options follow the Home Assistant interface
language and fall back to English. The panel supports power, source selection,
volume in ROTEL units from 0 to 96, mute, and digital sample rate. It displays
MIN at 0 and MAX at 96. The target model is the RC‑1572MKII. Earlier testing confirmed operation on this model. Version 1.1.1 lets you change the name shown in the sidebar.

## Installation and settings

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

## Upgrade and removal

To upgrade from an earlier version, select **v1.1.1** in Marketplace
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

## Development

Run the automated loopback and Home Assistant lifecycle tests in an environment
with Home Assistant Core 2026.12.2 and Python 3.14.2.

```sh
python -m unittest discover -s tests -v
```

The Marketplace test substitutes local repository archives for GitHub responses.
It uses HA's Marketplace extraction, validation and uninstall code. The
simulator binds to loopback. See [UPSTREAM.md](UPSTREAM.md) for attribution.

See [UPSTREAM.md](UPSTREAM.md) for upstream attribution. For migration from the original `rotel` integration, retain the [migration reference](docs/preview-1-migracja.md).
