"""How well LotusLamp X lamps are received."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import SIGNAL_STRENGTH_DECIBELS_MILLIWATT, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LotusLampConfigEntry
from .device import WEAK_SIGNAL
from .entity import LotusLampEntity

PARALLEL_UPDATES = 0
# Only reads what Home Assistant has heard anyway, nothing is sent
SCAN_INTERVAL = timedelta(minutes=1)

_VERY_GOOD_SIGNAL = -65
_GOOD_SIGNAL = -75


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LotusLampConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    async_add_entities([SignalStrength(entry), Reception(entry), Receiver(entry)])


class ReceptionSensor(LotusLampEntity, SensorEntity):
    """Something about the best receiver that can also switch the lamp."""

    _attr_should_poll = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: LotusLampConfigEntry) -> None:
        """Set the unique ID."""
        super().__init__(entry)
        self._attr_unique_id = f"{self._device.address}_{self._attr_translation_key}"


class SignalStrength(ReceptionSensor):
    """The signal strength in dBm."""

    _attr_translation_key = "signal_strength"
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT

    @property
    def native_value(self) -> int | None:
        """Return the signal strength."""
        signal = self._device.signal
        return signal.rssi if signal else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return which receiver it is."""
        signal = self._device.signal
        return {"receiver": signal.receiver if signal else None}


class Reception(ReceptionSensor):
    """The signal strength in words."""

    _attr_translation_key = "reception"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["very_good", "good", "borderline", "weak", "unreachable"]

    @property
    def available(self) -> bool:
        """Return True, because a lamp that is gone has its own state."""
        return True

    @property
    def native_value(self) -> str | None:
        """Return the level."""
        if (signal := self._device.signal) is None:
            return None if self._device.connected else "unreachable"
        if signal.rssi >= _VERY_GOOD_SIGNAL:
            return "very_good"
        if signal.rssi >= _GOOD_SIGNAL:
            return "good"
        return "borderline" if signal.rssi > WEAK_SIGNAL else "weak"


class Receiver(ReceptionSensor):
    """The proxy or adapter that is connected, otherwise the best one in range."""

    _attr_translation_key = "receiver"

    @property
    def native_value(self) -> str | None:
        """Return its name."""
        return self._device.receiver
