"""Tests of the entities and the connection."""

from datetime import timedelta

from bleak.exc import BleakError
from bleak_retry_connector import BleakOutOfConnectionSlotsError
import pytest
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    mock_restore_cache,
)

from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

LIGHT = "light.lamp"
SPEED = "number.lamp_effect_speed"
ON = "7e 07 04 ff 00 01 02 01 ef"
FULL = "7e 04 01 64 00 ff 02 01 ef"
OFF = "7e 07 04 00 00 00 02 01 ef"


async def _call(hass, service, domain="light", entity=LIGHT, **data):
    await hass.services.async_call(
        domain, service, {"entity_id": entity, **data}, blocking=True
    )


async def test_color_brightness_effect(hass, lamp, entry) -> None:
    """Commands reach the lamp and the state follows."""
    assert hass.states.get(LIGHT).state == "unknown"
    await _call(hass, "turn_on")
    assert lamp.commands == [ON, FULL]
    assert lamp.responses[-1] is False

    await _call(hass, "turn_on", rgb_color=[255, 0, 10], brightness=128)
    assert lamp.commands == [
        ON,
        "7e 04 01 32 00 ff 02 01 ef",
        "7e 07 05 03 ff 00 0a 10 ef",
    ]
    state = hass.states.get(LIGHT)
    assert state.attributes["rgb_color"] == (255, 0, 10)
    assert state.attributes["brightness"] == 128
    assert state.attributes["assumed_state"] is True

    await _call(hass, "turn_on", effect="red_strobe_flash")
    assert lamp.commands == [
        ON,
        "7e 07 03 96 03 ff ff 00 ef",
        "7e 07 02 32 ff ff ff 00 ef",
    ]
    assert hass.states.get(LIGHT).attributes["effect"] == "red_strobe_flash"

    # Only the brightness changes, the effect goes on
    await _call(hass, "turn_on", brightness=1)
    assert lamp.commands == [ON, "7e 04 01 01 00 ff 02 01 ef"]
    assert hass.states.get(LIGHT).attributes["effect"] == "red_strobe_flash"

    # Back to the colour before the effect
    await _call(hass, "turn_on", effect="off")
    assert lamp.commands == [ON, "7e 07 05 03 ff 00 0a 10 ef"]
    assert hass.states.get(LIGHT).attributes["effect"] == "off"

    await _call(hass, "turn_off")
    assert lamp.commands == [OFF]
    assert hass.states.get(LIGHT).state == "off"
    assert lamp.connections == 1


@pytest.mark.parametrize("lamp_name", ["ELK-BULB5"])
async def test_color_temperature(hass, lamp, entry) -> None:
    """Warm is all warm, cold is all cold."""
    await _call(hass, "turn_on", color_temp_kelvin=2700)
    assert lamp.commands == [ON, FULL, "7e 07 05 02 64 00 02 01 ef"]
    await _call(hass, "turn_on", color_temp_kelvin=6500)
    assert lamp.commands == [ON, "7e 07 05 02 00 64 02 01 ef"]
    assert hass.states.get(LIGHT).attributes["color_mode"] == "color_temp"


@pytest.mark.parametrize("lamp_name", ["ELK-BLEDWB"])
async def test_white(hass, lamp, entry) -> None:
    """The white LEDs have their own mode."""
    await _call(hass, "turn_on", white=255)
    assert lamp.commands == [
        ON,
        "7e 04 01 64 00 ff 02 01 ef",
        "7e 07 05 01 64 ff 02 01 ef",
    ]
    assert hass.states.get(LIGHT).attributes["color_mode"] == "white"


@pytest.mark.parametrize("lamp_name", ["ELK-BTCWB"])
async def test_only_white(hass, lamp, entry) -> None:
    """A lamp without colours has no effects and no speed."""
    await _call(hass, "turn_on", brightness=255)
    assert lamp.commands == [ON, "7e 04 01 64 00 ff 02 01 ef"]
    assert "effect_list" not in hass.states.get(LIGHT).attributes
    assert hass.states.get(SPEED) is None


