"""The flow schemas must survive Home Assistant's selector validation.

A selector config HA rejects raises inside the flow, which the HTTP view turns into
a bare '400: Bad Request' with nothing in the log.
"""

from custom_components.koch_rf_cabinet_lights import config_flow


def test_tuning_schema_builds_with_defaults():
    assert len(config_flow._tuning_schema({})) == 5


def test_tuning_schema_builds_with_saved_values():
    values = {"dim_steps": 4.0, "tap_frames": 5.0, "hold_frames": 8.0, "send_gap": 1.0, "frequency_mhz": 433.92}
    assert len(config_flow._tuning_schema(values)) == 5
