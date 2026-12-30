"""Base entity for LotusLamp X."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity

from . import LotusLampConfigEntry


class LotusLampEntity(Entity):
    """An entity of a lamp."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: LotusLampConfigEntry) -> None:
        """Attach the entity to the lamp's device."""
        self._device = entry.runtime_data
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, self._device.address)},
            name=entry.title,
            manufacturer="LotusLamp X",
            model=self._device.name.split(" ", 1)[0],
        )

    @property
    def available(self) -> bool:
        """Return whether the lamp is around."""
        return super().available and self._device.available

    async def async_added_to_hass(self) -> None:
        """Follow the availability."""
        await super().async_added_to_hass()
        self.async_on_remove(self._device.async_add_listener(self.async_write_ha_state))
