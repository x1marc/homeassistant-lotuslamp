"""Tests of discovery and setup."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from bleak.exc import BleakError
from habluetooth import BluetoothServiceInfoBleak
import pytest

from homeassistant.components.bluetooth.match import IntegrationMatcher
from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.loader import async_get_integration

from .conftest import ADDRESS, NAME

from custom_components.lotuslamp.const import DOMAIN


def _info(name=NAME, address=ADDRESS, connectable=False) -> BluetoothServiceInfoBleak:
    return BluetoothServiceInfoBleak(
        name=name,
        address=address,
        rssi=-70,
        manufacturer_data={},
        service_data={},
        service_uuids=[],
        source="shelly",
        device=SimpleNamespace(address=address, name=name),
        advertisement=None,
        connectable=connectable,
        time=0,
        tx_power=None,
    )


async def _discover(hass, info):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=info
    )


@pytest.mark.parametrize("connectable", [True, False])
@pytest.mark.parametrize(
    "name", [NAME, "ELK-*BLEDOM 1", "ELK~BLEDOM", "MELK-OA10 1", "LED LIGHT STRIP"]
)
async def test_manifest_matches(hass, name, connectable) -> None:
    """Home Assistant starts the flow even if only a Shelly sees the lamp."""
    integration = await async_get_integration(hass, DOMAIN)
    matcher = IntegrationMatcher(
        [{"domain": DOMAIN, **entry} for entry in integration.manifest["bluetooth"]]
    )
    matcher.async_setup()
    assert matcher.match_domains(_info(name, connectable=connectable)) == {DOMAIN}


async def test_discovery(hass, lamp) -> None:
    """A found lamp only needs a confirmation."""
    result = await _discover(hass, _info())
    assert result["step_id"] == "bluetooth_confirm"
    flow = hass.config_entries.flow.async_progress()[0]
    assert flow["context"]["title_placeholders"] == {"name": "ELK-BLEDOM 7F (1234)"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == "create_entry"
    assert result["title"] == "ELK-BLEDOM 7F (1234)"
    assert result["data"] == {"address": ADDRESS, "name": NAME}
    assert result["result"].unique_id == ADDRESS
    assert lamp.commands == []  # adding a lamp must not switch it


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"can_connect": False}, "no_connection_path"),
        ({"present": False}, "not_in_range"),
        ({"connect_error": BleakError("x")}, "cannot_connect"),
        ({"connect_error": BleakError("x"), "rssi": -87}, "weak_signal"),
    ],
)
async def test_error_and_recovery(hass, lamp, change, error) -> None:
    """The form explains the problem and works once it is solved."""
    before = {name: getattr(lamp, name) for name in change}
    for name, value in change.items():
        setattr(lamp, name, value)
    result = await _discover(hass, _info())
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["errors"] == {"base": error}
    for name, value in before.items():
        setattr(lamp, name, value)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == "create_entry"


async def test_discovery_refused(hass, lamp, entry) -> None:
    """Known lamps and other devices are not offered."""
    assert (await _discover(hass, _info()))["reason"] == "already_configured"
    other = _info("ELK-LAMPL", "BE:00:00:00:00:01")
    assert (await _discover(hass, other))["reason"] == "not_supported"


async def test_user(hass, lamp) -> None:
    """The user can pick a lamp, other devices are not listed."""
    infos = [_info(), _info("TV", "00:00:00:00:00:02")]
    with patch(
        "custom_components.lotuslamp.config_flow.bluetooth.async_discovered_service_info",
        return_value=infos,
    ) as found:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert found.call_args.kwargs == {"connectable": False}
        assert list(result["data_schema"].schema["address"].container) == [ADDRESS]
        lamp.can_connect = False
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"address": ADDRESS}
        )
        assert result["errors"] == {"base": "no_connection_path"}
        lamp.can_connect = True
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"address": ADDRESS}
        )
    assert result["type"] == "create_entry"


async def test_user_nothing_found(hass, lamp) -> None:
    """Without lamps there is nothing to pick."""
    with patch(
        "custom_components.lotuslamp.config_flow.bluetooth.async_discovered_service_info",
        return_value=[],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
    assert result["reason"] == "no_devices_found"


def test_translations() -> None:
    """All languages have the same keys."""
    folder = Path(__file__).parent.parent / "custom_components" / DOMAIN

    def keys(node, path=""):
        if not isinstance(node, dict):
            return {path}
        return set().union(*(keys(v, f"{path}.{k}") for k, v in node.items()))

    strings = json.loads((folder / "strings.json").read_text("utf8"))
    for file in (folder / "translations").glob("*.json"):
        assert keys(json.loads(file.read_text("utf8"))) == keys(strings), file.name
