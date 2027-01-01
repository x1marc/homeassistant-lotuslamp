"""Bluetooth connection to a lamp."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import logging
from typing import Any

from bleak.exc import BleakError
from bleak_retry_connector import (
    BLEAK_RETRY_EXCEPTIONS,
    BleakClientWithServiceCache,
    BleakOutOfConnectionSlotsError,
    establish_connection,
)

from homeassistant.components import bluetooth
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from . import protocol
from .const import DEFAULT_SPEED, DEFAULT_STEP_RATE, DEFAULT_TRANSITION, DOMAIN
from .protocol import CHARACTERISTIC_UUID, Model

_LOGGER = logging.getLogger(__name__)

# The app cannot reach the lamp while Home Assistant holds the connection, and
# a proxy only has a few of them. So it is given up soon after the last command.
IDLE_DISCONNECT_SECONDS = 30
_WRITE_ATTEMPTS = 2
# Below this many dBm, connections often fail although the lamp is still heard
WEAK_SIGNAL = -80


class LampError(HomeAssistantError):
    """The lamp could not be reached."""

    def __init__(self, key: str, name: str, **placeholders: str) -> None:
        """Use a translated message."""
        super().__init__(
            translation_domain=DOMAIN,
            translation_key=key,
            translation_placeholders={"name": name, **placeholders},
        )


class NotInRangeError(LampError):
    """No Bluetooth receiver sees the lamp."""

    def __init__(self, name: str) -> None:
        """Set the message."""
        super().__init__("not_in_range", name)


class NoConnectionPathError(LampError):
    """Only receivers that cannot connect, like Shellys, see the lamp."""

    def __init__(self, name: str) -> None:
        """Set the message."""
        super().__init__("no_connection_path", name)


class CannotConnectError(LampError):
    """The connection failed."""

    def __init__(self, name: str, err: Exception) -> None:
        """Set the message."""
        super().__init__("cannot_connect", name, error=str(err) or type(err).__name__)


class WeakSignalError(LampError):
    """The connection failed, most likely because the lamp is too far away."""

    def __init__(self, name: str, rssi: int) -> None:
        """Set the message."""
        super().__init__("weak_signal", name, rssi=str(rssi))


class _MissingCharacteristicError(BleakError):
    """The lamp was reached, but does not offer what is needed."""

    def __init__(self) -> None:
        """Set the message."""
        super().__init__("Command characteristic is missing")


@dataclass(frozen=True, slots=True)
class Signal:
    """How well a receiver hears the lamp."""

    rssi: int
    receiver: str


class LampDevice:
    """Sends commands to one lamp and tracks whether it is in range."""

    def __init__(
        self, hass: HomeAssistant, address: str, name: str, model: Model
    ) -> None:
        """Remember the lamp; nothing is connected yet."""
        self._hass = hass
        self.address = address
        self.name = name
        self.model = model
        self.present = bluetooth.async_address_present(hass, address, connectable=False)
        # Settings of the number entities that the light uses
        self.effect_speed = DEFAULT_SPEED
        self.transition = DEFAULT_TRANSITION
        self.step_rate = DEFAULT_STEP_RATE
        # Whether failed commands are shown to the user, they are always logged
        self.show_errors = False
        # For the diagnostics
        self.write_properties: list[str] = []
        self.last_transition: dict[str, Any] = {}
        self.animating = False
        self._signal: Signal | None = None
        self._connected_receiver: str | None = None
        self._client: BleakClientWithServiceCache | None = None
        self._lock = asyncio.Lock()
        self._cancel_idle: CALLBACK_TYPE | None = None
        self._listeners: set[CALLBACK_TYPE] = set()

    @property
    def connected(self) -> bool:
        """Return whether a connection is open."""
        return self._client is not None and self._client.is_connected

    @property
    def available(self) -> bool:
        """Return whether the lamp is around; it is silent while connected."""
        return self.present or self.connected

    @property
    def signal(self) -> Signal | None:
        """Return the best receiver that can connect, None if none hears the lamp.

        The lamp is silent while connected, so the last value stays until then.
        """
        if not self.connected:
            best = max(
                bluetooth.async_scanner_devices_by_address(
                    self._hass, self.address, connectable=True
                ),
                key=lambda seen: seen.advertisement.rssi,
                default=None,
            )
            self._signal = best and Signal(
                best.advertisement.rssi, self._receiver_name(best.scanner)
            )
        return self._signal

    @property
    def receiver(self) -> str | None:
        """Return the connected receiver, otherwise the one that would be used."""
        if self.connected and self._connected_receiver:
            return self._connected_receiver
        return self.signal.receiver if self.signal else None

    def _receiver_name(self, scanner: bluetooth.BaseHaScanner) -> str:
        """Return the name that the user knows, such as that of the ESPHome device."""
        registry = dr.async_get(self._hass)
        entry = self._hass.config_entries.async_entry_for_domain_unique_id(
            bluetooth.DOMAIN, scanner.source
        )
        devices = (
            dr.async_entries_for_config_entry(registry, entry.entry_id) if entry else []
        )
        device = devices[0] if devices else None
        if device and device.via_device_id:
            device = registry.async_get(device.via_device_id) or device
        name = (device and (device.name_by_user or device.name)) or scanner.name
        return name.removesuffix(f" ({scanner.source})")

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        """Follow the advertisements of the lamp, also from Shellys."""
        unsubscribe = [
            bluetooth.async_register_callback(
                self._hass,
                self._async_seen,
                bluetooth.BluetoothCallbackMatcher(
                    address=self.address, connectable=False
                ),
                bluetooth.BluetoothScanningMode.PASSIVE,
            ),
            bluetooth.async_track_unavailable(
                self._hass, self._async_gone, self.address, connectable=False
            ),
        ]

        @callback
        def _stop() -> None:
            for remove in unsubscribe:
                remove()

        return _stop

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> Callable[[], None]:
        """Call the listener when the availability may have changed."""
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def _async_notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    @callback
    def _async_seen(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        if not self.present:
            self.present = True
            self._async_notify()

    @callback
    def _async_gone(self, service_info: bluetooth.BluetoothServiceInfoBleak) -> None:
        self.present = False
        self._async_notify()

    async def async_send(self, *frames: bytes, stream: bool = False) -> None:
        """Send frames in order, connecting first if needed.

        A stream has short pauses, for frames that are soon followed by others.
        """
        pause = self.model.stream_pause if stream else self.model.settle_time
        async with self._lock:
            self._async_stop_idle_timer()
            try:
                for attempt in range(1, _WRITE_ATTEMPTS + 1):
                    client = await self._async_connect()
                    try:
                        for frame in frames:
                            await self._async_write(client, frame, pause)
                    except (*BLEAK_RETRY_EXCEPTIONS, BleakError) as err:
                        _LOGGER.debug("%s: write failed: %s", self.name, err)
                        await self._async_close()
                        if attempt == _WRITE_ATTEMPTS:
                            raise self._connection_error(err) from err
                    else:
                        return
            finally:
                if self.connected:
                    self._cancel_idle = async_call_later(
                        self._hass, IDLE_DISCONNECT_SECONDS, self._async_idle
                    )

    def _connection_error(self, err: Exception) -> LampError:
        """Blame the reception only if it is weak and nothing else explains the error."""
        if not isinstance(
            err, (BleakOutOfConnectionSlotsError, _MissingCharacteristicError)
        ):
            seen = bluetooth.async_last_service_info(
                self._hass, self.address, connectable=True
            )
            if seen is not None and seen.rssi <= WEAK_SIGNAL:
                return WeakSignalError(self.name, seen.rssi)
        return CannotConnectError(self.name, err)

    async def _async_write(
        self, client: BleakClientWithServiceCache, frame: bytes, pause: float
    ) -> None:
        characteristic = client.services.get_characteristic(CHARACTERISTIC_UUID)
        if characteristic is None:
            raise _MissingCharacteristicError
        _LOGGER.debug("%s: sending %s", self.name, frame.hex(" "))
        await client.write_gatt_char(
            characteristic,
            frame,
            response="write-without-response" not in characteristic.properties,
        )
        await asyncio.sleep(pause)

    async def _async_connect(self) -> BleakClientWithServiceCache:
        if self._client is not None and self._client.is_connected:
            return self._client

        ble_device = bluetooth.async_ble_device_from_address(
            self._hass, self.address, connectable=True
        )
        if ble_device is None:
            if bluetooth.async_address_present(
                self._hass, self.address, connectable=False
            ):
                raise NoConnectionPathError(self.name)
            raise NotInRangeError(self.name)

        client: BleakClientWithServiceCache | None = None
        try:
            client = await establish_connection(
                BleakClientWithServiceCache,
                ble_device,
                self.name,
                self._on_disconnect,
                ble_device_callback=lambda: (
                    bluetooth.async_ble_device_from_address(
                        self._hass, self.address, connectable=True
                    )
                    or ble_device
                ),
            )
            characteristic = client.services.get_characteristic(CHARACTERISTIC_UUID)
            if characteristic is None:
                # The cached list may be out of date, read it again next time.
                await client.clear_cache()
                raise _MissingCharacteristicError
            # Home Assistant picks the receiver while connecting
            scanner = getattr(client, "_connected_scanner", None)
            self._connected_receiver = scanner and self._receiver_name(scanner)
            self._client = client
            self._async_notify()
            self.write_properties = list(characteristic.properties)
            # The app does this too; some lamps ignore commands before it.
            now = dt_util.now()
            await self._async_write(
                client,
                protocol.clock(
                    self.model, now.hour, now.minute, now.second, now.isoweekday() % 7
                ),
                self.model.settle_time,
            )
        except (*BLEAK_RETRY_EXCEPTIONS, BleakError) as err:
            _LOGGER.debug("%s: connection failed: %s", self.name, err)
            self._client = client
            await self._async_close()
            raise self._connection_error(err) from err
        return client

    def _on_disconnect(self, client: BleakClientWithServiceCache) -> None:
        self._hass.loop.call_soon_threadsafe(self._async_notify)

    async def _async_idle(self, now: datetime) -> None:
        self._cancel_idle = None
        await self.async_disconnect()

    @callback
    def _async_stop_idle_timer(self) -> None:
        if self._cancel_idle is not None:
            self._cancel_idle()
            self._cancel_idle = None

    async def _async_close(self) -> None:
        client, self._client = self._client, None
        if client is None:
            return
        try:
            await client.disconnect()
        except (*BLEAK_RETRY_EXCEPTIONS, BleakError) as err:
            _LOGGER.debug("%s: disconnect failed: %s", self.name, err)
        self._async_notify()

    async def async_disconnect(self) -> None:
        """Close the connection."""
        async with self._lock:
            self._async_stop_idle_timer()
            await self._async_close()
