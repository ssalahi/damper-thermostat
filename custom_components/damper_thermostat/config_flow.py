"""Config flow for Damper Thermostat integration."""
from __future__ import annotations

from collections.abc import Mapping
import logging
import math
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow, OptionsFlowWithReload
from homeassistant.components.climate.const import HVACMode
from homeassistant.const import CONF_NAME, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.helpers import selector
import homeassistant.helpers.config_validation as cv
from homeassistant.util.unit_conversion import (
    TemperatureConverter,
    TemperatureDeltaConverter,
)

from . import get_global_setting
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
    CONF_GLOBAL_SETTINGS,
    CONF_GLOBAL_ACTUATOR_SWITCHES,
    CONF_GLOBAL_MAX_SWITCHES_OFF,
    CONF_GLOBAL_MIN_TEMP,
    CONF_GLOBAL_MAX_TEMP,
    DEFAULT_TOLERANCE,
    DEFAULT_MIN_TEMP,
    DEFAULT_MAX_TEMP,
    DEFAULT_TARGET_TEMP,
    DEFAULT_TARGET_TEMP_LOW,
    DEFAULT_TARGET_TEMP_HIGH,
    DEFAULT_MAX_SWITCHES_OFF,
)

_LOGGER = logging.getLogger(__name__)

# Temperatures are stored in °F. The forms show and accept the unit Home
# Assistant is set to, and convert on the way in and out.
STORED_UNIT = UnitOfTemperature.FAHRENHEIT
# Absolute temperatures
TEMPERATURE_KEYS = (
    CONF_GLOBAL_MIN_TEMP,
    CONF_GLOBAL_MAX_TEMP,
    CONF_TARGET_TEMP,
    CONF_TARGET_TEMP_LOW,
    CONF_TARGET_TEMP_HIGH,
)
# Temperature differences
TOLERANCE_KEYS = (CONF_COLD_TOLERANCE, CONF_HOT_TOLERANCE)


def _convert(value: float, from_unit: str, to_unit: str, *, delta: bool) -> float:
    """Convert a temperature, or a temperature difference with delta."""
    converter = TemperatureDeltaConverter if delta else TemperatureConverter
    return converter.convert(value, from_unit, to_unit)


def _to_form(hass: HomeAssistant, value: float, *, delta: bool = False) -> float:
    """Convert a stored °F value to the unit of the form."""
    unit = hass.config.units.temperature_unit
    if unit == STORED_UNIT:
        return value
    return round(_convert(value, STORED_UNIT, unit, delta=delta), 2 if delta else 1)


def _form_values(hass: HomeAssistant, values: Mapping[str, Any]) -> dict[str, Any]:
    """Return stored values with their temperatures in the unit of the form."""
    result = dict(values)
    for key in (*TEMPERATURE_KEYS, *TOLERANCE_KEYS):
        if isinstance(result.get(key), (int, float)):
            result[key] = _to_form(hass, result[key], delta=key in TOLERANCE_KEYS)
    return result


def _stored_values(hass: HomeAssistant, values: Mapping[str, Any]) -> dict[str, Any]:
    """Return form input with its temperatures converted to °F for storage."""
    unit = hass.config.units.temperature_unit
    result = dict(values)
    if unit == STORED_UNIT:
        return result
    for key in (*TEMPERATURE_KEYS, *TOLERANCE_KEYS):
        if isinstance(result.get(key), (int, float)):
            result[key] = round(
                _convert(result[key], unit, STORED_UNIT, delta=key in TOLERANCE_KEYS), 2
            )
    return result


def _temperature(hass: HomeAssistant, low: float, high: float, *, delta: bool = False) -> vol.All:
    """Validate a temperature given in the form's unit, within a range given in °F."""
    unit = hass.config.units.temperature_unit
    low, high = (
        _convert(value, STORED_UNIT, unit, delta=delta) if unit != STORED_UNIT else value
        for value in (low, high)
    )
    # Round outward, so a bound shown with two decimals is still accepted
    return vol.All(
        vol.Coerce(float),
        vol.Range(min=math.floor(low * 100) / 100, max=math.ceil(high * 100) / 100),
    )


