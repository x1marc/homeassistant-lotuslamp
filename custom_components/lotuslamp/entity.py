"""Base entity for LotusLamp X."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import wraps
import logging
from typing import Any, Concatenate

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity

from . import LotusLampConfigEntry
from .device import LampError

_LOGGER = logging.getLogger(__name__)


def log_lamp_errors[EntityT: LotusLampEntity, **P](
    action: Callable[Concatenate[EntityT, P], Awaitable[None]],
) -> Callable[Concatenate[EntityT, P], Awaitable[Any]]:
    """Log when the lamp cannot be reached, and show it only if the user wants that."""

    @wraps(action)
    async def wrapper(self: EntityT, *args: P.args, **kwargs: P.kwargs) -> None:
        try:
            await action(self, *args, **kwargs)
        except LampError as err:
            _LOGGER.warning("%s", err)
            if self._device.show_errors:
                raise

    return wrapper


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
