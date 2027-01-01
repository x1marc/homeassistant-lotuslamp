"""Connection of LotusLamp X lamps."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LotusLampConfigEntry
from .entity import LotusLampEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LotusLampConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the connection."""
    async_add_entities([Connection(entry)])


class Connection(LotusLampEntity, BinarySensorEntity):
    """Whether Home Assistant holds a connection right now.

    That is only the case while something is sent and shortly after.
    """

    _attr_translation_key = "connection"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: LotusLampConfigEntry) -> None:
        """Set the unique ID."""
        super().__init__(entry)
        self._attr_unique_id = f"{self._device.address}_connection"

    @property
    def is_on(self) -> bool:
        """Return whether the lamp is connected."""
        return self._device.connected
