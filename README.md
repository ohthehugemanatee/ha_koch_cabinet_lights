# Koch RF Cabinet Lights

Home Assistant integration for Koch furniture cabinet lights that use a one-button
433 MHz remote: tap toggles the light, hold dims it, and the dim direction reverses
at the ends of the range.

Each cabinet becomes a dimmable `light` entity. Commands go out through any
[Radio Frequency](https://www.home-assistant.io/integrations/radio_frequency/)
transmitter entity, so the integration is not tied to one brand of RF hardware.

Not affiliated with or endorsed by Koch.

## Status

| Transmitter | Status |
|---|---|
| Broadlink RM4 Pro, `remote` entity (legacy `send_command` path) | Verified: tap and dim |
| Broadlink RM4 Pro, `radio_frequency` entity | Testing |
| Other `radio_frequency` transmitters (ESPHome `ir_rf_proxy`, ...) | Untested, reports welcome |

Requires Home Assistant 2026.12 or later.

## Install

HACS: add this repository as a custom repository (category Integration), install,
restart. Manual: copy `custom_components/koch_rf_cabinet_lights` to
`/config/custom_components/` and restart.

Then Settings > Devices & services > Add integration > Koch RF Cabinet Lights, once per
cabinet:

- **RF transmitter**: a `radio_frequency` transmitter entity. A Broadlink `remote`
  entity also works, through the older pre-encoded packet path.
- **Remote ID**: bytes 1-2 of your remote's frame, e.g. `87 2C`. See below for how to
  find it.
- **Tuning** (defaults suit the remotes tested so far): hold bursts from max to min (4),
  frames per tap (5), frames per hold burst (8), pause between sends (1 s), carrier
  (433.92 MHz).

## Finding your remote ID

Record one tap with a Flipper Zero (Sub-GHz > Read RAW, 433.92 MHz, AM650) or any
433 MHz receiver that dumps raw timings. Each frame starts with an ~8.5 ms pulse, then
56 bits: ~720/355 us is a 1, ~415/655 us is a 0. The first two bytes are the remote ID.

## Protocol

```
byte  1-2  remote ID
byte  3    bits 0-2: 1 = tap (toggle), 2 = hold (dim)
           bit 3: toggle bit, flips on every new press
           bit 4: unknown; set by some remotes, receivers tested so far ignore it
byte  4    (b1 + b2 + b3) & 0xFF
byte  5-6  13 00
byte  7    (b4 + b5 + b6) & 0xFF
```

On air: 13 x (16.1 ms on, 4.1 ms off) wake-up preamble, then for each frame an 8.5 ms
sync pulse, 1.27 ms gap and the 56 bits. A tap is 5 frames. A held button repeats the
same frame for as long as it is held.

Receivers drop a frame whose toggle bit matches the last one they accepted. That is
how they tell a new press from a held one, and it is why replaying a single captured
code works only once.

## How the entity behaves

- Brightness has 5 levels. The lowest is very dim, still on. Each hold burst moves
  one level. The receiver remembers its dim direction, so going the other way means
  dimming to the end first: from 50% going down, reaching 75% takes 2 bursts down
  and 3 up.
- Nothing is read back from the light. HA's state is what it last commanded. Power,
  level, direction and toggle bit survive restarts.
- Cabinets that share a transmitter queue their sends.
- The light is unavailable while its transmitter is.

## When HA and the light disagree

After a power cut or use of the physical remote, call
`koch_rf_cabinet_lights.set_assumed_state` with what the light is actually doing. It
changes HA's model and transmits nothing. If exactly one command is ignored, the
toggle bit is off by one: flip `toggle_bit`.

## Known limits

- A Broadlink RM4 Pro rejected a 12-frame hold burst (~1.45 KB packet), which is why
  dimming is sent as 8-frame bursts. Other transmitters may have different limits;
  lower *frames per hold burst* and raise *hold bursts from max to min* to match.
- Transmitters on the Radio Frequency platform must support OOK at 433.92 MHz.

## Development

```
pip install -r requirements_test.txt
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -p pytest_asyncio.plugin
```

The tests check the encoder against every frame captured from three remotes, check that
Home Assistant's own Broadlink encoder reproduces packets verified on hardware byte for
byte, and run the entity's tap/dim sequencing against a captured transmitter.
