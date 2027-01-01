"""Tests for the reception sensors."""

from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .test_light import _call

SIGNAL = "sensor.lamp_signal_strength"
RECEPTION = "sensor.lamp_reception"
RECEIVER = "sensor.lamp_bluetooth_receiver"
CONNECTION = "binary_sensor.lamp_connection"


async def _minute(hass) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("rssi", "level"),
    [
        (-40, "very_good"),
        (-65, "very_good"),
        (-66, "good"),
        (-75, "good"),
        (-76, "borderline"),
        (-79, "borderline"),
        (-80, "weak"),
        (-95, "weak"),
    ],
)
async def test_levels(hass, lamp, entry, rssi, level) -> None:
    """The best receiver counts, in dBm and in words."""
    lamp.rssi = rssi
    await _minute(hass)
    state = hass.states.get(SIGNAL)
    assert state.state == str(rssi)
    assert state.attributes["unit_of_measurement"] == "dBm"
    assert state.attributes["receiver"] == "near"
    assert hass.states.get(RECEPTION).state == level


async def test_only_shelly(hass, lamp, entry) -> None:
    """A receiver that cannot connect does not count."""
    lamp.can_connect = False
    await _minute(hass)
    assert hass.states.get(SIGNAL).state == "unknown"
    assert hass.states.get(RECEPTION).state == "unreachable"


async def test_gone_and_back(hass, lamp, entry) -> None:
    """A lamp without power is unreachable at once, not just unavailable."""
    lamp.present = False
    lamp.on_gone(None)
    assert hass.states.get(SIGNAL).state == "unavailable"
    assert hass.states.get(RECEPTION).state == "unreachable"
    lamp.present = True
    lamp.on_seen(None, None)
    assert hass.states.get(SIGNAL).state == "-60"
    assert hass.states.get(RECEPTION).state == "very_good"


async def test_silent_while_connected(hass, lamp, entry) -> None:
    """A connected lamp cannot be heard, so the last value stays."""
    await _call(hass, "turn_on")
    assert lamp.is_connected
    lamp.present = False
    entry.runtime_data._async_notify()
    assert hass.states.get(SIGNAL).state == "-60"
    assert hass.states.get(RECEPTION).state == "very_good"


async def test_receiver_and_connection(hass, lamp, entry) -> None:
    """The connected receiver is shown, otherwise the best one."""
    assert hass.states.get(RECEIVER).state == "near"
    assert hass.states.get(CONNECTION).state == "off"

    # Home Assistant may pick another one, for example if the best is busy
    lamp.connects_through = "far"
    await _call(hass, "turn_on")
    assert hass.states.get(RECEIVER).state == "far"
    assert hass.states.get(CONNECTION).state == "on"

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert hass.states.get(CONNECTION).state == "off"
    assert hass.states.get(RECEIVER).state == "near"


async def test_lost_connection(hass, lamp, entry) -> None:
    """A connection that breaks is noticed."""
    await _call(hass, "turn_on")
    lamp.is_connected = False
    lamp.on_disconnect(lamp)
    await hass.async_block_till_done()
    assert hass.states.get(CONNECTION).state == "off"


async def test_receiver_name(hass, lamp, entry) -> None:
    """The name of the device behind the receiver is used, as the user changed it."""
    registry = dr.async_get(hass)
    proxy = registry.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("esphome", "x")}, name="ESP"
    )
    receiver = MockConfigEntry(domain="bluetooth", unique_id="AA:00:00:00:00:01")
    receiver.add_to_hass(hass)
    scanner = registry.async_get_or_create(
        config_entry_id=receiver.entry_id,
        connections={(dr.CONNECTION_BLUETOOTH, "AA:00:00:00:00:01")},
        name="ESP (AA:00:00:00:00:01)",
    )
    await _minute(hass)
    assert hass.states.get(RECEIVER).state == "ESP"
    registry.async_update_device(scanner.id, via_device_id=proxy.id)
    registry.async_update_device(proxy.id, name_by_user="Hallway")
    await _minute(hass)
    assert hass.states.get(RECEIVER).state == "Hallway"
    assert hass.states.get(SIGNAL).attributes["receiver"] == "Hallway"
