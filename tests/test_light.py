"""Drive the real light entity class with the platform send call captured."""

import types
from unittest.mock import patch

import pytest

from custom_components.koch_rf_cabinet_lights import light
from custom_components.koch_rf_cabinet_lights.codec import FUNC_HOLD, FUNC_TAP
from custom_components.koch_rf_cabinet_lights.const import CONF_REMOTE_ID, CONF_SEND_GAP, CONF_TRANSMITTER


def _entity(transmitter="radio_frequency.living_room_bridge_rf_transmitter"):
    hass = types.SimpleNamespace(data={})
    entry = types.SimpleNamespace(
        data={CONF_TRANSMITTER: transmitter, CONF_REMOTE_ID: "87 2C"},
        options={CONF_SEND_GAP: 0},
        title="Bar cabinet",
    )
    e = light.KochCabinetLight(hass, entry)
    e.hass, e.entity_id = hass, "light.bar_cabinet"
    e.async_write_ha_state = lambda: None
    return e


def _frame(cmd):
    t = [abs(x) for x in cmd.get_raw_timings()]
    i = next(i for i, x in enumerate(t) if 7500 < x < 9500)  # first sync pulse
    bits = "".join("1" if t[j] > t[j + 1] else "0" for j in range(i + 2, i + 2 + 112, 2))
    return int(bits[16:24], 2)  # command byte


@pytest.mark.asyncio
async def test_sequence_through_platform():
    e = _entity()
    sent = []

    async def fake_send(hass, entity_id, command, context=None):
        assert entity_id == "radio_frequency.living_room_bridge_rf_transmitter"
        assert command.frequency == 433_920_000
        sent.append(_frame(command))

    with patch("homeassistant.components.radio_frequency.helpers.async_send_command", fake_send):
        await e.async_turn_on(brightness=round(0.4 * 255))  # on, then 100 -> 50: 2 holds
        await e.async_turn_on(brightness=round(0.8 * 255))  # 50 -> 0 -> 75: 5 holds
        await e.async_turn_off()
        await e.async_turn_off()  # already off: nothing sent
    funcs = [b & 0x07 for b in sent]
    toggles = [(b >> 3) & 1 for b in sent]
    assert funcs == [FUNC_TAP] + [FUNC_HOLD] * 7 + [FUNC_TAP]
    assert all(a != b for a, b in zip(toggles, toggles[1:])), "toggle bit must alternate"
    assert e.extra_state_attributes == {"level": 3, "dim_direction": "up", "toggle_bit": toggles[-1]}
    assert e.is_on is False


@pytest.mark.asyncio
async def test_legacy_broadlink_remote_path():
    e = _entity("remote.living_room_bridge")
    calls = []

    async def fake_call(domain, service, data, blocking, context=None):
        calls.append((domain, service, data["command"][:6]))

    e.hass.services = types.SimpleNamespace(async_call=fake_call)
    await e.async_turn_on()
    assert calls == [("remote", "send_command", "b64:sg")]  # 0xB2 packet
