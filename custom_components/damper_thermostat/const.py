"""Constants for the Damper Thermostat integration."""
from datetime import timedelta
from enum import StrEnum

from homeassistant.components.climate.const import (
    HVACMode,
    ClimateEntityFeature,
)

from homeassistant.const import (
    PRECISION_TENTHS
)

DOMAIN = "damper_thermostat"


class FanMode(StrEnum):
    """Fan mode options for the damper thermostat.

    A StrEnum, so a member written as an entity state is its value ("Auto"),
    not "FanMode.AUTO".
    """

    AUTO = "Auto"
    SMART = "Smart"
    OFF = "Off"

# Global configuration keys
CONF_GLOBAL_SETTINGS = "global_settings"
CONF_GLOBAL_ACTUATOR_SWITCHES = "global_actuator_switches"
CONF_GLOBAL_MAX_SWITCHES_OFF = "global_max_switches_off"
CONF_GLOBAL_MIN_TEMP = "global_min_temp"
CONF_GLOBAL_MAX_TEMP = "global_max_temp"

# Configuration keys
CONF_TEMPERATURE_SENSOR = "temperature_sensor"
CONF_HUMIDITY_SENSOR = "humidity_sensor"
CONF_ACTUATOR_SWITCH = "actuator_switch"
CONF_MAIN_THERMOSTAT = "main_thermostat"
CONF_COLD_TOLERANCE = "cold_tolerance"
CONF_HOT_TOLERANCE = "hot_tolerance"
CONF_TARGET_TEMP = "target_temp"
CONF_TARGET_TEMP_LOW = "target_temp_low"
CONF_TARGET_TEMP_HIGH = "target_temp_high"
CONF_INITIAL_HVAC_MODE = "initial_hvac_mode"
CONF_REVERSE_HEAT_COOL_RANGE = "reverse_heat_cool_range"
CONF_HEAT_FAN_MODE = "heat_fan_mode"
CONF_COLD_FAN_MODE = "cold_fan_mode"

# Default values. Every temperature, in the defaults and in the stored config
# entries, is in °F (tolerances are °F differences). The config flow converts
# to and from the unit Home Assistant is set to.
DEFAULT_TOLERANCE = 0.5
DEFAULT_MIN_TEMP = 60
DEFAULT_MAX_TEMP = 80
DEFAULT_TARGET_TEMP = 74
DEFAULT_TARGET_TEMP_LOW = 72
DEFAULT_TARGET_TEMP_HIGH = 76
DEFAULT_PRECISION = PRECISION_TENTHS
DEFAULT_MAX_SWITCHES_OFF = 3

# How long a zone that can't decide (main thermostat unavailable, or no valid
# temperature reading) leaves its dampers alone before opening them
HOLD_BEFORE_OPEN = timedelta(minutes=10)

# Supported features
SUPPORT_FLAGS = (
    ClimateEntityFeature.TARGET_TEMPERATURE
    | ClimateEntityFeature.TARGET_TEMPERATURE_RANGE
    | ClimateEntityFeature.TURN_ON
    | ClimateEntityFeature.TURN_OFF
)

# Supported HVAC modes
HVAC_MODES = [
    HVACMode.HEAT,
    HVACMode.COOL,
    HVACMode.AUTO,
    HVACMode.HEAT_COOL,
    HVACMode.OFF,
]