def _placeholders(hass: HomeAssistant, **extra: str) -> dict[str, str]:
    """Return the description placeholders of a form, with the temperature unit."""
    return {"unit": hass.config.units.temperature_unit, **extra}


def global_settings_schema(hass: HomeAssistant) -> vol.Schema:
    """Return the Global Settings form, in the unit Home Assistant is set to."""
    return vol.Schema(
        {
            vol.Required(CONF_GLOBAL_ACTUATOR_SWITCHES): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="switch", multiple=True)
            ),
            vol.Optional(CONF_GLOBAL_MAX_SWITCHES_OFF, default=DEFAULT_MAX_SWITCHES_OFF): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=10)
            ),
            vol.Optional(
                CONF_GLOBAL_MIN_TEMP, default=_to_form(hass, DEFAULT_MIN_TEMP)
            ): _temperature(hass, 40, 80),
            vol.Optional(
                CONF_GLOBAL_MAX_TEMP, default=_to_form(hass, DEFAULT_MAX_TEMP)
            ): _temperature(hass, 50, 100),
        }
    )


def device_schema(hass: HomeAssistant) -> vol.Schema:
    """Return the form that adds a zone, in the unit Home Assistant is set to."""
    return vol.Schema(
        {
            vol.Required(CONF_NAME): cv.string,
            vol.Required(CONF_TEMPERATURE_SENSOR): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="temperature", multiple=True)
            ),
            vol.Optional(CONF_HUMIDITY_SENSOR): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="humidity", multiple=True)
            ),
            vol.Required(CONF_MAIN_THERMOSTAT): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="climate")
            ),
            vol.Required(CONF_ACTUATOR_SWITCH): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="switch", multiple=True)
            ),
            vol.Optional(
                CONF_COLD_TOLERANCE, default=_to_form(hass, DEFAULT_TOLERANCE, delta=True)
            ): _temperature(hass, 0.1, 10.0, delta=True),
            vol.Optional(
                CONF_HOT_TOLERANCE, default=_to_form(hass, DEFAULT_TOLERANCE, delta=True)
            ): _temperature(hass, 0.1, 10.0, delta=True),
            vol.Optional(
                CONF_TARGET_TEMP, default=_to_form(hass, DEFAULT_TARGET_TEMP)
            ): _temperature(hass, 50, 80),
            vol.Optional(
                CONF_TARGET_TEMP_LOW, default=_to_form(hass, DEFAULT_TARGET_TEMP_LOW)
            ): _temperature(hass, 40, 80),
            vol.Optional(
                CONF_TARGET_TEMP_HIGH, default=_to_form(hass, DEFAULT_TARGET_TEMP_HIGH)
            ): _temperature(hass, 50, 99),
            vol.Optional(CONF_INITIAL_HVAC_MODE, default=HVACMode.AUTO): selector.selector({
                "select": {
                    "options": [HVACMode.HEAT, HVACMode.COOL, HVACMode.AUTO, HVACMode.HEAT_COOL, HVACMode.OFF],
                    "mode": "dropdown"
                    }
            }),
        }
    )


def options_schema(hass: HomeAssistant) -> vol.Schema:
    """Return the zone options form, in the unit Home Assistant is set to."""
    return vol.Schema(
        {
            vol.Optional(CONF_NAME): cv.string,
            vol.Required(CONF_TEMPERATURE_SENSOR): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="temperature", multiple=True)
            ),
            vol.Optional(CONF_HUMIDITY_SENSOR): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="humidity", multiple=True)
            ),
            vol.Required(CONF_MAIN_THERMOSTAT): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="climate")
            ),
            vol.Required(CONF_ACTUATOR_SWITCH): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="switch", multiple=True)
            ),
            vol.Optional(CONF_COLD_TOLERANCE): _temperature(hass, 0.1, 10.0, delta=True),
            vol.Optional(CONF_HOT_TOLERANCE): _temperature(hass, 0.1, 10.0, delta=True),
        }
    )


