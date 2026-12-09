"""Frame encoder for Koch cabinet-light 433 MHz remotes.

Pure Python, no Home Assistant imports, so it can be unit tested on its own.

Frame layout (56 bits, MSB first), reverse engineered from Flipper captures:

    byte 1-2  remote ID (e.g. 87 2C)
    byte 3    command: bits 0-2 function (1 = tap/toggle, 2 = hold/dim)
                       bit 3 toggle bit, flips on every new press
                       bit 4 unknown, set by some remotes, ignored by receivers so far
    byte 4    (b1 + b2 + b3) & 0xFF
    byte 5-6  13 00 (constant on all three remotes seen)
    byte 7    (b4 + b5 + b6) & 0xFF, i.e. running sum of bytes 1-3 and 5-6

Air format: 13 x (16.1 ms on / 4.1 ms off) wake-up preamble, then per frame an
8.5 ms sync pulse, 1.27 ms gap and 56 PWM bits (1 = 720/355 us, 0 = 415/655 us).
A tap is 5 frames. A held button is the same frame repeated for as long as it is held.
"""

from __future__ import annotations

import base64

FUNC_TAP = 0x01
FUNC_HOLD = 0x02

BROADLINK_RF_433 = 0xB2
_TICK_NUM = 269  # Broadlink pulse unit: us * 269 / 8192 (~30.45 us per tick)
_TICK_DEN = 8192

PREAMBLE = [16120, 4080] * 13
SYNC = [8490, 1265]
BIT_1 = [720, 355]
BIT_0 = [415, 655]
TAIL_TAP = [350, 20000]
TAIL_HOLD = [350, 1000]


def parse_remote_id(value: str | int) -> int:
    """Accept '87 2C', '872C', '0x872c' or an int; return a 16-bit int."""
    if isinstance(value, int):
        rid = value
    else:
        cleaned = value.strip().lower().replace("0x", "").replace(" ", "").replace(":", "")
        if len(cleaned) != 4:
            raise ValueError("remote ID must be 2 bytes, e.g. '87 2C'")
        rid = int(cleaned, 16)
    if not 0 <= rid <= 0xFFFF:
        raise ValueError("remote ID out of range")
    return rid


def frame_bytes(remote_id: int, func: int, toggle: int) -> list[int]:
    b1, b2 = (remote_id >> 8) & 0xFF, remote_id & 0xFF
    b3 = (func & 0x07) | ((toggle & 1) << 3)
    b4 = (b1 + b2 + b3) & 0xFF
    b5, b6 = 0x13, 0x00
    b7 = (b4 + b5 + b6) & 0xFF
    return [b1, b2, b3, b4, b5, b6, b7]


def _pulses(remote_id: int, func: int, toggle: int, frames: int) -> list[int]:
    bits = "".join(f"{b:08b}" for b in frame_bytes(remote_id, func, toggle))
    out = list(PREAMBLE)
    for _ in range(frames):
        out += SYNC
        for bit in bits:
            out += BIT_1 if bit == "1" else BIT_0
    out += TAIL_TAP if func == FUNC_TAP else TAIL_HOLD
    return out


def raw_timings(remote_id: int, func: int, toggle: int, frames: int) -> list[int]:
    """Signed microseconds, pulse first: + is carrier on, - is off (Flipper RAW style)."""
    return [us if i % 2 == 0 else -us for i, us in enumerate(_pulses(remote_id, func, toggle, frames))]


def build_packet(remote_id: int, func: int, toggle: int, frames: int, repeat: int = 0) -> str:
    """Legacy path: a 'b64:...' string for remote.send_command on a Broadlink remote entity."""
    data = bytearray()
    for us in _pulses(remote_id, func, toggle, frames):
        ticks = round(us * _TICK_NUM / _TICK_DEN)
        if ticks < 256:
            data.append(ticks)
        else:
            data += bytes([0, ticks >> 8, ticks & 0xFF])
    packet = bytearray([BROADLINK_RF_433, repeat & 0xFF])
    packet += len(data).to_bytes(2, "little") + data + bytes([0x0D, 0x05])
    return "b64:" + base64.b64encode(packet).decode()
