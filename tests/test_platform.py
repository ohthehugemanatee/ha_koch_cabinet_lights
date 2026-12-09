"""Checks against Home Assistant's own radio_frequency platform and Broadlink encoders."""

import base64
import pathlib

from homeassistant.components.broadlink.radio_frequency import encode_rf_packet, encode_rm4_rf_packet
from rf_protocols import ModulationType

from custom_components.koch_rf_cabinet_lights.codec import FUNC_HOLD, FUNC_TAP
from custom_components.koch_rf_cabinet_lights.transport import KochCommand

_F = pathlib.Path(__file__).parent / "fixtures" / "verified_codes.txt"
KNOWN = {k: v.strip().strip('"') for k, v in (l.split(": ", 1) for l in _F.read_text().splitlines())}


def test_command_shape():
    cmd = KochCommand(0x872C, FUNC_TAP, 1, 5, 433_920_000)
    t = cmd.get_raw_timings()
    assert cmd.modulation == ModulationType.OOK and cmd.repeat_count == 0
    assert t[0] > 0 and all((a > 0) != (b > 0) for a, b in zip(t, t[1:]))


def test_ha_0xb2_encoder_reproduces_hardware_verified_packets():
    """HA's generic Broadlink encoder, fed our timings, gives the exact packets
    already verified on an RM4 Pro through remote.send_command."""
    for name, func, toggle, frames in (("tap_1", FUNC_TAP, 1, 5), ("tap_0", FUNC_TAP, 0, 5), ("hold8_1", FUNC_HOLD, 1, 8)):
        cmd = KochCommand(0x872C, func, toggle, frames, 433_920_000)
        pkt = encode_rf_packet(type_byte=0xB2, repeat_count=0, timings_us=cmd.get_raw_timings())
        assert pkt + bytes([0x0D, 0x05]) == base64.b64decode(KNOWN[name][4:]), name


def test_ha_rm4pro_encoder_sizes():
    """The RM4 Pro path (0xB1, carries the carrier) is the untested one on hardware."""
    sizes = {
        n: len(encode_rm4_rf_packet(frequency=433_920_000, repeat_count=0,
                                    timings_us=KochCommand(0x872C, f, 1, n, 433_920_000).get_raw_timings()))
        for f, n in ((FUNC_TAP, 5), (FUNC_HOLD, 8))
    }
    assert sizes == {5: 644, 8: 990}
