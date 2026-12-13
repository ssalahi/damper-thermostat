"""Support for Damper Thermostat."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
from typing import Any
from types import MappingProxyType

from homeassistant.components.climate import ClimateExtraStoredData, RestoreClimate
from homeassistant.components.climate.const import (
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
    ATTR_HVAC_ACTION,
    ATTR_TARGET_TEMP_HIGH,
    ATTR_TARGET_TEMP_LOW,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_TEMPERATURE,
    ATTR_UNIT_OF_MEASUREMENT,
    CONF_NAME,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
    PRECISION_HALVES
)
from homeassistant.core import (
    CALLBACK_TYPE,
    CoreState,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.start import async_at_start
from homeassistant.util.unit_conversion import (
    TemperatureConverter,
    TemperatureDeltaConverter,
)

from .const import (
    DOMAIN,
    CONF_TEMPERATURE_SENSOR,
    CONF_HUMIDITY_SENSOR,
    CONF_ACTUATOR_SWITCH,
    CONF_MAIN_THERMOSTAT,
    CONF_COLD_TOLERANCE,
    CONF_HOT_TOLERANCE,
    CONF_TARGET_TEMP,
    CONF_TARGET_TEMP_LOW,
    CONF_TARGET_TEMP_HIGH,
    CONF_INITIAL_HVAC_MODE,
    CONF_GLOBAL_ACTUATOR_SWITCHES,
    CONF_GLOBAL_MAX_SWITCHES_OFF,
    CONF_GLOBAL_MIN_TEMP,
    CONF_GLOBAL_MAX_TEMP,
    CONF_REVERSE_HEAT_COOL_RANGE,
    CONF_HEAT_FAN_MODE,
    CONF_COLD_FAN_MODE,
    FanMode,
    DEFAULT_TOLERANCE,
    DEFAULT_MIN_TEMP,
    DEFAULT_MAX_TEMP,
    DEFAULT_TARGET_TEMP,
    DEFAULT_TARGET_TEMP_LOW,
    DEFAULT_TARGET_TEMP_HIGH,
    DEFAULT_PRECISION,
    DEFAULT_MAX_SWITCHES_OFF,
    HOLD_BEFORE_OPEN,
    HVAC_MODES,
    SUPPORT_FLAGS,
)

from . import get_global_setting

_LOGGER = logging.getLogger(__name__)


def _parse_float(value: Any) -> float | None:
    """Return value as a float, or None if it isn't a number."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_hvac_action(state: State) -> HVACAction:
    """Return a thermostat's hvac_action, treating a missing or unknown one as off."""
    action = state.attributes.get(ATTR_HVAC_ACTION)
    if action in HVACAction:
        return HVACAction(action)
    if action is not None:
        _LOGGER.debug("%s reports an unknown hvac_action %r", state.entity_id, action)
    return HVACAction.OFF


