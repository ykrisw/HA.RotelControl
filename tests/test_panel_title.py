"""Verify the title through the actual Home Assistant configuration flow."""

import asyncio
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from homeassistant import loader
from homeassistant.bootstrap import async_from_config_dict
from homeassistant.components.frontend import DATA_PANELS
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from rotel_simulator import RotelSimulator, wait_for

DOMAIN = "rotel_control"
COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / DOMAIN


class SidebarTitleTests(unittest.TestCase):
    def test_setup_title_and_options_without_core_restart(self):
        # Home Assistant caches imported custom integration modules for the
        # process lifetime. The Marketplace lifecycle test loads version 1.1.0.
        subprocess.run([sys.executable, __file__], check=True, timeout=60)


async def verify_title():
    with TemporaryDirectory() as directory:
        components = Path(directory) / "custom_components"
        shutil.copytree(COMPONENT, components / DOMAIN, ignore=shutil.ignore_patterns("__pycache__"))
        (components / "__init__.py").touch()
        hass = HomeAssistant(directory)
        loader.async_setup(hass)
        hass.config.skip_pip = True
        simulator = await RotelSimulator().start()
        try:
            assert await async_from_config_dict(
                {"frontend": {}, "http": {"server_host": ["127.0.0.1"], "server_port": 18474}},
                hass,
            ) is hass
            flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
            title_field, = (
                field for field in flow["data_schema"].schema if field.schema == "panel_title"
            )
            assert title_field.default() == "ROTEL"
            settings = {
                "host": "127.0.0.1", "port": str(simulator.port), "max_volume": 7,
                "create_panel": True, "show_sidebar": True,
            }
            result = await hass.config_entries.flow.async_configure(
                flow["flow_id"], settings | {"panel_title": "  Salon 🎵  "}
            )
            assert result["type"] is FlowResultType.CREATE_ENTRY
            entry = result["result"]
            path = f"rotel-control-{entry.entry_id.lower()}"
            panels = hass.data[DATA_PANELS]
            await wait_for(lambda: path in panels and panels[path].config["entity_id"])
            entity_id = panels[path].config["entity_id"]
            assert panels[path].sidebar_title == "Salon 🎵"

            for value, expected in (("Living room", "Living room"), ("   ", "ROTEL")):
                options = await hass.config_entries.options.async_init(entry.entry_id)
                field, = (
                    field for field in options["data_schema"].schema if field.schema == "panel_title"
                )
                assert field.description["suggested_value"] == panels[path].sidebar_title
                result = await hass.config_entries.options.async_configure(
                    options["flow_id"], settings | {"panel_title": value}
                )
                assert result["type"] is FlowResultType.CREATE_ENTRY
                await wait_for(
                    lambda: path in panels and panels[path].sidebar_title == expected
                    and hass.states.get(entity_id) is not None
                    and hass.states.get(entity_id).state == "on"
                )
                assert panels[path].config["entity_id"] == entity_id
                assert hass.config_entries.async_entries(DOMAIN) == [entry]
                assert entry.options["max_volume"] == 7
                assert entry.options["panel_title"] == expected
        finally:
            await hass.async_stop(force=True)
            await simulator.stop()


if __name__ == "__main__":
    asyncio.run(verify_title())
