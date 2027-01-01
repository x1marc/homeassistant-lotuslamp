"""Tests for showing or only logging errors."""

from unittest.mock import patch

from bleak.exc import BleakError
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache,
)

from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError

from .conftest import ADDRESS, NAME
from .test_light import LIGHT, SPEED, _call

SWITCH = "switch.lamp_show_error_messages"
LOGGER = "custom_components.lotuslamp.entity._LOGGER"


@pytest.mark.parametrize(
    ("service", "domain", "entity", "data"),
    [
        ("turn_on", "light", LIGHT, {}),
        ("turn_off", "light", LIGHT, {}),
        ("set_value", "number", SPEED, {"value": 70}),
        ("select_option", "select", "select.lamp_colour_order", {"option": "grb"}),
    ],
)
async def test_show_or_log(hass, lamp, entry, service, domain, entity, data) -> None:
    """Errors are always logged, but only shown if wanted. The state stays."""
    before = hass.states.get(entity).state
    lamp.connect_error = BleakError("gone")

    await _call(hass, "turn_off", "switch", SWITCH)
    with patch(LOGGER) as logger:
        await _call(hass, service, domain, entity, **data)
    logger.warning.assert_called_once()
    assert "gone" in str(logger.warning.call_args.args[1])
    assert hass.states.get(entity).state == before

    await _call(hass, "turn_on", "switch", SWITCH)
    with patch(LOGGER) as logger, pytest.raises(HomeAssistantError):
        await _call(hass, service, domain, entity, **data)
    logger.warning.assert_called_once()
    assert hass.states.get(entity).state == before


@pytest.mark.parametrize(
    ("last", "shown"), [(None, False), ("on", True), ("off", False)]
)
async def test_restore(hass, lamp, last, shown) -> None:
    """Errors are hidden at first, then the last choice counts."""
    if last:
        mock_restore_cache(hass, [State(SWITCH, last)])
    config_entry = MockConfigEntry(
        domain="lotuslamp",
        title="Lamp",
        unique_id=ADDRESS,
        data={CONF_ADDRESS: ADDRESS, CONF_NAME: NAME},
    )
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.runtime_data.show_errors is shown
    assert hass.states.get(SWITCH).state == ("on" if shown else "off")
