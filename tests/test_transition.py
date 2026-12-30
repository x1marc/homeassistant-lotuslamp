"""Tests of transitions and the channel order."""

import asyncio
import itertools

from bleak.exc import BleakError
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)

from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError

from .conftest import ADDRESS, NAME
from .test_light import LIGHT, OFF, ON, _call

LEVEL = "7e 04 01"
COLOR = "7e 07 05 03"


async def _wait_until_done(hass, lamp) -> None:
    """Wait until nothing has been sent for a while."""
    count = -1
    async with asyncio.timeout(10):
        while count != len(lamp.received):
            count = len(lamp.received)
            await asyncio.sleep(0.3)
    await hass.async_block_till_done()


def _levels(commands) -> list[int]:
    return [int(c.split()[3], 16) for c in commands if c.startswith(LEVEL)]


def _reds(commands) -> list[int]:
    return [int(c.split()[4], 16) for c in commands if c.startswith(COLOR)]


async def test_on_and_off(hass, lamp, entry) -> None:
    """The lamp starts dark, reaches the brightness and fades out before it is off."""
    await _call(hass, "turn_on", rgb_color=[255, 0, 0], brightness=128, transition=0.5)
    assert hass.states.get(LIGHT).attributes["brightness"] == 128
    await _wait_until_done(hass, lamp)
    commands = lamp.commands
    levels = _levels(commands)
    assert commands[0] == ON
    assert levels == sorted(levels)
    assert (levels[0], levels[-1]) == (1, 50)
    assert len(levels) > 3
    assert _reds(commands) == [255]

    await _call(hass, "turn_off", transition=0.5)
    assert hass.states.get(LIGHT).state == "off"
    await _wait_until_done(hass, lamp)
    commands = lamp.commands
    levels = _levels(commands)
    assert levels == sorted(levels, reverse=True)
    assert levels[-1] == 1
    assert commands[-1] == OFF
    assert commands.count(OFF) == 1

    # Without a transition the brightness comes back at once
    await _call(hass, "turn_on", transition=0)
    assert _levels(lamp.commands) == [50]


async def test_color(hass, lamp, entry) -> None:
    """The colour changes in steps."""
    await _call(hass, "turn_on", rgb_color=[0, 0, 255])
    lamp.received.clear()
    await _call(hass, "turn_on", rgb_color=[200, 0, 0], transition=0.5)
    await _wait_until_done(hass, lamp)
    commands = lamp.commands
    reds = _reds(commands)
    assert reds == sorted(reds)
    assert reds[-1] == 200
    # Fine steps, and the last one is sent twice
    assert len(set(reds)) >= 7
    assert max(b - a for a, b in itertools.pairwise(reds)) < 60
    assert reds[-2] == 200
    assert _levels(commands) == []


async def test_default_time(hass, lamp, entry) -> None:
    """The time of the number entity counts if the action has none."""
    await _call(hass, "set_value", "number", "number.lamp_transition_time", value=0.5)
    assert lamp.commands == []
    await _call(hass, "turn_on")
    await _wait_until_done(hass, lamp)
    assert len(_levels(lamp.commands)) > 3


async def test_on_while_fading_out(hass, lamp, entry) -> None:
    """The lamp turns around where it is and does not switch off."""
    await _call(hass, "turn_on")
    lamp.received.clear()
    await _call(hass, "turn_off", transition=3)
    await asyncio.sleep(0.5)
    before = _levels(lamp.commands)[-1]
    await _call(hass, "turn_on", transition=0.3)
    await _wait_until_done(hass, lamp)
    commands = lamp.commands
    assert OFF not in commands
    assert min(_levels(commands)) >= before - 5
    assert _levels(commands)[-1] == 100
    assert hass.states.get(LIGHT).state == "on"


async def test_off_twice(hass, lamp, entry) -> None:
    """A second switch off does not wait."""
    await _call(hass, "turn_on")
    await _call(hass, "turn_off", transition=5)
    await _call(hass, "turn_off")
    assert lamp.commands[-1] == OFF
    await _wait_until_done(hass, lamp)
    assert lamp.commands == []


async def test_animation_fades(hass, lamp, entry) -> None:
    """Animations fade in and out as well."""
    await _call(hass, "turn_on", effect="party", transition=0.5)
    await asyncio.sleep(1)
    commands = lamp.commands
    assert len(_levels(commands)) > 3
    assert _levels(commands)[-1] == 100
    assert _reds(commands)
    await _call(hass, "turn_off", transition=0.5)
    lamp.received.clear()
    await _wait_until_done(hass, lamp)
    commands = lamp.commands
    assert _reds(commands) == []
    assert commands[-1] == OFF


async def test_off_fails(hass, lamp, entry) -> None:
    """The state says so if the lamp stays on."""
    await _call(hass, "turn_on")
    await _call(hass, "turn_off", transition=0.3)
    lamp.connect_error = BleakError("gone")
    lamp.is_connected = False
    async with asyncio.timeout(5):
        while hass.states.get(LIGHT).state != "on":  # noqa: ASYNC110
            await asyncio.sleep(0.05)
    lamp.connect_error = None
    await _call(hass, "turn_off")
    assert lamp.commands[-1] == OFF


