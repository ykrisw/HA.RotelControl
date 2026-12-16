"""Home Assistant configuration flows for HA.RotelControl."""

from ipaddress import IPv6Address, ip_address

import probatio
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers import selector

from .const import (
    CONF_CREATE_PANEL,
    CONF_MAX_VOLUME,
    CONF_PANEL_TITLE,
    CONF_SHOW_SIDEBAR,
    DEFAULTS,
    DOMAIN,
    MAX_VOLUME,
)
from .protocol import CommunicationError, probe


def _schema(values):
    return probatio.Schema(
        {
            probatio.Required(CONF_HOST): selector.TextSelector(),
            # HA initializes a number selector with its minimum even without a
            # schema default. A numeric text field starts blank instead.
            probatio.Required(CONF_PORT): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.NUMBER)
            ),
            probatio.Required(
                CONF_MAX_VOLUME, default=values[CONF_MAX_VOLUME]
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=MAX_VOLUME, mode="box")
            ),
            probatio.Required(
                CONF_CREATE_PANEL, default=values[CONF_CREATE_PANEL]
            ): selector.BooleanSelector(),
            probatio.Required(
                CONF_SHOW_SIDEBAR, default=values[CONF_SHOW_SIDEBAR]
            ): selector.BooleanSelector(),
            probatio.Required(
                CONF_PANEL_TITLE, default=values[CONF_PANEL_TITLE]
            ): selector.TextSelector(),
        }
    )


def _address(value: str):
    address = ip_address(value.strip())
    if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


async def _validate(hass, values, current=None):
    errors = {}
    values[CONF_PANEL_TITLE] = (
        values[CONF_PANEL_TITLE].strip() or DEFAULTS[CONF_PANEL_TITLE]
    )
    try:
        host = _address(values[CONF_HOST])
        if host.is_unspecified or host.is_multicast:
            raise ValueError
        values[CONF_HOST] = str(host)
    except ValueError:
        errors[CONF_HOST] = "invalid_ip"

    port = values[CONF_PORT].strip()
    if (
        not port.isascii()
        or not port.isdecimal()
        or len(port) > 5
        or not 1 <= int(port) <= 65535
    ):
        errors[CONF_PORT] = "invalid_number"
    else:
        values[CONF_PORT] = int(port)

    maximum = values[CONF_MAX_VOLUME]
    if not 1 <= maximum <= MAX_VOLUME or maximum % 1:
        errors[CONF_MAX_VOLUME] = "invalid_number"
    else:
        values[CONF_MAX_VOLUME] = int(maximum)
    if errors:
        return errors

    endpoint = (values[CONF_HOST], values[CONF_PORT])

    def duplicate():
        return any(
            entry is not current
            and (str(_address(settings[CONF_HOST])), settings[CONF_PORT]) == endpoint
            for entry in hass.config_entries.async_entries(DOMAIN)
            if (settings := entry.data | entry.options)
        )

    if duplicate():
        return {"base": "already_configured"}
    if current is None or any(
        (current.data | current.options)[key] != values[key]
        for key in (CONF_HOST, CONF_PORT)
    ):
        try:
            await probe(*endpoint)
        except CommunicationError:
            return {"base": "cannot_connect"}
    return {"base": "already_configured"} if duplicate() else {}


class RotelConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Create a config entry after verifying the device."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            settings = dict(user_input)
            if not (errors := await _validate(self.hass, settings)):
                return self.async_create_entry(title="ROTEL", data=settings)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                _schema(DEFAULTS), user_input
            ),
            errors=errors,
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return RotelOptionsFlow()


class RotelOptionsFlow(config_entries.OptionsFlowWithReload):
    """Change the endpoint, volume cap, and panel preferences."""

    async def async_step_init(self, user_input=None):
        values = DEFAULTS | self.config_entry.data | self.config_entry.options
        errors = {}
        if user_input is not None:
            settings = dict(user_input)
            if not (errors := await _validate(self.hass, settings, self.config_entry)):
                return self.async_create_entry(title="", data=settings)
        suggestions = values | {CONF_PORT: str(values[CONF_PORT])}
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                _schema(values), user_input or suggestions
            ),
            errors=errors,
        )
