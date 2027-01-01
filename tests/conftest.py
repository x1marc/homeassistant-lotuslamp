"""Shared fixtures. No test uses real Bluetooth: a fake lamp answers instead."""

from __future__ import annotations

import asyncio
from collections.abc import Generator
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from bleak.exc import BleakError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.const import CONF_ADDRESS, CONF_NAME

from custom_components.lotuslamp.const import DOMAIN
from custom_components.lotuslamp.protocol import CHARACTERISTIC_UUID

ADDRESS = "BE:00:00:00:12:34"
NAME = "ELK-BLEDOM 7F"


def _scanner(name: str) -> SimpleNamespace:
    """Return a receiver; the real ones also have the address in their name."""
    source = {"near": "AA:00:00:00:00:01", "far": "AA:00:00:00:00:02"}[name]
    return SimpleNamespace(name=f"{name} ({source})", source=source, connectable=True)


class FakeLamp:
    """The Bluetooth layer around a lamp, and everything the lamp received."""

    def __init__(self) -> None:
        """Start with a lamp in range of a receiver that can connect."""
        self.present = True
        self.can_connect = True
        self.rssi = -60
        self.connects_through = "near"
        self.connect_error: Exception | None = None
        self.failing_writes = 0
        self.has_characteristic = True
        self.write_without_response = True
        self.connections = 0
        self.is_connected = False
        self.received: list[bytes] = []
        self.responses: list[bool] = []
        self.cache_cleared = False
        self.on_seen: Any = None
        self.on_gone: Any = None
        self.on_disconnect: Any = None
        self.services = self

    def get_characteristic(self, uuid: str) -> SimpleNamespace | None:
        """Return the command characteristic."""
        assert uuid == CHARACTERISTIC_UUID
        if not self.has_characteristic:
            return None
        kind = "write-without-response" if self.write_without_response else "write"
        return SimpleNamespace(properties=[kind])

    async def write_gatt_char(self, char: Any, data: bytes, response: bool) -> None:
        """Receive a frame."""
        if self.failing_writes:
            self.failing_writes -= 1
            raise BleakError("write failed")
        self.received.append(bytes(data))
        self.responses.append(response)

    async def clear_cache(self) -> None:
        """Forget the services."""
        self.cache_cleared = True

    async def disconnect(self) -> None:
        """Close the connection."""
        self.is_connected = False

    async def connect(
        self, client_class: Any, device: Any, name: str, *args: Any, **kwargs: Any
    ) -> FakeLamp:
        """Stand in for establish_connection."""
        if self.connect_error:
            raise self.connect_error
        self.on_disconnect = args[0]
        self.connections += 1
        self._connected_scanner = _scanner(self.connects_through)
        self.is_connected = True
        return self

    @property
    def commands(self) -> list[str]:
        """Return the frames without the clock, then forget them."""
        frames = [f.hex(" ") for f in self.received if f[2:3] != b"\x83"]
        self.received.clear()
        return frames


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Load integrations from custom_components."""


@pytest.fixture(autouse=True)
def _no_bluetooth_setup(mock_bluetooth_setup: None) -> None:
    """Keep the real Bluetooth stack off."""


@pytest.fixture
def mock_bluetooth_setup(hass: Any) -> None:
    """Pretend that the Bluetooth integrations are set up."""
    hass.config.components.update({"bluetooth", "bluetooth_adapters"})


@pytest.fixture
def lamp() -> Generator[FakeLamp]:
    """Return a fake lamp."""
    fake = FakeLamp()

    def present(hass: Any, address: str, connectable: bool = True) -> bool:
        return fake.present and (fake.can_connect or not connectable)

    def register(hass: Any, cb: Any, matcher: Any, mode: Any) -> Any:
        # Otherwise lamps that only a Shelly sees would be unavailable
        assert matcher["connectable"] is False
        fake.on_seen = cb
        return lambda: setattr(fake, "on_seen", None)

    def track(hass: Any, cb: Any, address: str, connectable: bool = True) -> Any:
        assert connectable is False
        fake.on_gone = cb
        return lambda: setattr(fake, "on_gone", None)

    # Only the pause after each command is left out; everything else keeps its time
    no_pause = SimpleNamespace(Lock=asyncio.Lock, sleep=lambda delay: asyncio.sleep(0))
    base = "custom_components.lotuslamp.device"
    with (
        patch(f"{base}.bluetooth.async_address_present", present),
        patch(
            f"{base}.bluetooth.async_ble_device_from_address",
            lambda hass, address, connectable=True: (
                SimpleNamespace(address=address)
                if present(hass, address, connectable)
                else None
            ),
        ),
        patch(
            f"{base}.bluetooth.async_last_service_info",
            lambda hass, address, connectable=True: (
                SimpleNamespace(rssi=fake.rssi)
                if present(hass, address, connectable)
                else None
            ),
        ),
        patch(
            f"{base}.bluetooth.async_scanner_devices_by_address",
            lambda hass, address, connectable=True: [
                SimpleNamespace(
                    scanner=_scanner(name),
                    advertisement=SimpleNamespace(rssi=rssi),
                )
                for name, rssi in (("far", fake.rssi - 9), ("near", fake.rssi))
                if connectable and present(hass, address, connectable)
            ],
        ),
        patch(f"{base}.bluetooth.async_register_callback", register),
        patch(f"{base}.bluetooth.async_track_unavailable", track),
        patch(f"{base}.establish_connection", fake.connect),
        patch(f"{base}.asyncio", no_pause),
    ):
        yield fake


@pytest.fixture
def lamp_name() -> str:
    """Return the Bluetooth name; tests may override it."""
    return NAME


@pytest.fixture
async def entry(hass: Any, lamp: FakeLamp, lamp_name: str) -> MockConfigEntry:
    """Set up a lamp."""
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Lamp",
        unique_id=ADDRESS,
        data={CONF_ADDRESS: ADDRESS, CONF_NAME: lamp_name},
    )
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    # Transitions have their own tests
    config_entry.runtime_data.transition = 0
    # Most tests want to see what went wrong
    config_entry.runtime_data.show_errors = True
    return config_entry
