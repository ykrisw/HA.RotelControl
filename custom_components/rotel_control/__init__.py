"""Set up HA.RotelControl and its owned frontend panels."""

from pathlib import Path

from aiohttp import web
from homeassistant.components import frontend
from homeassistant.components.http import HomeAssistantView
from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.http import KEY_HASS

from .const import (
    CONF_CREATE_PANEL,
    CONF_PANEL_TITLE,
    CONF_SHOW_SIDEBAR,
    DEFAULTS,
    DOMAIN,
)

PLATFORMS = [Platform.MEDIA_PLAYER]
MODULE_URL = "/api/rotel_control/panel.js"
MODULE_FILE = Path(__file__).parent / "frontend" / "panel.js"


class RotelPanelModule(HomeAssistantView):
    """Serve the integration's bundled, non-sensitive frontend module."""

    url = MODULE_URL
    name = "api:rotel_control:panel"
    requires_auth = False

    def __init__(self, module: bytes) -> None:
        self.module = module

    @callback
    def get(self, request):
        hass = request.app[KEY_HASS]
        if not hass.data[DOMAIN]:
            raise web.HTTPNotFound
        return web.Response(
            body=self.module,
            content_type="application/javascript",
            headers={"Cache-Control": "no-store"},
        )


class _Panel:
    def __init__(self, hass, entry, settings) -> None:
        self.hass = hass
        self.entry_id = entry.entry_id
        self.path = f"rotel-control-{entry.entry_id.lower()}"
        self._title = settings[CONF_PANEL_TITLE]
        self._show_sidebar = settings[CONF_SHOW_SIDEBAR]
        self._panel = None
        self._entity_id = None

    @callback
    def refresh(self, _event=None) -> None:
        registry = er.async_get(self.hass)
        entity_id = registry.async_get_entity_id("media_player", DOMAIN, self.entry_id)
        if entity_id and registry.async_get(entity_id).disabled_by:
            entity_id = None
        panels = self.hass.data.get(frontend.DATA_PANELS, {})
        existing = panels.get(self.path)
        if existing is not None and existing is not self._panel:
            return
        if existing is not None and entity_id == self._entity_id:
            return
        frontend.async_register_built_in_panel(
            self.hass,
            "custom",
            sidebar_title=self._title,
            sidebar_icon="mdi:audio-input-rca",
            frontend_url_path=self.path,
            config={
                "entity_id": entity_id,
                "_panel_custom": {
                    "name": "rotel-control-panel",
                    "module_url": MODULE_URL,
                    "embed_iframe": False,
                    "trust_external": False,
                },
            },
            show_in_sidebar=self._show_sidebar,
            update=existing is not None,
        )
        self._panel = self.hass.data[frontend.DATA_PANELS][self.path]
        self._entity_id = entity_id

    @callback
    def remove(self) -> None:
        existing = self.hass.data.get(frontend.DATA_PANELS, {}).get(self.path)
        if existing is not None and existing is self._panel:
            frontend.async_remove_panel(self.hass, self.path)


async def async_setup(hass, config) -> bool:
    """Register the module endpoint once per HA process."""
    # Keep the module aligned with the running backend until HA restarts,
    # even if Marketplace replaces files and an entry is reloaded.
    module = await hass.async_add_executor_job(MODULE_FILE.read_bytes)
    hass.data[DOMAIN] = {}
    hass.http.register_view(RotelPanelModule(module))
    return True


async def async_setup_entry(hass, entry) -> bool:
    """Set up the player, and register a panel when requested."""
    settings = DEFAULTS | entry.data | entry.options
    panel = None
    if settings[CONF_CREATE_PANEL]:
        panel = _Panel(hass, entry, settings)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if panel is not None:
        hass.data[DOMAIN][entry.entry_id] = panel
        entry.async_on_unload(
            hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, panel.refresh)
        )
        panel.refresh()
    return True


async def async_unload_entry(hass, entry) -> bool:
    """Remove this entry's player and only its own panel."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    if (panel := hass.data[DOMAIN].pop(entry.entry_id, None)) is not None:
        panel.remove()
    return True
