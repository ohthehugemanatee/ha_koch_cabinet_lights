"""Config and options flow."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .codec import parse_remote_id
from .const import (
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
)


def _tuning_schema(values: dict[str, Any]) -> dict:
    def num(key: str, default: float, lo: float, hi: float, stepv: float, unit: str | None = None):
        return {
            vol.Required(key, default=values.get(key, default)): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=lo, max=hi, step=stepv, mode=selector.NumberSelectorMode.BOX,
                    **({"unit_of_measurement": unit} if unit else {}),
                )
            )
        }

    schema: dict = {}
    schema |= num(CONF_DIM_STEPS, DEFAULT_DIM_STEPS, 1, 12, 1)
    schema |= num(CONF_TAP_FRAMES, DEFAULT_TAP_FRAMES, 1, 10, 1)
    schema |= num(CONF_HOLD_FRAMES, DEFAULT_HOLD_FRAMES, 1, 10, 1)
    schema |= num(CONF_SEND_GAP, DEFAULT_SEND_GAP, 0, 5, 0.1, "s")
    schema |= num(CONF_FREQUENCY, DEFAULT_FREQUENCY, 300, 450, 0.001, "MHz")
    return schema


class KochCabinetConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                rid = parse_remote_id(user_input[CONF_REMOTE_ID])
            except ValueError:
                errors[CONF_REMOTE_ID] = "invalid_remote_id"
            else:
                await self.async_set_unique_id(f"{rid:04x}")
                self._abort_if_unique_id_configured()
                data = {**user_input, CONF_REMOTE_ID: f"{rid >> 8:02X} {rid & 0xFF:02X}"}
                return self.async_create_entry(title=user_input[CONF_NAME], data=data)

        schema = {
            vol.Required(CONF_NAME): selector.TextSelector(),
            vol.Required(CONF_TRANSMITTER): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["radio_frequency", "remote"])
            ),
            vol.Required(CONF_REMOTE_ID): selector.TextSelector(),
        } | _tuning_schema({})
        return self.async_show_form(step_id="user", data_schema=vol.Schema(schema), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return KochCabinetOptionsFlow()


class KochCabinetOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=vol.Schema(_tuning_schema(current)))