async def test_unload_while_fading_out(hass, lamp, entry) -> None:
    """The lamp is off after unloading."""
    await _call(hass, "turn_on")
    await _call(hass, "turn_off", transition=5)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert lamp.commands[-1] == OFF
    assert not lamp.is_connected


async def test_channel_order(hass, lamp, entry) -> None:
    """The order is sent and remembered."""
    select = "select.lamp_colour_order"
    assert hass.states.get(select).state == "unknown"
    await _call(hass, "select_option", "select", select, option="grb")
    assert lamp.commands == ["7e 07 81 02 01 03 ff 00 ef"]
    assert hass.states.get(select).state == "grb"


@pytest.mark.parametrize("lamp_name", ["ELK-BTCWB"])
async def test_white_lamp(hass, lamp, entry) -> None:
    """White lamps fade too, but have no colour order."""
    assert hass.states.get("select.lamp_colour_order") is None
    await _call(hass, "turn_on", brightness=255, transition=0.5)
    await _wait_until_done(hass, lamp)
    assert len(_levels(lamp.commands)) > 3


@pytest.mark.parametrize(("stored", "expected"), [(10, 1), (0.3, 0.3)])
async def test_time_is_limited(hass, lamp, stored, expected) -> None:
    """One second is the longest, also for a value of an older version."""
    number = "number.lamp_transition_time"
    extra = {
        "native_max_value": 10,
        "native_min_value": 0,
        "native_step": 0.5,
        "native_unit_of_measurement": "s",
        "native_value": stored,
    }
    mock_restore_cache_with_extra_data(hass, [(State(number, str(stored)), extra)])
    entry = MockConfigEntry(
        domain="lotuslamp",
        title="Lamp",
        unique_id=ADDRESS,
        data={"address": ADDRESS, "name": NAME},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(number)
    assert float(state.state) == expected
    assert (state.attributes["max"], state.attributes["step"]) == (1, 0.1)
    assert entry.runtime_data.transition == expected


async def test_shortest_time(hass, lamp, entry) -> None:
    """A tenth of a second still ends at the wanted brightness."""
    await _call(hass, "turn_on", brightness=128, transition=0.1)
    await _wait_until_done(hass, lamp)
    assert _levels(lamp.commands)[-1] == 50
    await _call(hass, "turn_off", transition=0.1)
    await _wait_until_done(hass, lamp)
    assert lamp.commands[-1] == OFF


async def test_drag_over_colors(hass, lamp, entry) -> None:
    """New colours in quick succession go on from the colour that is shown."""
    await _call(hass, "turn_on", rgb_color=[0, 0, 0])
    lamp.received.clear()
    for red in range(20, 201, 20):
        await _call(hass, "turn_on", rgb_color=[red, 0, 0], transition=0.3)
        await asyncio.sleep(0.08)
    await _wait_until_done(hass, lamp)
    reds = _reds(lamp.commands)
    assert reds == sorted(reds)
    assert reds[-1] == 200


async def test_step_rate(hass, lamp, entry) -> None:
    """The number of steps can be set, and the diagnostics show their timing."""
    number = "number.lamp_transition_steps_per_second"
    await _call(hass, "turn_on", rgb_color=[0, 0, 255])
    steps = {}
    for rate in (5, 30):
        await _call(hass, "set_value", "number", number, value=rate)
        await _call(hass, "turn_on", rgb_color=[0, 0, 255])
        await _call(hass, "turn_on", rgb_color=[250, 0, 0], transition=1)
        await _wait_until_done(hass, lamp)
        report = entry.runtime_data.last_transition
        assert report["steps_per_second"] == rate
        assert len(report["sent_at_ms"]) == len(report["took_ms"])
        steps[rate] = len(report["sent_at_ms"])
    assert 4 <= steps[5] <= 6
    assert steps[30] >= 15
    assert entry.runtime_data.write_properties == ["write-without-response"]


async def test_starts_without_a_gap(hass, lamp, entry, monkeypatch) -> None:
    """Only switching on is followed by the long pause."""
    pauses = []

    async def sleep(delay):
        pauses.append(delay)

    monkeypatch.setattr("custom_components.lotuslamp.device.asyncio.sleep", sleep)
    await _call(hass, "turn_on", transition=0.3)
    assert pauses[:3] == [0.1, 0.1, 0.01]  # clock, power, first step
    await _wait_until_done(hass, lamp)
    pauses.clear()
    await _call(hass, "turn_off", transition=0.3)
    assert pauses[0] == 0.01


async def test_reason_of_failure(hass, lamp, entry) -> None:
    """The message says why the connection failed."""
    lamp.connect_error = BleakError("no free slot")
    with pytest.raises(HomeAssistantError) as err:
        await _call(hass, "turn_on")
    assert err.value.translation_placeholders["error"] == "no free slot"


async def test_weak_signal(hass, lamp, entry) -> None:
    """The message contains the strength of the signal."""
    lamp.connect_error = BleakError("gone")
    lamp.rssi = -87
    with pytest.raises(HomeAssistantError) as err:
        await _call(hass, "turn_on")
    assert "-87 dBm" in str(err.value)
