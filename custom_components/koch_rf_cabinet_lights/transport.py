"""RF command object for Home Assistant's radio_frequency platform."""

from __future__ import annotations

from rf_protocols import ModulationType, RadioFrequencyCommand

from .codec import raw_timings


class KochCommand(RadioFrequencyCommand):
    """One press of a Koch remote: wake-up preamble plus N identical frames.

    The whole burst is a single "frame" for the platform (repeat_count 0), because
    the preamble must only be sent once at the start of a press.
    """

    def __init__(self, remote_id: int, func: int, toggle: int, frames: int, frequency: int) -> None:
        super().__init__(frequency=frequency, modulation=ModulationType.OOK, repeat_count=0)
        self._timings = raw_timings(remote_id, func, toggle, frames)

    def get_raw_timings(self) -> list[int]:
        return list(self._timings)
