"""Integration lifecycle tests using HA Core and Marketplace's real installer."""

import asyncio
import json
import subprocess
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from aiohttp import web
from homeassistant import loader
from homeassistant.bootstrap import async_from_config_dict
from homeassistant.components import frontend
from homeassistant.components.marketplace.base import MarketplaceManager
from homeassistant.components.marketplace.coordinator import (
    MarketplaceUpdateCoordinator,
)
from homeassistant.components.marketplace.enums import RepositoryCategory
from homeassistant.components.marketplace.exceptions import MarketplaceError
from homeassistant.components.marketplace.repositories.base import (
    RepositoryArchive,
    RepositoryManifest,
)
from homeassistant.components.marketplace.repositories.integration import (
    IntegrationRepository,
)
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryDisabler,
    ConfigEntryState,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.http import KEY_HASS
from homeassistant.helpers.translation import async_get_translations
from homeassistant.setup import async_setup_component
from probatio import UNDEFINED
from rotel_simulator import RotelSimulator, wait_for

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "rotel_control"
COMPONENT_DIR = ROOT / "custom_components" / DOMAIN
METADATA = json.loads((ROOT / "hacs.json").read_text())
MANIFEST = json.loads((COMPONENT_DIR / "manifest.json").read_text())


def package(*, domain=DOMAIN):
    """Build a release asset with the integration files at its root."""
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for file in COMPONENT_DIR.rglob("*"):
            if not file.is_file() or "__pycache__" in file.parts:
                continue
            target = file.relative_to(COMPONENT_DIR).as_posix()
            if target == "manifest.json" and domain != DOMAIN:
                archive.writestr(target, json.dumps(MANIFEST | {"domain": domain}))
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
            legacy = installed.with_name("rotel")
            legacy.mkdir()
            legacy_marker = legacy / "fixture.txt"
            legacy_marker.write_text("legacy integration fixture")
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
            stable = f"v{MANIFEST['version']}"
            previous = "v1.1.0"
            previous_commit = "6b86c284a658d61c7aca23a8621adc9672722147"
            previous_archive = await hass.async_add_executor_job(
                subprocess.check_output,
                [
                    "git",
                    "-C",
                    str(ROOT),
                    "archive",
                    "--format=zip",
                    f"{previous_commit}:custom_components/{DOMAIN}",
                ],
            )
            previous_metadata = METADATA | {"filename": "HA.RotelControl.1.1.0.zip"}
            archives = {previous: previous_archive, stable: package()}
            repository.data.last_version = previous
            repository.data.domain = DOMAIN
            repository.repository_manifest = RepositoryManifest.from_dict(previous_metadata)

            async def fake_download(url, **kwargs):
                version = repository.data.last_version
                filename = (METADATA if version == stable else previous_metadata)["filename"]
                self.assertEqual(
                    url.path, f"ykrisw/HA.RotelControl/releases/download/{version}/{filename}"
                )
                return archives[version]

            async def fake_marketplace_manifest(*, version):
                metadata = METADATA if version == stable else previous_metadata
                return RepositoryManifest.from_dict(metadata)

            async def fake_raw_manifest(version, path):
                expected = f"custom_components/{DOMAIN}/manifest.json"
                self.assertEqual(path, expected)
                return MANIFEST | {"version": version.removeprefix("v")}

            # Only the remote GitHub calls are replaced. Content resolution, archive
            # extraction, validation, reload, and removal run in Marketplace Core.
            with (
                patch.object(
                    marketplace, "async_download_file", side_effect=fake_download
                ),
                patch.object(
                    repository,
                    "get_repository_manifest",
                    side_effect=fake_marketplace_manifest,
                ),
                patch.object(
                    repository,
                    "_async_download_integration_manifest",
                    side_effect=fake_raw_manifest,
                ),
            ):
                await repository.async_install_repository(ref=previous)
                self.assertTrue(installed.is_dir())
                self.assertEqual(
                    json.loads((installed / "manifest.json").read_text())["version"],
                    previous.removeprefix("v"),
                )
                self.assertEqual(
                    (installed / "frontend" / "panel.js").read_bytes(),
                    (COMPONENT_DIR / "frontend/panel.js").read_bytes(),
                )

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
                with patch.object(
                    hass.http, "register_view", wraps=hass.http.register_view
                ) as register_view:
                    result = await hass.config_entries.flow.async_configure(
                        flow["flow_id"], settings
                    )
                view = next(
                    call.args[0]
                    for call in register_view.call_args_list
                    if getattr(call.args[0], "name", None) == "api:rotel_control:panel"
                )
                request = SimpleNamespace(app={KEY_HASS: hass})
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
                previous_module = view.get(request).body

                duplicate = await hass.config_entries.flow.async_init(
                    DOMAIN, context={"source": "user"}
                )
                duplicate = await hass.config_entries.flow.async_configure(
                    duplicate["flow_id"], settings | {"host": "::ffff:127.0.0.1"}
                )
                self.assertEqual(duplicate["errors"], {"base": "already_configured"})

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

                # Exercise the custom repository path as well as the catalog.
                # common_update is the GitHub transport/release discovery step.
                git_tree = subprocess.check_output(
                    ["git", "archive", "--format=zip", "--prefix=repository/", "HEAD"],
                    cwd=ROOT,
                )

                async def fake_common_update(*args, **kwargs):
                    repository.tree = RepositoryArchive(
                        git_tree
                    ).tree
                    repository.repository_manifest = RepositoryManifest.from_dict(
                        METADATA
                    )
                    return True

                config_title = f"component.{DOMAIN}.config.step.user.title"
                original = await async_get_translations(hass, "fr", "config", (DOMAIN,))
                self.assertEqual(original[config_title], "Se connecter à ROTEL")
                saved_data = dict(entry.data)
                saved_options = dict(entry.options)
                repository.data.last_version = stable
                with (
                    patch.object(
                        marketplace.repositories, "is_default", return_value=False
                    ),
                    patch.object(
                        repository, "common_update", side_effect=fake_common_update
                    ),
                    patch.object(
                        repository,
                        "async_get_integration_manifest",
                        return_value=MANIFEST,
                    ),
                ):
                    await repository.async_install_repository(ref=stable)
                    good_archive = archives[stable]
                    archives[stable] = package(domain="rotel")
                    with self.assertRaises(MarketplaceError):
                        await repository.async_install_repository(ref=stable)
                    archives[stable] = good_archive
                self.assertEqual(
                    json.loads((installed / "manifest.json").read_text())["version"],
                    MANIFEST["version"],
                )
                self.assertTrue(repository.pending_restart)
                for path in (installed / "translations").glob("*.json"):
                    locale = json.loads(path.read_text(encoding="utf-8"))
                    config_strings = await async_get_translations(
                        hass, path.stem, "config", (DOMAIN,)
                    )
                    options_strings = await async_get_translations(
                        hass, path.stem, "options", (DOMAIN,)
                    )
                    self.assertEqual(
                        config_strings[config_title],
                        locale["config"]["step"]["user"]["title"],
                    )
                    options_step = f"component.{DOMAIN}.options.step.init"
                    self.assertEqual(
                        options_strings[f"{options_step}.title"],
                        locale["options"]["step"]["init"]["title"],
                    )
                    self.assertEqual(
                        config_strings[f"component.{DOMAIN}.config.step.user.data.panel_title"],
                        locale["config"]["step"]["user"]["data"]["panel_title"],
                    )
                    self.assertEqual(
                        options_strings[f"{options_step}.data.panel_title"],
                        locale["options"]["step"]["init"]["data"]["panel_title"],
                    )
                self.assertEqual(view.get(request).body, previous_module)
                self.assertEqual(
                    (installed / "frontend" / "panel.js").read_bytes(), previous_module
                )
                self.assertEqual(entry.data, saved_data)
                self.assertEqual(entry.options, saved_options)
                self.assertEqual(entry.options["max_volume"], 2)
                self.assertFalse(entry.options["show_sidebar"])

                await self._set_options(hass, entry, settings | {"create_panel": False})
                await wait_for(lambda: panel_path not in panels)
                with self.assertRaises(web.HTTPNotFound):
                    view.get(request)
                await self._set_options(hass, entry, settings)
                await wait_for(lambda: panel_path in panels)
                self.assertEqual(view.get(request).body, previous_module)

                self.assertTrue(
                    await hass.config_entries.async_set_disabled_by(
                        entry.entry_id, ConfigEntryDisabler.USER
                    )
                )
                await wait_for(lambda: not simulator.connections)
                self.assertNotIn(panel_path, panels)
                self.assertIs(panels["fixture-panel"], untouched)
                self.assertTrue(
                    await hass.config_entries.async_set_disabled_by(
                        entry.entry_id, None
                    )
                )
                await wait_for(
                    lambda: panel_path in panels and bool(simulator.connections)
                )
                self.assertEqual(panels[panel_path].config["entity_id"], renamed)

                self.assertEqual(panels[panel_path].sidebar_title, "ROTEL")
                device = dr.async_get(hass).async_get(registry.async_get(renamed).device_id)
                self.assertIsNotNone(device)
                self.assertFalse(
                    (await hass.config_entries.async_remove(entry.entry_id))[
                        "require_restart"
                    ]
                )
                await wait_for(lambda: not simulator.connections)
                self.assertNotIn(panel_path, panels)
                await repository.uninstall()
                self.assertFalse(installed.exists())
                self.assertEqual(
                    legacy_marker.read_text(), "legacy integration fixture"
                )
                with self.assertRaises(web.HTTPNotFound):
                    view.get(request)
                self.assertIs(panels["fixture-panel"], untouched)
                self.assertFalse(hass.config_entries.async_entries(DOMAIN))
                self.assertIsNone(registry.async_get(renamed))
                self.assertIsNone(hass.states.get(renamed))
                self.assertIsNone(dr.async_get(hass).async_get(device.id))
                self.assertFalse(any(
                    task.get_name() == "ROTEL TCP supervision" and not task.done()
                    for task in asyncio.all_tasks()
                ))
                await repository.async_install_repository(ref=stable)
                self.assertTrue(installed.is_dir())
                self.assertFalse(hass.config_entries.async_entries(DOMAIN))
                self.assertNotIn(panel_path, panels)
                self.assertFalse(simulator.connections)
                self.assertIs(panels["fixture-panel"], untouched)
                fresh_flow = await hass.config_entries.flow.async_init(
                    DOMAIN, context={"source": "user"}
                )
                fresh = await hass.config_entries.flow.async_configure(
                    fresh_flow["flow_id"], settings
                )
                self.assertEqual(fresh["type"], FlowResultType.CREATE_ENTRY)
                new_entry = fresh["result"]
                self.assertNotEqual(new_entry.entry_id, entry.entry_id)
                self.assertEqual(dict(new_entry.options), {})
                new_panel = f"rotel-control-{new_entry.entry_id.lower()}"
                await wait_for(
                    lambda: new_panel in panels and bool(simulator.connections)
                )
                self.assertEqual(panels[new_panel].sidebar_title, "ROTEL")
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
