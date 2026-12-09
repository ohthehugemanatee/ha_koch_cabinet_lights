DOMAIN = "koch_rf_cabinet_lights"

CONF_TRANSMITTER = "transmitter_entity_id"
CONF_REMOTE_ID = "remote_id"
CONF_DIM_STEPS = "dim_steps"
CONF_TAP_FRAMES = "tap_frames"
CONF_HOLD_FRAMES = "hold_frames"
CONF_SEND_GAP = "send_gap"
CONF_FREQUENCY = "frequency_mhz"

DEFAULT_DIM_STEPS = 4
DEFAULT_TAP_FRAMES = 5
DEFAULT_HOLD_FRAMES = 8  # 12 frames (~1.45 KB) was rejected by an RM4 Pro
DEFAULT_SEND_GAP = 1.0  # seconds between consecutive presses
DEFAULT_FREQUENCY = 433.92  # MHz

ATTR_LEVEL = "level"
ATTR_DIM_DIRECTION = "dim_direction"
ATTR_TOGGLE_BIT = "toggle_bit"

SERVICE_SET_ASSUMED_STATE = "set_assumed_state"
