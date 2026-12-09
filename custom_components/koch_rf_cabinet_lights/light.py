"""Light entity for one Koch RF cabinet."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import voluptuous as vol

from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.components.radio_frequency import (
    DOMAIN as RF_DOMAIN,
    RadioFrequencyTransmitterConsumerEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .codec import FUNC_HOLD, FUNC_TAP, build_packet, parse_remote_id
from .transport import KochCommand
from .const import (
    ATTR_DIM_DIRECTION,
    ATTR_LEVEL,
    ATTR_TOGGLE_BIT,
    CONF_DIM_STEPS,
    CONF_FREQUENCY,
    CONF_HOLD_FRAMES,
    CONF_TRANSMITTER,
    CONF_REMOTE_ID,
    CONF_SEND_GAP,
    CONF_TAP_FRAMES,
    DEFAULT_DIM_STEPS,
    DEFAULT_FREQUENCY,
    DEFAULT_HOLD_FRAMES,
    DEFAULT_SEND_GAP,
    DEFAULT_TAP_FRAMES,
    DOMAIN,
    SERVICE_SET_ASSUMED_STATE,
)
from .planner import DOWN, UP, brightness_from_level, level_from_brightness, plan_dim, step

_LOGGER = logging.getLogger(__name__)

_DIRECTIONS = {"up": UP, "down": DOWN}


def _opt(entry: ConfigEntry, key: str, default: Any) -> Any:
    return entry.options.get(key, entry.data.get(key, default))


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([KochCabinetLight(hass, entry)])

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        SERVICE_SET_ASSUMED_STATE,
        {
            vol.Optional("is_on"): cv.boolean,
            vol.Optional("brightness_pct"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
            vol.Optional("dim_direction"): vol.In(list(_DIRECTIONS)),
            vol.Optional("toggle_bit"): vol.All(vol.Coerce(int), vol.In([0, 1])),
        },
        "async_set_assumed_state",
    )


class KochCabinetLight(RadioFrequencyTransmitterConsumerEntity, LightEntity, RestoreEntity):
    """Open-loop light: state is what HA last commanded, nothing is read back."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_assumed_state = True
    _attr_should_poll = False
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._rf_transmitter_entity_id: str = entry.data[CONF_TRANSMITTER]
        self._legacy_remote = not self._rf_transmitter_entity_id.startswith(f"{RF_DOMAIN}.")
        self._remote_id = parse_remote_id(entry.data[CONF_REMOTE_ID])
        self._max_level: int = int(_opt(entry, CONF_DIM_STEPS, DEFAULT_DIM_STEPS))
        self._tap_frames: int = int(_opt(entry, CONF_TAP_FRAMES, DEFAULT_TAP_FRAMES))
        self._hold_frames: int = int(_opt(entry, CONF_HOLD_FRAMES, DEFAULT_HOLD_FRAMES))
        self._send_gap: float = float(_opt(entry, CONF_SEND_GAP, DEFAULT_SEND_GAP))
        self._frequency = round(float(_opt(entry, CONF_FREQUENCY, DEFAULT_FREQUENCY)) * 1_000_000)

        self._attr_unique_id = f"{self._remote_id:04x}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, self._attr_unique_id)},
            "name": entry.title,
            "manufacturer": "Koch",
            "model": f"Remote {self._remote_id >> 8:02X} {self._remote_id & 0xFF:02X}",
        }

        # Assumed receiver state. Defaults until restored or set by service.
        self._is_on = False
        self._level = self._max_level
        self._direction = DOWN
        self._toggle = 0  # toggle bit of the last frame sent

        # One lock per transmitter, shared by every cabinet that uses it.
        locks = hass.data.setdefault(DOMAIN, {}).setdefault("locks", {})
        self._lock: asyncio.Lock = locks.setdefault(self._rf_transmitter_entity_id, asyncio.Lock())

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is None:
            return
        self._is_on = last.state == STATE_ON
        attrs = last.attributes
        if isinstance(attrs.get(ATTR_LEVEL), int):
            self._level = max(0, min(self._max_level, attrs[ATTR_LEVEL]))
        if attrs.get(ATTR_DIM_DIRECTION) in _DIRECTIONS:
            self._direction = _DIRECTIONS[attrs[ATTR_DIM_DIRECTION]]
        if attrs.get(ATTR_TOGGLE_BIT) in (0, 1):
            self._toggle = attrs[ATTR_TOGGLE_BIT]

    @property
    def is_on(self) -> bool:
        return self._is_on

    @property
    def brightness(self) -> int:
        return brightness_from_level(self._level, self._max_level)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            ATTR_LEVEL: self._level,
            ATTR_DIM_DIRECTION: "up" if self._direction == UP else "down",
            ATTR_TOGGLE_BIT: self._toggle,
        }

    async def _send(self, func: int, frames: int) -> None:
        """Send one new press. Every press flips the toggle bit so the receiver accepts it."""
        toggle = self._toggle ^ 1
        if self._legacy_remote:
            # Broadlink remote entity: pre-encoded 0xB2 packet via remote.send_command.
            await self.hass.services.async_call(
                "remote",
                "send_command",
                {
                    "entity_id": self._rf_transmitter_entity_id,
                    "command": build_packet(self._remote_id, func, toggle, frames),
                },
                blocking=True,
                context=self._context,
            )
        else:
            await self._send_command(KochCommand(self._remote_id, func, toggle, frames, self._frequency))
        self._toggle = toggle
        await asyncio.sleep(self._send_gap)

    async def async_turn_on(self, **kwargs: Any) -> None:
        async with self._lock:
            if not self._is_on:
                await self._send(FUNC_TAP, self._tap_frames)
                self._is_on = True
                self.async_write_ha_state()
            if ATTR_BRIGHTNESS in kwargs:
                target = level_from_brightness(kwargs[ATTR_BRIGHTNESS], self._max_level)
                bursts, _, _ = plan_dim(self._level, self._direction, target, self._max_level)
                _LOGGER.debug("%s: level %s -> %s in %s bursts", self.entity_id, self._level, target, bursts)
                for _ in range(bursts):
                    await self._send(FUNC_HOLD, self._hold_frames)
                    self._level, self._direction = step(self._level, self._direction, self._max_level)
                    self.async_write_ha_state()
            self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        async with self._lock:
            if self._is_on:
                await self._send(FUNC_TAP, self._tap_frames)
                self._is_on = False
            self.async_write_ha_state()

    async def async_set_assumed_state(
        self,
        is_on: bool | None = None,
        brightness_pct: int | None = None,
        dim_direction: str | None = None,
        toggle_bit: int | None = None,
    ) -> None:
        """Correct HA's model of the light without transmitting anything."""
        async with self._lock:
            if is_on is not None:
                self._is_on = is_on
            if brightness_pct is not None:
                self._level = round(brightness_pct / 100 * self._max_level)
            if dim_direction is not None:
                self._direction = _DIRECTIONS[dim_direction]
            if toggle_bit is not None:
                self._toggle = toggle_bit
            self.async_write_ha_state()
