"""Expose confirmed ROTEL state and controls through the HA media player.

Modified from k4Mr3/Rotel-RA-1572 (Apache-2.0). See UPSTREAM.md.
"""

import asyncio

from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_PORT,
    EVENT_HOMEASSISTANT_STOP,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo

from .const import CONF_MAX_VOLUME, DEFAULTS, DOMAIN
from .protocol import (
    OTHER_FIELDS,
    SOURCE_COMMANDS,
    SOURCE_LIST,
    CommunicationError,
    RotelClient,
)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Set up the single media player owned by this entry."""
    async_add_entities(
        [RotelPlayer(entry.entry_id, DEFAULTS | entry.data | entry.options)]
    )


class RotelPlayer(MediaPlayerEntity):
    """Represent the local ROTEL device."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_source_list = SOURCE_LIST
    _attr_supported_features = (
        MediaPlayerEntityFeature.TURN_ON
        | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_MUTE
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.SELECT_SOURCE
    )

    def __init__(self, entry_id, settings) -> None:
        self._attr_unique_id = entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, manufacturer="Rotel", name="ROTEL"
        )
        self._maximum = settings[CONF_MAX_VOLUME]
        self._client = RotelClient(
            settings[CONF_HOST], settings[CONF_PORT], self.async_write_ha_state
        )
        self._task: asyncio.Task | None = None

    @property
    def available(self):
        return self._client.available

    @property
    def state(self):
        return STATE_ON if self._client.state.get("power") else STATE_OFF

    @property
    def volume_level(self):
        value = self._client.state.get("volume")
        return None if value is None else value / 100

    @property
    def is_volume_muted(self):
        return self._client.state.get("mute")

    @property
    def source(self):
        return self._client.state.get("source")

    @property
    def extra_state_attributes(self):
        data = self._client.state
        speaker = data.get("speaker")
        extra = {
            key: data[key] for key in OTHER_FIELDS if key != "speaker" and key in data
        }
        if speaker is not None:
            extra.update(
                speaker_a=speaker in ("a", "a_b"), speaker_b=speaker in ("b", "a_b")
            )
        return extra | {"frequency": data.get("freq"), "max_volume": self._maximum}

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._stop)
        )
        self._task = self.hass.async_create_background_task(
            self._client.run(), "ROTEL TCP supervision"
        )

    async def _stop(self, _event=None) -> None:
        task = self._task
        if task is None:
            return
        if not task.done() and not task.cancelling():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if self._task is task:
            self._task = None

    async def async_will_remove_from_hass(self) -> None:
        await self._stop()

    async def _set_value(self, key, value, command):
        try:
            await self._client.set_value(key, value, command)
        except CommunicationError:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="command_unconfirmed"
            ) from None

    async def async_turn_on(self):
        await self._set_value("power", True, "power_on!")

    async def async_turn_off(self):
        await self._set_value("power", False, "power_off!")

    async def async_toggle(self):
        # Use an absolute intent so concurrent toggles observing the same state
        # cannot toggle the hardware twice.
        if self.state == STATE_ON:
            await self.async_turn_off()
        else:
            await self.async_turn_on()

    async def async_select_source(self, source):
        if (command := SOURCE_COMMANDS.get(source)) is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_source"
            )
        await self._set_value("source", source, f"{command}!")

    async def async_mute_volume(self, mute):
        await self._set_value("mute", mute, "mute_on!" if mute else "mute_off!")

    async def async_set_volume_level(self, volume):
        if not 0 <= volume <= 1 or (level := round(volume * 100)) > self._maximum:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="volume_limit",
                translation_placeholders={"maximum": str(self._maximum)},
            )
        try:
            await self._client.set_volume(level, self._maximum)
        except CommunicationError:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="command_unconfirmed"
            ) from None

    async def _step_volume(self, step):
        try:
            await self._client.step_volume(step, self._maximum)
        except CommunicationError:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="command_unconfirmed"
            ) from None

    async def async_volume_up(self):
        await self._step_volume(1)

    async def async_volume_down(self):
        await self._step_volume(-1)
