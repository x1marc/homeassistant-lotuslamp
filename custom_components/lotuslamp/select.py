"""Channel order of LotusLamp X lamps."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import LotusLampConfigEntry, protocol
from .entity import LotusLampEntity, log_lamp_errors

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LotusLampConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the channel order if the lamp can change it."""
    if entry.runtime_data.model.channel_order:
        async_add_entities([ChannelOrder(entry)])


class ChannelOrder(LotusLampEntity, RestoreEntity, SelectEntity):
    """How the colours are wired. The lamp keeps it, but does not report it."""

    _attr_translation_key = "channel_order"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_assumed_state = True
    _attr_options = ["rgb", "rbg", "grb", "gbr", "brg", "bgr"]

    def __init__(self, entry: LotusLampConfigEntry) -> None:
        """Set the unique ID."""
        super().__init__(entry)
        self._attr_unique_id = f"{self._device.address}_channel_order"

    async def async_added_to_hass(self) -> None:
        """Restore the last choice; it stays unknown until there is one."""
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and last.state in self.options:
            self._attr_current_option = last.state

    @log_lamp_errors
    async def async_select_option(self, option: str) -> None:
        """Send a new order."""
        await self._device.async_send(
            protocol.channel_order(self._device.model, option)
        )
        self._attr_current_option = option
        self.async_write_ha_state()
