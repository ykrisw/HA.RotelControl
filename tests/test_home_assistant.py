"""Integration lifecycle tests using HA Core and Marketplace's real installer."""

import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from homeassistant import loader
from homeassistant.bootstrap import async_from_config_dict
from homeassistant.components import frontend
from homeassistant.components.marketplace.base import MarketplaceManager
from homeassistant.components.marketplace.coordinator import (
    MarketplaceUpdateCoordinator,
)
from homeassistant.components.marketplace.enums import RepositoryCategory
from homeassistant.components.marketplace.repositories.base import RepositoryManifest
from homeassistant.components.marketplace.repositories.integration import (
    IntegrationRepository,
)
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from probatio import UNDEFINED
from rotel_simulator import RotelSimulator, wait_for

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "rotel_control"
COMPONENT_DIR = ROOT / "custom_components" / DOMAIN
METADATA = json.loads((ROOT / "hacs.json").read_text())
MANIFEST = json.loads((COMPONENT_DIR / "manifest.json").read_text())


def package(version):
    """Build the same repository tree the Marketplace extracts from GitHub."""
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        root = Path("repository")
        archive.write(ROOT / "hacs.json", str(root / "hacs.json"))
        for file in COMPONENT_DIR.rglob("*"):
            if not file.is_file() or "__pycache__" in file.parts:
                continue
            target = str(root / file.relative_to(ROOT))
            if file.name == "manifest.json":
                archive.writestr(target, json.dumps(MANIFEST | {"version": version}))
            else:
                archive.write(file, target)
    return output.getvalue()


class HomeAssistantLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_marketplace_install_configure_update_and_uninstall(self):
        with TemporaryDirectory() as directory:
            await self._test_lifecycle(Path(directory))

    async def _test_lifecycle(self, directory):
        (directory / "custom_components").mkdir()
        (directory / "custom_components" / "__init__.py").touch()
        hass = HomeAssistant(str(directory))
        loader.async_setup(hass)
        hass.config.skip_pip = True
        simulator = await RotelSimulator().start()
        try:
            config = {
                "frontend": {},
                "lovelace": {},
                "http": {"server_host": ["127.0.0.1"], "server_port": 18312},
            }
            self.assertIs(await async_from_config_dict(config, hass), hass)
            self.assertTrue(await async_setup_component(hass, "lovelace", config))
            frontend.async_register_built_in_panel(
                hass, "map", frontend_url_path="fixture-panel"
            )
            untouched = hass.data[frontend.DATA_PANELS]["fixture-panel"]

            installed = directory / "custom_components" / DOMAIN
            self.assertFalse(installed.exists())
            config_entry = ConfigEntry(
                domain="marketplace",
                title="Marketplace",
                data={},
                options={},
                source="user",
                version=1,
                minor_version=1,
                unique_id=None,
                discovery_keys={},
                subentries_data=[],
            )
            marketplace = MarketplaceManager(hass, config_entry)
            category = RepositoryCategory.INTEGRATION
            marketplace.coordinators[category] = MarketplaceUpdateCoordinator()
            repository = IntegrationRepository(marketplace, "ykrisw/HA.RotelControl")
            repository.data.id = "1"
            marketplace.repositories.register(repository, default=True)
            preview = MANIFEST["version"]
            previous = "1.0.0-preview.0"
            archives = {version: package(version) for version in (previous, preview)}
            repository.data.last_version = previous

            async def fake_download(url, **kwargs):
                return archives[repository.data.last_version]

            async def fake_raw_manifest(version, path):
                expected = f"custom_components/{DOMAIN}/manifest.json"
                self.assertEqual(path, expected)
                return MANIFEST | {"version": version}

            # Only the remote GitHub calls are replaced. Content resolution, archive
            # extraction, validation, reload, and removal run in Marketplace Core.
            with (
                patch.object(
                    marketplace, "async_download_file", side_effect=fake_download
                ),
                patch.object(
                    repository,
                    "get_repository_manifest",
                    return_value=RepositoryManifest.from_dict(METADATA),
                ),
                patch.object(
                    repository,
                    "_async_download_integration_manifest",
                    side_effect=fake_raw_manifest,
                ),
            ):
                await repository.async_install_repository(ref=previous)
                self.assertTrue(installed.is_dir())
                self.assertTrue((installed / "frontend" / "panel.js").is_file())

                flow = await hass.config_entries.flow.async_init(
                    DOMAIN, context={"source": "user"}
                )
                self.assertEqual(flow["type"], FlowResultType.FORM)
                fields = {key.schema: key for key in flow["data_schema"].schema}
                self.assertEqual(
                    list(fields),
                    ["host", "port", "max_volume", "create_panel", "show_sidebar"],
                )
                self.assertIs(fields["host"].default, UNDEFINED)
                self.assertIs(fields["port"].default, UNDEFINED)
                self.assertEqual(fields["max_volume"].default(), 96)
                self.assertIs(fields["create_panel"].default(), True)
                self.assertIs(fields["show_sidebar"].default(), True)
                settings = {
                    "host": "127.0.0.1",
                    "port": str(simulator.port),
                    "max_volume": 3,
                    "create_panel": True,
                    "show_sidebar": True,
                }
                invalid = await hass.config_entries.flow.async_configure(
                    flow["flow_id"], settings | {"host": "invalid"}
                )
                self.assertEqual(invalid["errors"], {"host": "invalid_ip"})
                for invalid_port in ("", "0", "65536", "1.5"):
                    invalid = await hass.config_entries.flow.async_configure(
                        flow["flow_id"], settings | {"port": invalid_port}
                    )
                    self.assertEqual(invalid["errors"], {"port": "invalid_number"})
                simulator.ignored_queries.add("power")
                unreachable = await hass.config_entries.flow.async_configure(
                    flow["flow_id"], settings
                )
                self.assertEqual(unreachable["errors"], {"base": "cannot_connect"})
                simulator.ignored_queries.clear()
                result = await hass.config_entries.flow.async_configure(
                    flow["flow_id"], settings
                )
                self.assertEqual(result["type"], FlowResultType.CREATE_ENTRY)
                entry = result["result"]
                await wait_for(lambda: entry.state is ConfigEntryState.LOADED)
                registry = er.async_get(hass)
                entity = registry.async_get_entity_id(
                    "media_player", DOMAIN, entry.entry_id
                )
                await wait_for(
                    lambda: (
                        hass.states.get(entity) is not None
                        and hass.states.get(entity).state == "on"
                    )
                )
                self.assertEqual(hass.states.get(entity).attributes["volume_level"], 0)
                panel_path = f"rotel-control-{entry.entry_id.lower()}"
                panels = hass.data[frontend.DATA_PANELS]
                self.assertEqual(panels[panel_path].config["entity_id"], entity)

                renamed = "media_player.rotel_renamed"
                registry.async_update_entity(entity, new_entity_id=renamed)
                await wait_for(
                    lambda: panels[panel_path].config["entity_id"] == renamed
                )
                await wait_for(
                    lambda: (
                        hass.states.get(renamed) is not None
                        and hass.states.get(renamed).state == "on"
                    )
                )
                for _ in range(4):
                    await hass.services.async_call(
                        "media_player",
                        "volume_up",
                        {"entity_id": renamed},
                        blocking=True,
                    )
                self.assertEqual(
                    hass.states.get(renamed).attributes["volume_level"], 0.03
                )
                with self.assertRaises(ServiceValidationError):
                    await hass.services.async_call(
                        "media_player",
                        "volume_set",
                        {"entity_id": renamed, "volume_level": 1},
                        blocking=True,
                    )
                self.assertNotIn("vol_04!", simulator.received)

                await self._set_options(
                    hass, entry, settings | {"show_sidebar": False, "max_volume": 2}
                )
                await wait_for(
                    lambda: (
                        panel_path in panels and not panels[panel_path].show_in_sidebar
                    )
                )
                self.assertEqual(panels[panel_path].config["entity_id"], renamed)

                repository.data.last_version = preview
                await repository.async_install_repository(ref=preview)
                self.assertEqual(
                    json.loads((installed / "manifest.json").read_text())["version"],
                    preview,
                )
                self.assertEqual(entry.options["max_volume"], 2)
                self.assertFalse(entry.options["show_sidebar"])

                await self._set_options(hass, entry, settings | {"create_panel": False})
                await wait_for(lambda: panel_path not in panels)
                await self._set_options(hass, entry, settings)
                await wait_for(lambda: panel_path in panels)

                self.assertFalse(
                    (await hass.config_entries.async_remove(entry.entry_id))[
                        "require_restart"
                    ]
                )
                await wait_for(lambda: not simulator.connections)
                self.assertNotIn(panel_path, panels)
                await repository.uninstall()
                self.assertFalse(installed.exists())
                self.assertIs(panels["fixture-panel"], untouched)
                self.assertFalse(hass.config_entries.async_entries(DOMAIN))
        finally:
            await hass.async_stop(force=True)
            await simulator.stop()

    async def _set_options(self, hass, entry, settings):
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            flow["flow_id"], settings
        )
        self.assertEqual(result["type"], FlowResultType.CREATE_ENTRY)
        await hass.async_block_till_done()
