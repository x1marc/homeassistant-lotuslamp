"""Diagnostics for LotusLamp X."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

from . import LotusLampConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: LotusLampConfigEntry
) -> dict[str, Any]:
    """Return the model and which receivers see the lamp."""
    device = entry.runtime_data
    model = asdict(device.model)
    model["kind"] = device.model.kind.value
    return {
        "bluetooth_name": device.name,
        "model": model,
        "present": device.present,
        "connected": device.connected,
        "write_properties": device.write_properties,
        "last_transition": device.last_transition,
        "receivers": [
            {
                "can_connect": seen.scanner.connectable,
                "type": type(seen.scanner).__name__,
                "rssi": seen.advertisement.rssi,
            }
            for connectable in (True, False)
            for seen in bluetooth.async_scanner_devices_by_address(
                hass, device.address, connectable=connectable
            )
            if seen.scanner.connectable is connectable
        ],
    }
