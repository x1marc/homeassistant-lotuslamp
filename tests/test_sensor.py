"""Tests for the reception sensors."""

from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from homeassistant.util import dt as dt_util

from .test_light import _call

SIGNAL = "sensor.lamp_signal_strength"
RECEPTION = "sensor.lamp_reception"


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
