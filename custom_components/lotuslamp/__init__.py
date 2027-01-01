"""LotusLamp X lamps over Bluetooth."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, CONF_NAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError

from .const import DOMAIN
from .device import LampDevice
from .protocol import model_from_name

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

type LotusLampConfigEntry = ConfigEntry[LampDevice]


async def async_setup_entry(hass: HomeAssistant, entry: LotusLampConfigEntry) -> bool:
    """Set up a lamp. It does not have to be in range for this."""
    name: str = entry.data[CONF_NAME]
    if (model := model_from_name(name)) is None:
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="not_supported",
            translation_placeholders={"name": name},
        )
    device = LampDevice(hass, entry.data[CONF_ADDRESS], name, model)
    entry.runtime_data = device
    entry.async_on_unload(device.async_start())
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LotusLampConfigEntry) -> bool:
    """Unload a lamp and free its connection."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_disconnect()
    return unloaded
