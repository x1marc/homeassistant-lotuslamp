"""Effect speed and transition time of LotusLamp X lamps."""

from __future__ import annotations

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LotusLampConfigEntry, protocol
from .const import DEFAULT_SPEED, DEFAULT_STEP_RATE, DEFAULT_TRANSITION, MAX_TRANSITION
from .entity import LotusLampEntity, log_lamp_errors

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LotusLampConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the transition time, and the speed if the lamp has effects."""
    entities: list[LampNumber] = [TransitionTime(entry), StepRate(entry)]
    if entry.runtime_data.model.has_color:
        entities.append(EffectSpeed(entry))
    async_add_entities(entities)


class LampNumber(LotusLampEntity, RestoreNumber):
    """A setting that the lamp does not report."""

    _attr_mode = NumberMode.SLIDER

    def __init__(self, entry: LotusLampConfigEntry) -> None:
        """Set the unique ID."""
        super().__init__(entry)
        self._attr_unique_id = f"{self._device.address}_{self._attr_translation_key}"

    async def async_added_to_hass(self) -> None:
        """Restore the last value."""
        await super().async_added_to_hass()
        if (last := await self.async_get_last_number_data()) and (
            last.native_value is not None
        ):
            self._remember(last.native_value)

    def _remember(self, value: float) -> None:
        """Keep the value where the light finds it."""
        raise NotImplementedError


class EffectSpeed(LampNumber):
    """How fast the effects run."""

    _attr_translation_key = "effect_speed"
    _attr_assumed_state = True
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_native_value = DEFAULT_SPEED

    def _remember(self, value: float) -> None:
        self._attr_native_value = self._device.effect_speed = int(value)

    @log_lamp_errors
    async def async_set_native_value(self, value: float) -> None:
        """Send a new speed. Animations of Home Assistant read it themselves."""
        if not self._device.animating:
            await self._device.async_send(
                protocol.speed(self._device.model, int(value))
            )
        self._remember(value)
        self.async_write_ha_state()


class TransitionTime(LampNumber):
    """How long changes take if the action does not say it."""

    _attr_translation_key = "transition"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = MAX_TRANSITION
    _attr_native_step = 0.1
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_native_value = DEFAULT_TRANSITION

    def _remember(self, value: float) -> None:
        # Version 0.2.0 allowed up to 10 seconds, such a value may be restored
        value = min(value, MAX_TRANSITION)
        self._attr_native_value = self._device.transition = value

    async def async_set_native_value(self, value: float) -> None:
        """Use the time from the next change on."""
        self._remember(value)
        self.async_write_ha_state()


class StepRate(LampNumber):
    """How many steps a transition has per second.

    More are smoother, but some lamps and slow connections cannot keep up.
    """

    _attr_translation_key = "step_rate"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 5
    _attr_native_max_value = 40
    _attr_native_step = 1
    _attr_native_value = DEFAULT_STEP_RATE

    def _remember(self, value: float) -> None:
        self._attr_native_value = self._device.step_rate = int(value)

    async def async_set_native_value(self, value: float) -> None:
        """Use the steps from the next change on."""
        self._remember(value)
        self.async_write_ha_state()