@dataclass(kw_only=True)
class DamperThermostatStoredData(ClimateExtraStoredData):
    """Stored climate data, plus the mode turn_on resumes."""

    last_on_hvac_mode: str | None = None


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Damper Thermostat platform."""
    config = hass.data[DOMAIN][config_entry.entry_id]
    options = config_entry.options
    
    async_add_entities([DamperThermostat(hass, config, config_entry.entry_id, options)])


class DamperThermostat(RestoreClimate):
    """Representation of a Damper Thermostat device."""

    # Every value comes from state change events; nothing to poll
    _attr_should_poll = False

    def __init__(self, hass: HomeAssistant, config: dict[str, Any], entry_id: str, options: MappingProxyType[str, Any] = MappingProxyType({})) -> None:
        """Initialize the thermostat."""
        self.hass = hass
        self._entry_id = entry_id
        
        # Use options if available, otherwise fall back to config
        if options is None:
            options = {}
        
        # Name and unique ID
        self._attr_name = options.get(CONF_NAME, config.get(CONF_NAME, "Damper Thermostat"))
        self._attr_unique_id = f"{DOMAIN}_{entry_id}"
        
        # Entity configurations (can be changed via options)
        self._temperature_sensor_entity_ids = options.get(CONF_TEMPERATURE_SENSOR, config[CONF_TEMPERATURE_SENSOR])
        self._humidity_sensor_entity_ids = options.get(CONF_HUMIDITY_SENSOR, config.get(CONF_HUMIDITY_SENSOR))
        self._actuator_switch_entity_ids = options.get(CONF_ACTUATOR_SWITCH, config[CONF_ACTUATOR_SWITCH])
        
        # Handle actuator switches list - use global settings
        self._actuator_switches_entity_ids = get_global_setting(hass, CONF_GLOBAL_ACTUATOR_SWITCHES, [])
        if not isinstance(self._actuator_switches_entity_ids, list):
            self._actuator_switches_entity_ids = [self._actuator_switches_entity_ids] if self._actuator_switches_entity_ids else []
        
        # Max switches off limit - use global settings
        self._max_switches_off = get_global_setting(
            hass, CONF_GLOBAL_MAX_SWITCHES_OFF, DEFAULT_MAX_SWITCHES_OFF
        )
        
        self._main_thermostat_entity_id = options.get(CONF_MAIN_THERMOSTAT, config.get(CONF_MAIN_THERMOSTAT))
        
        # Other configuration options
        self._cold_tolerance = options.get(CONF_COLD_TOLERANCE, config.get(CONF_COLD_TOLERANCE, DEFAULT_TOLERANCE))
        self._hot_tolerance = options.get(CONF_HOT_TOLERANCE, config.get(CONF_HOT_TOLERANCE, DEFAULT_TOLERANCE))
        # Temperature limits - use global settings
        self._attr_min_temp = get_global_setting(hass, CONF_GLOBAL_MIN_TEMP, DEFAULT_MIN_TEMP)
        self._attr_max_temp = get_global_setting(hass, CONF_GLOBAL_MAX_TEMP, DEFAULT_MAX_TEMP)
        self._attr_native_target_temperature = options.get(CONF_TARGET_TEMP, config.get(CONF_TARGET_TEMP, DEFAULT_TARGET_TEMP))
        self._attr_native_target_temperature_low = options.get(CONF_TARGET_TEMP_LOW, config.get(CONF_TARGET_TEMP_LOW, DEFAULT_TARGET_TEMP_LOW))
        self._attr_native_target_temperature_high = options.get(CONF_TARGET_TEMP_HIGH, config.get(CONF_TARGET_TEMP_HIGH, DEFAULT_TARGET_TEMP_HIGH))
        self._attr_precision = DEFAULT_PRECISION
        self._attr_target_temperature_step = PRECISION_HALVES
        
        # Set initial HVAC mode. The config entry stores a plain string.
        self._attr_hvac_mode = HVACMode(
            options.get(CONF_INITIAL_HVAC_MODE, config.get(CONF_INITIAL_HVAC_MODE, HVACMode.AUTO))
        )
        # The mode turn_on resumes: the last mode other than off
        self._last_on_hvac_mode = (
            self._attr_hvac_mode if self._attr_hvac_mode != HVACMode.OFF else HVACMode.AUTO
        )
        
        # State variables
        self._attr_native_current_temperature = None
        self._attr_current_humidity = None
        # Last action reported by the main thermostat; the zone's own action
        # is derived from it in the hvac_action property. None while unknown.
        self._main_hvac_action: HVACAction | None = HVACAction.OFF
        self._attr_native_temperature_unit = UnitOfTemperature.FAHRENHEIT
        
        # Supported features and modes
        self._attr_supported_features = SUPPORT_FLAGS
            
        self._attr_hvac_modes = HVAC_MODES
        
        # Reverse heat/cool range flag — initial/fallback value before switch entity publishes its state
        self._initial_reverse_heat_cool_range = options.get(CONF_REVERSE_HEAT_COOL_RANGE, config.get(CONF_REVERSE_HEAT_COOL_RANGE, False))

        # Fan mode flags — initial/fallback values before select entities publish their states
        self._initial_heat_fan_mode = options.get(CONF_HEAT_FAN_MODE, config.get(CONF_HEAT_FAN_MODE, FanMode.AUTO))
        self._initial_cold_fan_mode = options.get(CONF_COLD_FAN_MODE, config.get(CONF_COLD_FAN_MODE, FanMode.AUTO))

        # Control variables
        self._active = False
        self._cur_temp = None
        self._cur_humidity = None
        self._temp_lock = asyncio.Lock()
        self._on_by_us = False
        self._main_thermostat_target_temperature: float | None = None
        # Set while the zone can't decide (see _control_blocker): why, the timer
        # that opens the dampers, and whether a warning was logged.
        self._hold_reason: str | None = None
        self._hold_unsub: CALLBACK_TYPE | None = None
        self._hold_logged = False

    async def async_added_to_hass(self) -> None:
        """Run when entity about to be added."""
        await super().async_added_to_hass()
        self.async_on_remove(self._async_clear_hold)

        # Add listeners for temperature sensors
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, self._temperature_sensor_entity_ids, self._async_sensor_changed
            )
        )
        
        # Add listener for humidity sensor if configured
        if self._humidity_sensor_entity_ids:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, self._humidity_sensor_entity_ids, self._async_sensor_changed
                )
            )
        
        # Add listener for main thermostat if configured
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, [self._main_thermostat_entity_id], self._async_main_thermostat_changed
            )
        )

        # Add listener for actuator switch
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, self._actuator_switch_entity_ids, self._async_switch_changed
            )
        )

        # Restore setpoints (converted to our native unit and checked against
        # min/max) and the HVAC mode from the last saved state.
        old_state = await self.async_get_last_state()
        if old_state is not None:
            if (stored := await self.async_get_last_climate_data(validate_range=True)) is not None:
                if stored.native_target_temperature is not None:
                    self._attr_native_target_temperature = stored.native_target_temperature
                if stored.native_target_temperature_low is not None:
                    self._attr_native_target_temperature_low = stored.native_target_temperature_low
                if stored.native_target_temperature_high is not None:
                    self._attr_native_target_temperature_high = stored.native_target_temperature_high

            if old_state.state in HVACMode:
                self._attr_hvac_mode = HVACMode(old_state.state)

            if (extra := await self.async_get_last_extra_data()) is not None:
                last_on = extra.as_dict().get("last_on_hvac_mode")
                if last_on in HVACMode and last_on != HVACMode.OFF:
                    self._last_on_hvac_mode = HVACMode(last_on)
            if self._attr_hvac_mode != HVACMode.OFF:
                self._last_on_hvac_mode = self._attr_hvac_mode

        else:
            # No previous state, set some defaults
            if self._attr_native_target_temperature is None:
                self._attr_native_target_temperature = self.min_temp
            _LOGGER.warning("No previously saved temperature, setting to %s", self._attr_native_target_temperature)

        # Set initial temperature and humidity
        self._async_update_temp(None)
        if self._humidity_sensor_entity_ids:
            self._async_update_humidity(None)
        
        # Set initial main thermostat state
        self._async_update_main_thermostat_state(None)

        # Register callback so the reverse switch entity can trigger re-control
        self.hass.data[DOMAIN][f"{self._entry_id}_on_reverse_change"] = self._async_control_heating_cooling

        # Run control now if Home Assistant is running (a reload), otherwise
        # once it starts. The listener is removed with the entity.
        self.async_on_remove(async_at_start(self.hass, self._async_at_start))

    async def _async_at_start(self, _hass: HomeAssistant) -> None:
        """Run control once Home Assistant has started."""
        await self._async_control_heating_cooling()

    @callback
    def _async_update_temp(self, state) -> None:
        """Update the zone temperature: the average of the sensors that have a reading.

        Sensors that are unavailable or not numeric are left out. With none
        left the temperature becomes None, and control holds the dampers.
        """
        avg_temp = self._async_calculate_average_sensor_state(
            self._temperature_sensor_entity_ids, temperature=True
        )
        self._cur_temp = avg_temp
        self._attr_native_current_temperature = avg_temp

    @callback
    def _async_update_humidity(self, state) -> None:
        """Update the zone humidity: the average of the sensors that have a reading."""
        avg_humidity = self._async_calculate_average_sensor_state(self._humidity_sensor_entity_ids)
        humidity = None if avg_humidity is None else int(avg_humidity)
        self._cur_humidity = humidity
        self._attr_current_humidity = humidity

    @callback
    def _async_update_main_thermostat_state(self, state) -> None:
        """Track the main thermostat's action and target, then re-run control."""
        if state is None:
            state = self.hass.states.get(self._main_thermostat_entity_id)

        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            # Unknown action; the zone shows no action while its damper is open.
            self._main_hvac_action = None
            self._main_thermostat_target_temperature = None
        else:
            self._main_hvac_action = _parse_hvac_action(state)
            # None while the main thermostat has no single target (heat_cool, off).
            # Its attributes are in temperature_unit, the unit Home Assistant
            # is set to.
            self._main_thermostat_target_temperature = self._to_native(
                _parse_float(state.attributes.get(ATTR_TEMPERATURE)),
                state.attributes.get("temperature_unit"),
            )

        task = self.hass.async_create_task(self._async_control_heating_cooling())
        task.add_done_callback(self._handle_control_task_done)

    @callback
    def _async_sensor_changed(self, event: Event[EventStateChangedData]) -> None:
        """Handle temperature/humidity sensor state changes.

        A sensor that goes unavailable or is removed is recalculated too, so
        it drops out of the average instead of leaving its last value behind.
        """
        entity_id = event.data["entity_id"]

        if entity_id in self._temperature_sensor_entity_ids:
            self._async_update_temp(event.data["new_state"])
        elif self._humidity_sensor_entity_ids and entity_id in self._humidity_sensor_entity_ids:
            self._async_update_humidity(event.data["new_state"])

        self.async_write_ha_state()
        # Use async_create_task with proper error handling
        task = self.hass.async_create_task(self._async_control_heating_cooling())
        task.add_done_callback(self._handle_control_task_done)

    @callback
    def _async_main_thermostat_changed(self, event: Event[EventStateChangedData]) -> None:
        """Handle main thermostat state changes, including its removal."""
        self._async_update_main_thermostat_state(event.data["new_state"])
        self.async_write_ha_state()

    @callback
    def _async_switch_changed(self, event) -> None:
        """Handle actuator switch state changes."""
        new_state = event.data["new_state"]
        if new_state is None or new_state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return

        self.async_write_ha_state()
        if not self._on_by_us:
            # If the switch was turned on/off manually, we need to update our control logic
            task = self.hass.async_create_task(self._async_control_heating_cooling())
            task.add_done_callback(self._handle_control_task_done)
        
        # Reset the flag after processing
        self._on_by_us = False
                                
    async def _async_control_heating_cooling(self, time=None) -> None:
        """Check if we need to turn heating/cooling on or off."""
        try:
            async with self._temp_lock:
                if not self._active and None not in (self._cur_temp, self._attr_native_target_temperature):
                    self._active = True
                    _LOGGER.info(
                        "Obtained current and target temperature. "
                        "Damper Thermostat active. %s, %s",
                        self._cur_temp,
                        self._attr_native_target_temperature,
                    )

                if not self._active:
                    return

                if self._attr_hvac_mode == HVACMode.OFF:
                    # The zone leaves its dampers alone in Off mode
                    self._async_clear_hold()
                    return

                if (reason := self._control_blocker()) is not None:
                    self._async_hold_dampers(reason)
                    return

                self._async_resume_control()
                await self._async_control_based_on_main_thermostat()

        except Exception as ex:
            _LOGGER.error("Error in control heating/cooling: %s", ex)

    def _control_blocker(self) -> str | None:
        """Return why the zone can't decide what its dampers should do, or None."""
        main_id = self._main_thermostat_entity_id
        main_state = self.hass.states.get(main_id)
        if main_state is None:
            return f"main thermostat {main_id} was not found"
        if main_state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return f"main thermostat {main_id} is {main_state.state}"
        if main_state.state not in HVACMode:
            return f"main thermostat {main_id} reports an unknown mode '{main_state.state}'"
        if self._cur_temp is None:
            return "none of its temperature sensors has a valid reading"
        return None

    @callback
    def _async_hold_dampers(self, reason: str) -> None:
        """Leave the dampers where they are, and open them if it lasts too long."""
        if reason == self._hold_reason:
            return

        if self._hold_reason is None:
            # Open the dampers if the zone still can't decide after the delay
            self._hold_unsub = async_call_later(
                self.hass, HOLD_BEFORE_OPEN, self._async_hold_expired
            )

        self._hold_reason = reason
        # During startup the main thermostat or the sensors may just not be
        # loaded yet; only log at warning level once Home Assistant is running.
        if self.hass.state is CoreState.running:
            self._hold_logged = True
            _LOGGER.warning(
                "%s can't control its dampers: %s. Leaving them as they are, "
                "and opening them if this lasts %d minutes",
                self.entity_id,
                reason,
                HOLD_BEFORE_OPEN.total_seconds() // 60,
            )
        else:
            _LOGGER.debug("%s holds its dampers during startup: %s", self.entity_id, reason)

    @callback
    def _async_resume_control(self) -> None:
        """End a hold, because the zone can decide again."""
        if self._hold_reason is None:
            return
        if self._hold_logged:
            _LOGGER.info("%s controls its dampers again", self.entity_id)
        self._async_clear_hold()

    @callback
    def _async_clear_hold(self) -> None:
        """Forget any hold and cancel its timer."""
        if self._hold_unsub is not None:
            self._hold_unsub()
            self._hold_unsub = None
        self._hold_reason = None
        self._hold_logged = False

    async def _async_hold_expired(self, _now) -> None:
        """Open the dampers of a zone that still can't decide."""
        self._hold_unsub = None
        async with self._temp_lock:
            if self._hold_reason is None or self._attr_hvac_mode == HVACMode.OFF:
                return
            self._hold_logged = True
            _LOGGER.warning(
                "%s still can't control its dampers (%s), opening them",
                self.entity_id,
                self._hold_reason,
            )
            if not self._is_actuator_open():
                await self._async_actuators_turn_on()

    async def _async_control_based_on_main_thermostat(self) -> None:
        """Control actuator based on main thermostat state and our temperature."""
        try:
            main_state = self.hass.states.get(self._main_thermostat_entity_id)
            if main_state is None:
                # _control_blocker() has already checked it, under the same lock
                return

            main_action = _parse_hvac_action(main_state)
            main_mode = HVACMode(main_state.state)
            
            # Deciding based on the low/high target temp and main thermostat current state
            # and our temperature to know if actuator needs to be closed or not
            should_deactivate = False
            should_deactivate_for_fan = False
            enough_cold = False
            enough_heat = False
            
            # The heat/cool is opposite of each other, so we need to deactivate
            if self._attr_hvac_mode == HVACMode.COOL and main_mode == HVACMode.HEAT:
                should_deactivate = True
            if self._attr_hvac_mode == HVACMode.HEAT and main_mode == HVACMode.COOL:
                should_deactivate = True

            # Fan Mode checks
            if main_mode == HVACMode.HEAT and main_action == HVACAction.FAN:
                if self._heat_fan_mode == FanMode.OFF:
                    should_deactivate_for_fan = True
                elif self._heat_fan_mode == FanMode.SMART and self._is_warm_enough():
                    should_deactivate_for_fan = True
            if main_mode == HVACMode.COOL and main_action == HVACAction.FAN:
                if self._cold_fan_mode == FanMode.OFF:
                    should_deactivate_for_fan = True
                elif self._cold_fan_mode == FanMode.SMART and self._is_cool_enough():
                    should_deactivate_for_fan = True
            should_deactivate = should_deactivate or should_deactivate_for_fan

            # Handle heat_cool mode
            if self._attr_hvac_mode == HVACMode.HEAT_COOL:
                if main_mode == HVACMode.COOL and main_action == HVACAction.COOLING:
                    enough_cold = self._is_cool_enough()
                if main_mode == HVACMode.HEAT and main_action in [HVACAction.HEATING, HVACAction.PREHEATING]:
                    enough_heat = self._is_warm_enough()
            should_deactivate = should_deactivate or enough_cold or enough_heat

            # Handle heat and cool modes
            if self._attr_hvac_mode == HVACMode.COOL and main_action == HVACAction.COOLING:
                enough_cold = self._is_cool_enough()
            if self._attr_hvac_mode == HVACMode.HEAT and main_action in [HVACAction.HEATING, HVACAction.PREHEATING]:
                enough_heat = self._is_warm_enough()
            should_deactivate = should_deactivate or enough_cold or enough_heat

            # Auto mode will always keep the actuator on
            if self._attr_hvac_mode == HVACMode.AUTO:
                should_deactivate = False

            current_device_active = await self._async_is_device_active()
            if should_deactivate and current_device_active:
                _LOGGER.info("Thermostat Control: Conditions not met, turning off actuator")
                await self._async_actuators_turn_off()
            elif not should_deactivate and not current_device_active:
                _LOGGER.info("Thermostat Control: Turning on actuator")
                await self._async_actuators_turn_on()
        except Exception as ex:
            _LOGGER.error("Error in main thermostat control: %s", ex)

    def _heat_target(self) -> float | None:
        """Setpoint the zone heats toward in its current mode."""
        if self._attr_hvac_mode == HVACMode.HEAT_COOL:
            if self._reverse_heat_cool_range:
                return self._attr_native_target_temperature_high
            return self._attr_native_target_temperature_low
        return self._attr_native_target_temperature

    def _cool_target(self) -> float | None:
        """Setpoint the zone cools toward in its current mode."""
        if self._attr_hvac_mode == HVACMode.HEAT_COOL:
            if self._reverse_heat_cool_range:
                return self._attr_native_target_temperature_low
            return self._attr_native_target_temperature_high
        return self._attr_native_target_temperature

    def _is_warm_enough(self) -> bool:
        """True once the zone is at least hot_tolerance above its heating setpoint."""
        target = self._heat_target()
        return target is not None and self._cur_temp is not None and target <= self._cur_temp - self._hot_tolerance

    def _is_cool_enough(self) -> bool:
        """True once the zone is at least cold_tolerance below its cooling setpoint."""
        target = self._cool_target()
        return target is not None and self._cur_temp is not None and target >= self._cur_temp + self._cold_tolerance

    def _is_actuator_open(self) -> bool:
        """Return True if any of this zone's actuator switches is on (damper open)."""
        for actuator in self._actuator_switch_entity_ids:
            state = self.hass.states.get(actuator)
            if state is not None and state.state == "on":
                return True
        return False

    async def _async_is_device_active(self) -> bool:
        """Check if the actuator switch is currently on."""
        try:
            return self._is_actuator_open()
        except Exception as ex:
            _LOGGER.error("Error checking device state: %s", ex)
            return False
    
    def _to_native(self, value: float | None, unit: str | None) -> float | None:
        """Convert a temperature in unit to °F, the entity's native unit.

        A missing or unknown unit is taken to be the unit Home Assistant is set to.
        """
        if value is None:
            return None
        if unit not in TemperatureConverter.VALID_UNITS:
            unit = self.hass.config.units.temperature_unit
        return TemperatureConverter.convert(value, unit, self.native_temperature_unit)

    def _async_calculate_average_sensor_state(
        self, sensor_ids, *, temperature: bool = False
    ) -> float | None:
        """Calculate the average state of sensors.

        With temperature, each reading is converted from its sensor's unit to °F.
        """
        states = []
        for sensor_id in sensor_ids:
            sensor_state = self.hass.states.get(sensor_id)
            if sensor_state is not None and sensor_state.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE):
                try:
                    value = float(sensor_state.state)
                except ValueError as ex:
                    _LOGGER.warning("Unable to parse state from sensor %s: %s", sensor_id, ex)
                    continue
                if temperature:
                    value = self._to_native(
                        value, sensor_state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
                    )
                states.append(value)

        if not states:
            return None

        return sum(states) / len(states)
    
    async def _async_get_actuator_switches_status(self) -> dict[str, str]:
        """Get the current status of all actuator switches."""
        try:
            status = {}
            for switch_id in self._actuator_switches_entity_ids:
                state = self.hass.states.get(switch_id)
                if state is not None:
                    status[switch_id] = state.state
                else:
                    status[switch_id] = "unavailable"
            return status
        except Exception as ex:
            _LOGGER.error("Error getting actuator switches status: %s", ex)
            return {}

    async def _async_actuators_turn_on(self) -> None:
        """Turn actuator on."""
        try:
            for actuator in self._actuator_switch_entity_ids: 
                data = {"entity_id": actuator}
                self._on_by_us = True
                await self.hass.services.async_call("switch", SERVICE_TURN_ON, data, blocking=False)
                _LOGGER.info("Turned on my actuator switch %s", actuator)
        except Exception as ex:
            _LOGGER.error("Error turning on actuator: %s", ex)
            self._on_by_us = False

    async def _async_actuators_turn_off(self) -> None:
        for actuator in self._actuator_switch_entity_ids:
            await self._async_actuator_turn_off(actuator)
    
    async def _async_actuator_turn_off(self, actuator_switch_entity_id) -> None:
        """Turn actuator off."""
        try:
            # Check if we can turn off more switches
            switches_status = await self._async_get_actuator_switches_status()
            current_off_count = sum(1 for status in switches_status.values() if status == "off")
            if current_off_count < self._max_switches_off:
                data = {"entity_id": actuator_switch_entity_id}
                self._on_by_us = True
                await self.hass.services.async_call("switch", SERVICE_TURN_OFF, data, blocking=False)
                _LOGGER.info("Turned off my actuator switch %s.",actuator_switch_entity_id)
                return
            
            # Find my position in the priority list
            try:
                my_position = self._actuator_switches_entity_ids.index(actuator_switch_entity_id)
            except ValueError:
                _LOGGER.error("My actuator switch %s not found in actuator_switches list", actuator_switch_entity_id)
                return
            
            # Look for a lower priority switch that's currently off to turn ON first
            lower_priority_switch_to_turn_on = None
            for i in range(len(self._actuator_switches_entity_ids) - 1, my_position, -1):
                switch_id = self._actuator_switches_entity_ids[i]
                if switches_status.get(switch_id) == "off":
                    lower_priority_switch_to_turn_on = switch_id
                    break
            
            # If no lower priority switch is available to turn on, don't turn off
            if lower_priority_switch_to_turn_on is None:
                _LOGGER.info(
                    "Cannot turn off actuator %s: no lower priority switch available to turn on",
                    actuator_switch_entity_id
                )
                return
            
            # Turn ON the lower priority switch first
            data = {"entity_id": lower_priority_switch_to_turn_on}
            await self.hass.services.async_call("switch", SERVICE_TURN_ON, data, blocking=False)
            
            # Now turn OFF my own switch
            data = {"entity_id": actuator_switch_entity_id}
            self._on_by_us = True
            await self.hass.services.async_call("switch", SERVICE_TURN_OFF, data, blocking=False)
            _LOGGER.info(
                "Turned off my actuator switch %s after turning on lower priority switch (switches off: %d/%d)",
                actuator_switch_entity_id,
                current_off_count,
                self._max_switches_off
            )
        except Exception as ex:
            _LOGGER.error("Error turning off actuator: %s", ex)
            self._on_by_us = False

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set hvac mode."""
        if hvac_mode == HVACMode.OFF:
            self._attr_hvac_mode = HVACMode.OFF
            # Off leaves the dampers alone; a later mode starts a new hold if needed
            self._async_clear_hold()
            if await self._async_is_device_active():
                await self._async_actuators_turn_off()
        else:
            self._attr_hvac_mode = hvac_mode
            self._last_on_hvac_mode = hvac_mode
            await self._async_control_heating_cooling()
        # Ensure we update the display
        self.async_write_ha_state()

    async def async_turn_on(self) -> None:
        """Turn the zone on in the mode it was last in before off.

        Home Assistant's default would pick heat_cool, then heat, then cool.
        """
        await self.async_set_hvac_mode(self._last_on_hvac_mode)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set new target temperature."""
        # Handle single temperature setpoint
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is not None and self.hvac_mode is not HVACMode.AUTO:
            self._attr_native_target_temperature = temperature
        
        # Handle dual temperature setpoints for AUTO and HEAT_COOL modes
        target_temp_low = kwargs.get(ATTR_TARGET_TEMP_LOW)
        if target_temp_low is not None and self.hvac_mode == HVACMode.HEAT_COOL:
            self._attr_native_target_temperature_low = target_temp_low
        
        target_temp_high = kwargs.get(ATTR_TARGET_TEMP_HIGH)
        if target_temp_high is not None and self.hvac_mode == HVACMode.HEAT_COOL:
            self._attr_native_target_temperature_high = target_temp_high
        
        # Only proceed if we actually got a temperature to set
        if any(temp is not None for temp in [temperature, target_temp_low, target_temp_high]):
            await self._async_control_heating_cooling()
            self.async_write_ha_state()

    @callback
    def _handle_control_task_done(self, task) -> None:
        """Handle completion of control task."""
        if task.exception():
            _LOGGER.error("Control task failed: %s", task.exception())
    
    @property
    def _reverse_heat_cool_range(self) -> bool:
        """Return current value of the Reverse Heat/Cool Range toggle from hass.data."""
        return self.hass.data[DOMAIN].get(
            f"{self._entry_id}_reverse_heat_cool_range",
            self._initial_reverse_heat_cool_range,
        )

    @property
    def _heat_fan_mode(self) -> str:
        """Return current value of the Heat Fan Mode select from hass.data ('Auto' or 'Off')."""
        return self.hass.data[DOMAIN].get(
            f"{self._entry_id}_{CONF_HEAT_FAN_MODE}",
            self._initial_heat_fan_mode,
        )

    @property
    def _cold_fan_mode(self) -> str:
        """Return current value of the Cold Fan Mode select from hass.data ('Auto' or 'Off')."""
        return self.hass.data[DOMAIN].get(
            f"{self._entry_id}_{CONF_COLD_FAN_MODE}",
            self._initial_cold_fan_mode,
        )

    @property
    def supported_features(self) -> ClimateEntityFeature:
        """Return the features of the current mode: the range only in heat_cool."""
        if self.hvac_mode == HVACMode.HEAT_COOL:
            return self._attr_supported_features
        return self._attr_supported_features & ~ClimateEntityFeature.TARGET_TEMPERATURE_RANGE
    
    @property
    def native_target_temperature(self) -> float | None:
        """Return the temperature we try to reach."""
        if self.hvac_mode in [HVACMode.COOL, HVACMode.HEAT]:
            return self._attr_native_target_temperature
        elif self.hvac_mode == HVACMode.AUTO: 
            return self._main_thermostat_target_temperature
        return None

    @property
    def native_target_temperature_high(self) -> float | None:
        """Return the highbound target temperature we try to reach."""
        if self.hvac_mode in [HVACMode.HEAT_COOL]:
            return self._attr_native_target_temperature_high
        return None

    @property
    def native_target_temperature_low(self) -> float | None:
        """Return the lowbound target temperature we try to reach."""
        if self.hvac_mode in [HVACMode.HEAT_COOL]:
            return self._attr_native_target_temperature_low
        return None

    @property
    def extra_restore_state_data(self) -> DamperThermostatStoredData:
        """Save every setpoint, not just the ones visible in the current mode.

        The default only stores low/high while the range feature is active and
        the single target only when it is shown, so switching modes and
        restarting would reset the hidden setpoints to their setup values.
        Also saves the mode turn_on resumes.
        """
        return DamperThermostatStoredData(
            native_current_temperature=self._attr_native_current_temperature,
            native_target_temperature=self._attr_native_target_temperature,
            native_target_temperature_high=self._attr_native_target_temperature_high,
            native_target_temperature_low=self._attr_native_target_temperature_low,
            native_temperature_unit=self.native_temperature_unit,
            last_on_hvac_mode=self._last_on_hvac_mode,
        )

    @property
    def hvac_action(self) -> HVACAction | None:
        """Return the zone's action.

        Air only reaches the zone while its damper is open, so the main
        thermostat's action is shown only then; a closed damper means idle.
        """
        if self._attr_hvac_mode == HVACMode.OFF:
            return HVACAction.OFF
        if not self._is_actuator_open():
            return HVACAction.IDLE
        return self._main_hvac_action

    @property
    def icon(self):
        """Return the icon based on current HVAC state."""
        # Dynamic icons based on mode and action
        if self._attr_hvac_mode == HVACMode.OFF:
            return "mdi:thermostat-off"
        elif self.hvac_action == HVACAction.HEATING:
            return "mdi:fire"
        elif self.hvac_action == HVACAction.COOLING:
            return "mdi:snowflake"
        elif self._attr_hvac_mode == HVACMode.AUTO:
            return "mdi:thermostat-auto"
        elif self._attr_hvac_mode == HVACMode.HEAT_COOL:
            return "mdi:sun-snowflake-variant"
        elif self._attr_hvac_mode == HVACMode.HEAT:
            return "mdi:radiator"
        elif self._attr_hvac_mode == HVACMode.COOL:
            return "mdi:air-conditioner"
        elif self._attr_hvac_mode == HVACMode.FAN_ONLY:
            return "mdi:fan-auto"
        else:
            return "mdi:thermostat"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the diagnostic state attributes."""
        # Tolerances are °F differences; show them in the unit HA is set to
        unit = self.hass.config.units.temperature_unit
        return {
            "actuator_switch": "Open" if self._is_actuator_open() else "Close",
            "cold_tolerance": round(
                TemperatureDeltaConverter.convert(self._cold_tolerance, self.native_temperature_unit, unit), 2
            ),
            "hot_tolerance": round(
                TemperatureDeltaConverter.convert(self._hot_tolerance, self.native_temperature_unit, unit), 2
            ),
        }

    @property
    def device_info(self) -> DeviceInfo:
        """Return device information about this thermostat."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry_id)},
            name=self._attr_name,
            manufacturer="SSalahi",
            model="Smart Damper Thermostat",
            sw_version="1.1.0"
        )