async def check_inside_global_actuator_switches(
        hass: HomeAssistant, new_actuator_switches: list[str]
        ) -> dict[str, str]:
    """Update global actuator switches list with new switches if they don't exist."""

    errors = {}

    # Get current global actuator switches
    current_global_switches = get_global_setting(hass, CONF_GLOBAL_ACTUATOR_SWITCHES, [])

    # Add new switches that don't already exist
    updated_global_switches = list(current_global_switches)
    for switch in new_actuator_switches:
        if switch not in updated_global_switches:
            errors[CONF_ACTUATOR_SWITCH] = "actuator_switch_not_in_global"

    return errors


class DamperThermostatConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Damper Thermostat."""

    VERSION = 1
    MINOR_VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        # Check if global settings already exist
        existing_entries = self.hass.config_entries.async_entries(DOMAIN)
        global_settings_entry = next(
            (entry for entry in existing_entries
             if entry.data.get("entry_type") == CONF_GLOBAL_SETTINGS),
            None
        )

        if global_settings_entry is None:
            # No global settings exist, redirect to global settings creation
            return await self.async_step_global_settings(user_input)
        else:
            # Global settings exist, redirect to device creation
            return await self.async_step_device(user_input)

    async def async_step_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle device configuration."""
        if user_input is None:
            return self.async_show_form(
                step_id="device",
                data_schema=device_schema(self.hass),
                description_placeholders=_placeholders(self.hass),
            )

        errors = {}

        # Validate temperature ranges
        errors.update(self._validate_temperature_ranges(user_input))

        # Validate actuator switch
        errors.update(await check_inside_global_actuator_switches(self.hass ,user_input[CONF_ACTUATOR_SWITCH]))

        if errors:
            return self.async_show_form(
                step_id="device",
                data_schema=self.add_suggested_values_to_schema(
                    device_schema(self.hass), user_input
                ),
                errors=errors,
                description_placeholders=_placeholders(self.hass),
            )

        # Create a unique ID based on the actuator switch entity
        actuator_switches = "_".join(user_input[CONF_ACTUATOR_SWITCH])
        await self.async_set_unique_id(f"{actuator_switches}_{DOMAIN}")
        self._abort_if_unique_id_configured()

        return self.async_create_entry(
            title=user_input[CONF_NAME], data=_stored_values(self.hass, user_input)
        )

    async def async_step_global_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle global settings configuration."""
        if user_input is None:
            return self.async_show_form(
                step_id=CONF_GLOBAL_SETTINGS,
                data_schema=global_settings_schema(self.hass),
                description_placeholders=_placeholders(self.hass),
            )

        errors = {}

        # Validate temperature ranges (both in the form's unit)
        min_temp = user_input.get(CONF_GLOBAL_MIN_TEMP, _to_form(self.hass, DEFAULT_MIN_TEMP))
        max_temp = user_input.get(CONF_GLOBAL_MAX_TEMP, _to_form(self.hass, DEFAULT_MAX_TEMP))

        if min_temp >= max_temp:
            errors[CONF_GLOBAL_MIN_TEMP] = "min_temp_must_be_less_than_max_temp"

        if errors:
            return self.async_show_form(
                step_id=CONF_GLOBAL_SETTINGS,
                data_schema=self.add_suggested_values_to_schema(
                    global_settings_schema(self.hass), user_input
                ),
                errors=errors,
                description_placeholders=_placeholders(self.hass),
            )

        # Create global settings entry
        data = _stored_values(self.hass, user_input)
        data["entry_type"] = CONF_GLOBAL_SETTINGS
        await self.async_set_unique_id(f"{DOMAIN}_{CONF_GLOBAL_SETTINGS}")
        self._abort_if_unique_id_configured()

        return self.async_create_entry(title="Global Settings", data=data)

    def _validate_temperature_ranges(self, user_input: dict[str, Any]) -> dict[str, str]:
        """Validate temperature range settings (both in the form's unit)."""
        errors = {}

        target_temp_low = user_input.get(CONF_TARGET_TEMP_LOW, _to_form(self.hass, DEFAULT_TARGET_TEMP_LOW))
        target_temp_high = user_input.get(CONF_TARGET_TEMP_HIGH, _to_form(self.hass, DEFAULT_TARGET_TEMP_HIGH))

        if target_temp_low >= target_temp_high:
            errors[CONF_TARGET_TEMP_LOW] = "temp_low_must_be_less_than_temp_high"

        return errors

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Get the options flow for this handler."""
        return DamperThermostatOptionsFlow()


class DamperThermostatOptionsFlow(OptionsFlowWithReload):
    """Handle options flow for Damper Thermostat."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        # Check if this is a global settings entry or a device entry
        is_global_settings = self.config_entry.data.get("entry_type") == CONF_GLOBAL_SETTINGS

        if is_global_settings:
            return await self.async_step_global_settings(user_input)
        else:
            return await self.async_step_device(user_input)

    async def async_step_global_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle global settings options."""
        if user_input is not None:
            errors = {}

            # Validate temperature ranges (both in the form's unit)
            min_temp = user_input.get(CONF_GLOBAL_MIN_TEMP, _to_form(self.hass, DEFAULT_MIN_TEMP))
            max_temp = user_input.get(CONF_GLOBAL_MAX_TEMP, _to_form(self.hass, DEFAULT_MAX_TEMP))

            if min_temp >= max_temp:
                errors[CONF_GLOBAL_MIN_TEMP] = "min_temp_must_be_less_than_max_temp"

            if errors:
                return self.async_show_form(
                    step_id="global_settings",
                    data_schema=self.add_suggested_values_to_schema(
                        global_settings_schema(self.hass), user_input
                    ),
                    errors=errors,
                    description_placeholders=_placeholders(self.hass),
                )

            return self.async_create_entry(data=_stored_values(self.hass, user_input))

        # Merge current config data and options for suggested values
        suggested_values = {**self.config_entry.data, **self.config_entry.options}

        return self.async_show_form(
            step_id="global_settings",
            data_schema=self.add_suggested_values_to_schema(
                global_settings_schema(self.hass), _form_values(self.hass, suggested_values)
            ),
            description_placeholders=_placeholders(self.hass),
        )

    async def async_step_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle device options."""
        if user_input is not None:
            errors = {}

            # Validate actuator switch
            if CONF_ACTUATOR_SWITCH in user_input:
                errors.update(await check_inside_global_actuator_switches(self.hass ,user_input[CONF_ACTUATOR_SWITCH]))

            # Basic validation for temperature ranges
            if errors:
                return self.async_show_form(
                    step_id="device",
                    data_schema=self.add_suggested_values_to_schema(
                        options_schema(self.hass), user_input
                    ),
                    errors=errors,
                    description_placeholders=_placeholders(
                        self.hass, name=self.config_entry.title
                    ),
                )

            # A cleared optional selector is omitted from user_input, which would
            # make the entity fall back to the sensor from the original setup.
            # Store an explicit empty list so removing the sensor sticks.
            user_input.setdefault(CONF_HUMIDITY_SENSOR, [])

            # Update the config entry title if name changed
            if user_input.get(CONF_NAME) and user_input[CONF_NAME] != self.config_entry.title:
                self.hass.config_entries.async_update_entry(
                    self.config_entry, title=user_input[CONF_NAME]
                )

            return self.async_create_entry(data=_stored_values(self.hass, user_input))

        # Merge current config data and options for suggested values
        suggested_values = {**self.config_entry.data, **self.config_entry.options}

        return self.async_show_form(
            step_id="device",
            data_schema=self.add_suggested_values_to_schema(
                options_schema(self.hass), _form_values(self.hass, suggested_values)
            ),
            description_placeholders=_placeholders(self.hass, name=self.config_entry.title),
        )
