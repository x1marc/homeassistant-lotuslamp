"""Setting for the error messages of LotusLamp X lamps."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_ON, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import LotusLampConfigEntry
from .entity import LotusLampEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LotusLampConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the switch."""
    async_add_entities([ShowErrors(entry)])


class ShowErrors(LotusLampEntity, RestoreEntity, SwitchEntity):
    """Whether a failed command is shown, or only written to the log."""

    _attr_translation_key = "show_errors"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_is_on = False

    def __init__(self, entry: LotusLampConfigEntry) -> None:
        """Set the unique ID."""
        super().__init__(entry)
        self._attr_unique_id = f"{self._device.address}_show_errors"

    async def async_added_to_hass(self) -> None:
        """Restore the last choice."""
        await super().async_added_to_hass()
        if last := await self.async_get_last_state():
            self._remember(last.state == STATE_ON)

    def _remember(self, on: bool) -> None:
        self._attr_is_on = self._device.show_errors = on

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Show errors."""
        self._remember(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Only log errors."""
        self._remember(False)
        self.async_write_ha_state()
