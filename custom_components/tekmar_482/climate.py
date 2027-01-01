"""Provides functionality to interact with climate devices."""

from __future__ import annotations

from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate.const import (
    ATTR_HVAC_MODE,
    ATTR_TARGET_TEMP_HIGH,
    ATTR_TARGET_TEMP_LOW,
    FAN_AUTO,
    FAN_ON,
    PRESET_AWAY,
    PRESET_HOME,
    PRESET_SLEEP,
    ClimateEntityFeature as Feature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TekmarConfigEntry
from .const import (
    DEVICE_FEATURES,
    DEVICE_TYPES,
    ThaActiveDemand,
    ThaDeviceMode,
    ThaType,
    ThaValue,
)
from .entity import ThaEntity
from .helpers import degCtoE, degEtoC, degHtoC


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: TekmarConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Setup entry."""
    hub = config_entry.runtime_data

    entities = []

    for device in hub.tha_devices:
        if DEVICE_TYPES[device.tha_device["type"]] == ThaType.THERMOSTAT:
            entities.append(ThaClimateThermostat(device, config_entry))
            entities.append(ThaClimateFloor(device, config_entry))

    if entities:
        async_add_entities(entities)


class ThaClimateBase(ThaEntity, ClimateEntity):
    """Base class for Tekmar climate entities."""


class ThaClimateThermostat(ThaClimateBase):
    """A Tekmar thermostat entity."""

    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_max_humidity = 80
    _attr_min_humidity = 20
    _attr_translation_key = "thermostat"
    # The thermostat is the device's main entity, so it takes the device name.
    _attr_name = None

    @property
    def unique_id(self) -> str:
        """Return the unique id."""
        return f"{self.config_entry_id}-{self._tekmar_tha.device_id}-climate"

    @property
    def max_temp(self):
        """Return the max temp."""
        if (
            self._tekmar_tha.config_heat_setpoint_max
            >= self._tekmar_tha.config_cool_setpoint_max
        ):
            return self._tekmar_tha.config_heat_setpoint_max
        return self._tekmar_tha.config_cool_setpoint_max

    @property
    def min_temp(self):
        """Return the min temp."""
        if (
            self._tekmar_tha.config_heat_setpoint_min
            <= self._tekmar_tha.config_cool_setpoint_min
        ):
            return self._tekmar_tha.config_heat_setpoint_min
        return self._tekmar_tha.config_cool_setpoint_min

    @property
    def supported_features(self):
        """Return the supported features."""
        supported_features = Feature.TURN_OFF

        if (
            self._tekmar_tha.tha_device["attributes"].ZoneHeating == 1
            and self._tekmar_tha.tha_device["attributes"].ZoneCooling == 1
        ):
            supported_features = supported_features | Feature.TARGET_TEMPERATURE_RANGE
        elif (
            self._tekmar_tha.tha_device["attributes"].ZoneHeating == 1
            or self._tekmar_tha.tha_device["attributes"].ZoneCooling == 1
        ):
            supported_features = supported_features | Feature.TARGET_TEMPERATURE

        if self._tekmar_tha.tha_device["attributes"].FanPercent == 1:
            supported_features = supported_features | Feature.FAN_MODE

        if DEVICE_FEATURES[self._tekmar_tha.tha_device["type"]]["humid"]:
            if (
                self._tekmar_tha.humidity_setpoint_min != ThaValue.NA_8
                or self._tekmar_tha.humidity_setpoint_max != ThaValue.NA_8
            ) and not (
                ThaValue.NA_8
                not in (
                    self._tekmar_tha.humidity_setpoint_min,
                    self._tekmar_tha.humidity_setpoint_max,
                )
            ):
                supported_features = supported_features | Feature.TARGET_HUMIDITY

        return supported_features

    @property
    def current_temperature(self):
        """Return the current temperature."""
        if (
            self._tekmar_tha.current_temperature == ThaValue.NA_16
            or self._tekmar_tha.current_temperature is None
        ):
            return None

        try:
            return degHtoC(self._tekmar_tha.current_temperature)
            # temp = degHtoC(self._tekmar_tha.current_temperature)
            # return round(temp, 0)

        except TypeError:
            return None

    @property
    def current_humidity(self):
        """Return the current humidity."""
        if (
            self._tekmar_tha.relative_humidity == ThaValue.NA_8
            or self._tekmar_tha.relative_humidity is None
        ):
            return None

        return self._tekmar_tha.relative_humidity

    @property
    def hvac_modes(self) -> list[str]:
        """Return the hvac modes."""
        hvac_modes = [HVACMode.OFF]

        if (
            self._tekmar_tha.tha_device["attributes"].ZoneHeating == 1
            or self._tekmar_tha.tha_device["attributes"].SlabSetpoint == 1
        ):
            hvac_modes.append(HVACMode.HEAT)

        if self._tekmar_tha.tha_device["attributes"].ZoneCooling == 1:
            hvac_modes.append(HVACMode.COOL)

        if (
            self._tekmar_tha.tha_device["attributes"].ZoneHeating == 1
            and self._tekmar_tha.tha_device["attributes"].ZoneCooling == 1
        ):
            hvac_modes.append(HVACMode.HEAT_COOL)

        return hvac_modes

    @property
    def hvac_mode(self):
        """Return the hvac mode."""
        if self._tekmar_tha.mode_setting == ThaDeviceMode.OFF:
            return HVACMode.OFF
        if self._tekmar_tha.mode_setting == ThaDeviceMode.HEAT:
            return HVACMode.HEAT
        if self._tekmar_tha.mode_setting == ThaDeviceMode.AUTO:
            return HVACMode.HEAT_COOL
        if self._tekmar_tha.mode_setting == ThaDeviceMode.COOL:
            return HVACMode.COOL
        if self._tekmar_tha.mode_setting == ThaDeviceMode.VENT:
            return HVACMode.FAN_ONLY
        if self._tekmar_tha.mode_setting == ThaDeviceMode.EMERGENCY:
            return HVACMode.HEAT
        return None

    @property
    def fan_modes(self):
        """Return the fan modes."""
        if self._tekmar_tha.tha_device["attributes"].FanPercent == 1:
            return [FAN_ON, FAN_AUTO]
        return None

    @property
    def fan_mode(self):
        """Return the fan mode."""
        if self._tekmar_tha.tha_device["type"] in [99203, 99202, 99201]:
            if self._tekmar_tha.fan_percent == 10:
                return FAN_ON
            return FAN_AUTO

        if self._tekmar_tha.fan_percent == 100:
            return FAN_ON
        return FAN_AUTO

    @property
    def target_humidity(self):
        """Return the target humidity."""
        if (
            self._tekmar_tha.humidity_setpoint_min != ThaValue.NA_8
            and self._tekmar_tha.humidity_setpoint_max == ThaValue.NA_8
        ):
            return self._tekmar_tha.humidity_setpoint_min

        if (
            self._tekmar_tha.humidity_setpoint_min == ThaValue.NA_8
            and self._tekmar_tha.humidity_setpoint_max != ThaValue.NA_8
        ):
            return self._tekmar_tha.humidity_setpoint_max

        if (
            self._tekmar_tha.humidity_setpoint_min == ThaValue.NA_8
            and self._tekmar_tha.humidity_setpoint_max == ThaValue.NA_8
        ):
            return None

        return None

    @property
    def preset_mode(self):
        """Return the preset mode."""
        if self._tekmar_tha.setback_state == 0x00:
            return PRESET_HOME

        if self._tekmar_tha.setback_state == 0x01:
            return PRESET_SLEEP

        if self._tekmar_tha.setback_state == 0x02:
            return PRESET_HOME

        if self._tekmar_tha.setback_state == 0x03:
            return PRESET_SLEEP

        if self._tekmar_tha.setback_state == 0x04:
            return PRESET_HOME

        if self._tekmar_tha.setback_state == 0x05:
            return PRESET_SLEEP

        if self._tekmar_tha.setback_state == 0x06:
            return PRESET_AWAY

        return None

    @property
    def hvac_action(self):
        """Return the hvac action."""
        if self._tekmar_tha.mode_setting == ThaDeviceMode.OFF:
            return HVACAction.OFF

        if self._tekmar_tha.active_demand == ThaActiveDemand.IDLE:
            return HVACAction.IDLE

        if self._tekmar_tha.active_demand == ThaActiveDemand.HEAT:
            return HVACAction.HEATING

        if self._tekmar_tha.active_demand == ThaActiveDemand.COOL:
            return HVACAction.COOLING

        return None

    @property
    def target_temperature(self):
        """Return the target temperature."""
        if self._tekmar_tha.tha_device["attributes"].ZoneHeating == 1:
            this_device_setpoint = self._tekmar_tha.heat_setpoint

        elif self._tekmar_tha.tha_device["attributes"].ZoneCooling == 1:
            # Without zone heating, heat mode only heats the floor.
            if self.hvac_mode == HVACMode.HEAT:
                return None
            this_device_setpoint = self._tekmar_tha.cool_setpoint

        else:
            return None

        if this_device_setpoint == ThaValue.NA_8 or this_device_setpoint is None:
            return None

        try:
            # temp = degEtoC(this_device_setpoint)
            # return round(temp, 0)
            return degEtoC(this_device_setpoint)

        except TypeError:
            return None

    @property
    def target_temperature_high(self):
        """Return the target temperature high."""
        if (
            self._tekmar_tha.cool_setpoint == ThaValue.NA_8
            or self._tekmar_tha.cool_setpoint is None
        ):
            return None

        try:
            return degEtoC(self._tekmar_tha.cool_setpoint)

        except TypeError:
            return None

    @property
    def target_temperature_low(self):
        """Return the target temperature low."""
        if (
            self._tekmar_tha.heat_setpoint == ThaValue.NA_8
            or self._tekmar_tha.heat_setpoint is None
        ):
            return None

        try:
            return degEtoC(self._tekmar_tha.heat_setpoint)

        except TypeError:
            return None

    async def async_set_temperature(self, **kwargs):
        """Set temperature, and the hvac mode if one is given."""
        heat_setpoint = None
        cool_setpoint = None

        if (hvac_mode := kwargs.get(ATTR_HVAC_MODE)) is not None:
            await self.async_handle_set_hvac_mode_service(hvac_mode)

        if self.supported_features & Feature.TARGET_TEMPERATURE:
            if self._tekmar_tha.tha_device["attributes"].ZoneHeating == 1:
                heat_setpoint = kwargs.get(ATTR_TEMPERATURE)

            # Without zone heating, heat mode only heats the floor. A mode given
            # with the temperature is still queued, so check it first.
            elif (hvac_mode or self.hvac_mode) != HVACMode.HEAT:
                cool_setpoint = kwargs.get(ATTR_TEMPERATURE)

        elif self.supported_features & Feature.TARGET_TEMPERATURE_RANGE:
            heat_setpoint = kwargs.get(ATTR_TARGET_TEMP_LOW)
            cool_setpoint = kwargs.get(ATTR_TARGET_TEMP_HIGH)

        if heat_setpoint is not None:
            heat_setpoint = int(round(degCtoE(heat_setpoint), 0))
            await self._tekmar_tha.set_heat_setpoint_txqueue(heat_setpoint)

        if cool_setpoint is not None:
            cool_setpoint = int(round(degCtoE(cool_setpoint), 0))
            await self._tekmar_tha.set_cool_setpoint_txqueue(cool_setpoint)

    async def async_set_hvac_mode(self, hvac_mode):
        """Set hvac mode."""
        if hvac_mode == HVACMode.OFF:
            value = ThaDeviceMode.OFF
        elif hvac_mode == HVACMode.HEAT:
            value = ThaDeviceMode.HEAT
        elif hvac_mode == HVACMode.COOL:
            value = ThaDeviceMode.COOL
        elif hvac_mode == HVACMode.HEAT_COOL:
            value = ThaDeviceMode.AUTO
        else:
            raise NotImplementedError

        await self._tekmar_tha.set_mode_setting_txqueue(value)

    async def async_turn_off(self):
        """Turn the entity off."""
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_fan_mode(self, fan_mode):
        """Set fan mode."""
        if fan_mode == FAN_ON:
            if self._tekmar_tha.tha_device["type"] in [99203, 99202, 99201]:
                value = 10
            else:
                value = 100

        elif fan_mode == FAN_AUTO:
            value = 0

        else:
            raise NotImplementedError

        await self._tekmar_tha.set_fan_percent_txqueue(value)

    async def async_set_humidity(self, humidity):
        """Set humidity."""
        if (
            self._tekmar_tha.humidity_setpoint_min != ThaValue.NA_8
            and self._tekmar_tha.humidity_setpoint_max == ThaValue.NA_8
        ):
            await self._tekmar_tha.set_humidity_setpoint_min_txqueue(humidity)

        elif (
            self._tekmar_tha.humidity_setpoint_min == ThaValue.NA_8
            and self._tekmar_tha.humidity_setpoint_max != ThaValue.NA_8
        ):
            await self._tekmar_tha.set_humidity_setpoint_max_txqueue(humidity)

        elif (
            self._tekmar_tha.humidity_setpoint_min == ThaValue.NA_8
            and self._tekmar_tha.humidity_setpoint_max == ThaValue.NA_8
        ):
            pass

        else:
            pass


class ThaClimateFloor(ThaClimateBase):
    """The floor (slab) side of a Tekmar thermostat.

    The thermostat has one mode for both its room and floor setpoints. This
    entity shows the floor as heating whenever the thermostat's mode heats,
    and only changes the thermostat's mode when the floor is switched between
    heating and off.
    """

    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_translation_key = "floor"
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT]
    _attr_supported_features = (
        Feature.TARGET_TEMPERATURE | Feature.TURN_OFF | Feature.TURN_ON
    )

    _HEATING_MODES = (ThaDeviceMode.HEAT, ThaDeviceMode.AUTO, ThaDeviceMode.EMERGENCY)

    @property
    def unique_id(self) -> str:
        """Return the unique id."""
        return f"{self.config_entry_id}-{self._tekmar_tha.device_id}-floor-climate"

    @property
    def entity_registry_enabled_default(self) -> bool:
        """Return the entity registry enabled default."""
        return self._tekmar_tha.tha_device["attributes"].has_floor

    @property
    def available(self) -> bool:
        """Return the available."""
        if not self._tekmar_tha.tha_device["attributes"].has_floor:
            return False
        return super().available

    @property
    def min_temp(self):
        """Return the min temp."""
        return self._tekmar_tha.config_slab_setpoint_min

    @property
    def max_temp(self):
        """Return the max temp."""
        return self._tekmar_tha.config_slab_setpoint_max

    @property
    def current_temperature(self):
        """Return the current floor temperature."""
        if self._tekmar_tha.current_floor_temperature in (
            ThaValue.NA_16,
            ThaValue.OFF,
            None,
        ):
            return None

        try:
            return degHtoC(self._tekmar_tha.current_floor_temperature)
        except TypeError:
            return None

    @property
    def target_temperature(self):
        """Return the floor setpoint."""
        if self._tekmar_tha.slab_setpoint in (ThaValue.NA_8, None):
            return None

        try:
            return degEtoC(self._tekmar_tha.slab_setpoint)
        except TypeError:
            return None

    @property
    def hvac_mode(self):
        """Return heat if the thermostat's mode heats, else off."""
        if self._tekmar_tha.mode_setting is None:
            return None
        if self._tekmar_tha.mode_setting in self._HEATING_MODES:
            return HVACMode.HEAT
        return HVACMode.OFF

    @property
    def hvac_action(self):
        """Return the hvac action.

        The thermostat reports one demand for the whole zone, so heat demand
        can't be told apart between the room and the floor.
        """
        if self.hvac_mode != HVACMode.HEAT:
            return HVACAction.OFF

        if self._tekmar_tha.active_demand == ThaActiveDemand.HEAT:
            return HVACAction.HEATING

        if self._tekmar_tha.active_demand in (
            ThaActiveDemand.IDLE,
            ThaActiveDemand.COOL,
        ):
            return HVACAction.IDLE

        return None

    async def async_set_temperature(self, **kwargs):
        """Set the floor setpoint, and the hvac mode if one is given."""
        if (hvac_mode := kwargs.get(ATTR_HVAC_MODE)) is not None:
            await self.async_handle_set_hvac_mode_service(hvac_mode)

        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is None:
            return

        slab_setpoint = int(round(degCtoE(temperature), 0))
        await self._tekmar_tha.set_slab_setpoint_txqueue(slab_setpoint)

    async def async_set_hvac_mode(self, hvac_mode):
        """Set hvac mode.

        Only a change between heating and off changes the thermostat's mode.
        Turning the floor off in auto leaves the room cooling, if it can.
        """
        if hvac_mode == self.hvac_mode:
            return

        if hvac_mode == HVACMode.HEAT:
            value = ThaDeviceMode.HEAT
        elif hvac_mode == HVACMode.OFF:
            if (
                self._tekmar_tha.mode_setting == ThaDeviceMode.AUTO
                and self._tekmar_tha.tha_device["attributes"].ZoneCooling == 1
            ):
                value = ThaDeviceMode.COOL
            else:
                value = ThaDeviceMode.OFF
        else:
            raise NotImplementedError

        await self._tekmar_tha.set_mode_setting_txqueue(value)

    async def async_turn_on(self):
        """Turn the floor on."""
        await self.async_set_hvac_mode(HVACMode.HEAT)

    async def async_turn_off(self):
        """Turn the floor off."""
        await self.async_set_hvac_mode(HVACMode.OFF)
