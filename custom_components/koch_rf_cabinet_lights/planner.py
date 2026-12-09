"""Open-loop dimming model. Pure Python, no Home Assistant imports.

The receiver keeps a dim direction. Every hold burst moves one level in that
direction. When the light already sits at the end of its range in the current
direction, the next burst (a new press, which we always send) reverses the
direction and moves one level the other way.
"""

from __future__ import annotations

UP = 1
DOWN = -1


def plan_dim(level: int, direction: int, target: int, max_level: int) -> tuple[int, int, int]:
    """Return (bursts, final_level, final_direction) to get from level to target."""
    if not 0 <= target <= max_level:
        raise ValueError("target out of range")
    bursts = 0
    while level != target:
        if (direction == DOWN and level == 0) or (direction == UP and level == max_level):
            direction = -direction
        level += direction
        bursts += 1
        if bursts > 2 * max_level + 2:  # cannot happen with a valid state; guard anyway
            raise RuntimeError("dim plan did not converge")
    return bursts, level, direction


def step(level: int, direction: int, max_level: int) -> tuple[int, int]:
    """State after one hold burst."""
    if (direction == DOWN and level == 0) or (direction == UP and level == max_level):
        direction = -direction
    return level + direction, direction


def level_from_brightness(brightness: int, max_level: int) -> int:
    """HA brightness 1-255 to the nearest level 0..max_level."""
    return max(0, min(max_level, round(brightness / 255 * max_level)))


def brightness_from_level(level: int, max_level: int) -> int:
    """Level to HA brightness. Level 0 is 'very dim' but still on, so never report 0."""
    return max(3, round(level / max_level * 255))
