"""Tests of the effects that Home Assistant plays."""

import asyncio
from itertools import islice
import json
from pathlib import Path

from bleak.exc import BleakError
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache,
)

from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError

from .conftest import ADDRESS, NAME
from .test_light import LIGHT, OFF, ON, SPEED, _call

from custom_components.lotuslamp import animations, effects
from custom_components.lotuslamp.animations import ANIMATIONS, Step, frames

COLOR = "7e 07 05 03"


async def _wait_for_colors(lamp, count: int) -> None:
    """Wait until an animation has sent some colours."""
    async with asyncio.timeout(10):
        while sum(f.startswith(bytes.fromhex(COLOR)) for f in lamp.received) < count:  # noqa: ASYNC110
            await asyncio.sleep(0.01)


async def _assert_quiet(lamp) -> None:
    """Check that nothing is sent any more."""
    lamp.received.clear()
    await asyncio.sleep(0.5)
    assert lamp.received == []


@pytest.mark.parametrize("name", ANIMATIONS)
@pytest.mark.parametrize("speed", [0, 50, 100])
def test_colors_are_valid(name, speed) -> None:
    """Every animation has valid colours and never floods the lamp."""
    played = list(
        islice(frames(ANIMATIONS[name], (255, 80, 0), 0.2, lambda: speed), 4000)
    )
    assert len(played) > 100
    for color, wait in played:
        assert all(isinstance(value, int) and 0 <= value <= 255 for value in color)
        assert 0 < wait <= 1
    assert len({color for color, _ in played}) > 1


@pytest.mark.parametrize(("speed", "seconds"), [(0, 40), (50, 10), (100, 2.5)])
def test_speed(speed, seconds) -> None:
    """The speed changes fades and pauses alike."""
    steps = [Step((255, 0, 0), 5, 5)]
    total = sum(
        w for _, w in frames(lambda b: iter(steps), (0, 0, 0), 0.05, lambda: speed)
    )
    assert total == pytest.approx(seconds, rel=0.05)


@pytest.mark.parametrize("name", ["sunrise", "sunset"])
def test_sun_ends(name) -> None:
    """Sunrise and sunset take ten minutes and end."""
    total = sum(w for _, w in frames(ANIMATIONS[name], (0, 0, 0), 0.2, lambda: 50))
    assert total == pytest.approx(600, rel=0.02)


async def test_play_and_stop(hass, lamp, entry) -> None:
    """An animation runs until something else is wanted."""
    await _call(hass, "turn_on", effect="party")
    assert hass.states.get(LIGHT).attributes["effect"] == "party"
    await _wait_for_colors(lamp, 2)

    # Brightness and speed do not stop it, the speed is not sent
    lamp.received.clear()
    await _call(hass, "turn_on", brightness=128)
    await _call(hass, "set_value", "number", SPEED, value=100)
    await _wait_for_colors(lamp, 2)
    commands = lamp.commands
    assert "7e 04 01 32 00 ff 02 01 ef" in commands
    assert not any(c.startswith("7e 07 02") for c in commands)
    assert hass.states.get(LIGHT).attributes["effect"] == "party"

    await _call(hass, "turn_on", rgb_color=[1, 2, 3])
    assert lamp.commands[-1] == f"{COLOR} 01 02 03 10 ef"
    assert hass.states.get(LIGHT).attributes["effect"] == "off"
    await _assert_quiet(lamp)


async def test_off_and_on(hass, lamp, entry) -> None:
    """No colour follows the switch off, and the animation comes back."""
    await _call(hass, "turn_on", effect="police")
    await _wait_for_colors(lamp, 1)
    await _call(hass, "turn_off")
    assert lamp.commands[-1] == OFF
    await _assert_quiet(lamp)
    await _call(hass, "turn_on")
    await _wait_for_colors(lamp, 2)
    assert lamp.commands[0] == ON


async def test_change_effect(hass, lamp, entry) -> None:
    """Another effect replaces the animation."""
    await _call(hass, "turn_on", effect="party")
    await _call(hass, "turn_on", effect="television")
    await _wait_for_colors(lamp, 1)
    await _call(hass, "turn_on", effect="red_strobe_flash")
    await _assert_quiet(lamp)


@pytest.mark.parametrize("service", ["turn_off", "turn_on"])
async def test_failed_command(hass, lamp, entry, service) -> None:
    """The animation goes on if the command that should end it fails."""
    await _call(hass, "turn_on", effect="party")
    await _wait_for_colors(lamp, 1)
    lamp.failing_writes = 2
    lamp.connect_error = BleakError("gone")
    lamp.is_connected = False
    data = {"rgb_color": [1, 2, 3]} if service == "turn_on" else {}
    with pytest.raises(HomeAssistantError):
        await _call(hass, service, **data)
    assert hass.states.get(LIGHT).attributes["effect"] == "party"
    assert entry.runtime_data.animating


async def test_connection_comes_back(hass, lamp, entry, monkeypatch) -> None:
    """An interruption does not end the animation."""
    monkeypatch.setattr("custom_components.lotuslamp.light._ANIMATION_RETRY", 0.01)
    await _call(hass, "turn_on", effect="party")
    await _wait_for_colors(lamp, 1)
    lamp.connect_error = BleakError("gone")
    lamp.is_connected = False
    await asyncio.sleep(0.5)
    lamp.received.clear()
    lamp.connect_error = None
    await _wait_for_colors(lamp, 2)


async def test_unload(hass, lamp, entry) -> None:
    """Unloading ends the animation and frees the connection."""
    await _call(hass, "turn_on", effect="party")
    await _wait_for_colors(lamp, 1)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not lamp.is_connected
    await _assert_quiet(lamp)


async def test_restart(hass, lamp) -> None:
    """The animation goes on after a restart of Home Assistant."""
    attributes = {"color_mode": "rgb", "rgb_color": [9, 8, 7], "effect": "party"}
    mock_restore_cache(hass, [State(LIGHT, "on", attributes)])
    config_entry = MockConfigEntry(
        domain="lotuslamp",
        title="Lamp",
        unique_id=ADDRESS,
        data={"address": ADDRESS, "name": NAME},
    )
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(LIGHT).attributes["effect"] == "party"
    await _wait_for_colors(lamp, 2)


def test_names() -> None:
    """No name is used twice, and every one is translated."""
    groups = [
        animations.ANIMATIONS,
        effects._BASIC,
        effects._BLEDOMB,
    ]
    names = [name for group in groups for name in group]
    assert len(names) == len(set(names))
    assert not set(names) & set(effects._ADDRESSABLE)
    folder = Path(animations.__file__).parent
    for file in ("strings.json", "translations/de.json"):
        states = json.loads((folder / file).read_text("utf8"))["entity"]["light"][
            "lamp"
        ]["state_attributes"]["effect"]["state"]
        assert set(states) == {"off", *names}
        assert len(set(states.values())) == len(states)
