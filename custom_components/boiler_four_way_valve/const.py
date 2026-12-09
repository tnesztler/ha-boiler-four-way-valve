"""Constants for the Boiler Four-Way Valve integration."""

from __future__ import annotations

from .mapping import (
    DEFAULT_EMERGENCY_POSITION,
    DEFAULT_MAX_POSITION,
    DEFAULT_MAX_POSITION_INCREASE,
    DEFAULT_TEMPERATURE_DEADBAND,
)

DOMAIN = "boiler_four_way_valve"

PRESET_MANUAL = "manual"
ATTR_MANUAL_HOLD = "manual_hold"
ATTR_MANUAL_POSITION = "manual_position"
ATTR_PRESENCE = "presence"
ATTR_SCHEDULE = "schedule"
ATTR_CALCULATED_POSITION = "calculated_position"
ATTR_CURRENT_COMMAND = "current_command"
ATTR_INDOOR_TEMPERATURE_AT = "indoor_temperature_at"
ATTR_OUTDOOR_TEMPERATURE_AT = "outdoor_temperature_at"
SENSOR_TEMPERATURE_OFFSET = "temperature_offset"
SENSOR_OUTDOOR_OFFSET = "outdoor_offset"
SENSOR_MAXIMUM_POSITION = "maximum_position"
SENSOR_INTEGRATION_VERSION = "integration_version"
SENSOR_HVAC_MODE = "hvac_mode"
SENSOR_PRESENCE = "presence"
SENSOR_SCHEDULE = "schedule"

CONF_TEMPERATURE_SENSOR_ENTITY_ID = "temperature_sensor_entity_id"
CONF_OUTDOOR_TEMPERATURE_SENSOR_ENTITY_ID = "outdoor_temperature_sensor_entity_id"
CONF_MAX_POSITION = "max_position"
CONF_PRECISION = "precision"
CONF_COVER_ENTITY_ID = "cover_entity_id"
CONF_ADDITIONAL_COVER_ENTITY_IDS = "additional_cover_entity_ids"
CONF_MIN_CYCLE_DURATION = "min_cycle_duration"
CONF_EMERGENCY_POSITION = "emergency_position"
CONF_MIN_TEMP_CHANGE_STEP = "min_temp_change_step"
CONF_TEMPERATURE_DEADBAND = "temperature_deadband"
CONF_MAX_POSITION_INCREASE = "max_position_increase"
CONF_POSITION_TOLERANCE = "position_tolerance"
CONF_MIN_TEMP = "min_temp"
CONF_MAX_TEMP = "max_temp"
CONF_TARGET_TEMP_STEP = "target_temp_step"
CONF_PERSON_ENTITY_IDS = "person_entity_ids"
CONF_COMFORT_TEMPERATURE = "comfort_temp"
CONF_ECO_TEMPERATURE = "eco_temp"
CONF_WEEKDAY_COMFORT_START = "weekday_comfort_start"
CONF_WEEKEND_COMFORT_START = "weekend_comfort_start"
CONF_WEEKDAY_COMFORT_END = "weekday_comfort_end"
CONF_WEEKEND_COMFORT_END = "weekend_comfort_end"

DEFAULT_POSITION_TOLERANCE = 1
DEFAULT_MIN_TEMP_CHANGE_STEP = 0
DEFAULT_COMFORT_TEMPERATURE = 19.0
DEFAULT_ECO_TEMPERATURE = 16.0
STARTUP_SENSOR_GRACE_SECONDS = 30
RETIRED_PRESET_OPTIONS = ("home_temp", "away_temp", "comfort_start", "comfort_end")

DEFAULT_EMERGENCY = DEFAULT_EMERGENCY_POSITION
DEFAULT_MAX = DEFAULT_MAX_POSITION
DEFAULT_DEADBAND = DEFAULT_TEMPERATURE_DEADBAND
DEFAULT_INCREASE = DEFAULT_MAX_POSITION_INCREASE
