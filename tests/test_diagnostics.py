"""Test of the diagnostics."""

from types import SimpleNamespace
from unittest.mock import patch

from .conftest import ADDRESS

from custom_components.lotuslamp.diagnostics import async_get_config_entry_diagnostics


async def test_diagnostics(hass, lamp, entry) -> None:
    """The receivers are listed once and the address stays private."""

    def scanners(hass, address, connectable):
        shelly = SimpleNamespace(
            scanner=SimpleNamespace(connectable=False),
            advertisement=SimpleNamespace(rssi=-74),
        )
        return [] if connectable else [shelly]

    with patch(
        "custom_components.lotuslamp.diagnostics.bluetooth.async_scanner_devices_by_address",
        scanners,
    ):
        data = await async_get_config_entry_diagnostics(hass, entry)
    assert data["model"]["kind"] == "rgb"
    assert [(r["can_connect"], r["rssi"]) for r in data["receivers"]] == [(False, -74)]
    assert ADDRESS not in str(data)