async def test_speed(hass, lamp, entry) -> None:
    """The speed is sent."""
    await _call(hass, "set_value", "number", SPEED, value=80)
    assert lamp.commands == ["7e 07 02 50 ff ff ff 00 ef"]
    assert float(hass.states.get(SPEED).state) == 80


async def test_speed_of_next_effect(hass, lamp, entry) -> None:
    """An effect starts with the speed that was set before."""
    await _call(hass, "set_value", "number", SPEED, value=80)
    lamp.received.clear()
    await _call(hass, "turn_on", effect="seven_color_cross_fade")
    assert lamp.commands[-1] == "7e 07 02 50 ff ff ff 00 ef"


async def test_disconnects_when_idle(hass, lamp, entry) -> None:
    """The app can use the lamp again after a while."""
    await _call(hass, "turn_on")
    assert lamp.is_connected
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert not lamp.is_connected
    await _call(hass, "turn_off")
    assert lamp.connections == 2


async def test_write_is_repeated(hass, lamp, entry) -> None:
    """A lost connection is set up again and all frames are sent."""
    await _call(hass, "turn_on")
    lamp.received.clear()
    lamp.failing_writes = 1
    await _call(hass, "turn_on", rgb_color=[1, 2, 3])
    assert lamp.connections == 2
    assert lamp.commands == [ON, "7e 07 05 03 01 02 03 10 ef"]


@pytest.mark.parametrize(
    ("change", "key"),
    [
        ({"can_connect": False}, "no_connection_path"),
        ({"present": False}, "not_in_range"),
        ({"connect_error": BleakError("x")}, "cannot_connect"),
        ({"connect_error": TimeoutError()}, "cannot_connect"),
        ({"connect_error": BleakError("x"), "rssi": -87}, "weak_signal"),
        ({"failing_writes": 99, "rssi": -80}, "weak_signal"),
        ({"connect_error": BleakError("x"), "rssi": -79}, "cannot_connect"),
        # The reception is weak, but not the reason
        ({"has_characteristic": False, "rssi": -87}, "cannot_connect"),
        (
            {"connect_error": BleakOutOfConnectionSlotsError("x"), "rssi": -87},
            "cannot_connect",
        ),
        ({"has_characteristic": False}, "cannot_connect"),
        ({"failing_writes": 99}, "cannot_connect"),
    ],
)
async def test_errors(hass, lamp, entry, change, key) -> None:
    """Errors say what is wrong and leave the state alone."""
    for name, value in change.items():
        setattr(lamp, name, value)
    with pytest.raises(HomeAssistantError) as err:
        await _call(hass, "turn_on")
    assert err.value.translation_key == key
    assert hass.states.get(LIGHT).state == "unknown"
    assert not lamp.is_connected


async def test_availability(hass, lamp, entry) -> None:
    """The lamp is silent while connected, and gone when nothing sees it."""
    await _call(hass, "turn_on")
    lamp.on_gone(None)
    assert hass.states.get(LIGHT).state == "on"
    lamp.is_connected = False
    lamp.on_disconnect(lamp)
    await hass.async_block_till_done()
    assert hass.states.get(LIGHT).state == "unavailable"
    lamp.on_seen(None, None)
    assert hass.states.get(LIGHT).state == "on"


async def test_restore(hass, lamp, request) -> None:
    """The last state survives a restart."""
    mock_restore_cache(
        hass,
        [
            State(
                LIGHT,
                "on",
                {
                    "color_mode": "rgb",
                    "rgb_color": [9, 8, 7],
                    "brightness": 77,
                    "effect": "off",
                },
            )
        ],
    )
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from .conftest import ADDRESS, NAME

    config_entry = MockConfigEntry(
        domain="lotuslamp",
        title="Lamp",
        unique_id=ADDRESS,
        data={"address": ADDRESS, "name": NAME},
    )
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(LIGHT)
    assert state.state == "on"
    assert state.attributes["rgb_color"] == (9, 8, 7)
    assert state.attributes["brightness"] == 77


async def test_unload(hass, lamp, entry) -> None:
    """Unloading frees the connection."""
    await _call(hass, "turn_on")
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not lamp.is_connected
    assert lamp.on_seen is None
    assert lamp.on_gone is None
