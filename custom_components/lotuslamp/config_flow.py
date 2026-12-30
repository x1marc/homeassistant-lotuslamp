"""Config flow for LotusLamp X."""

from __future__ import annotations

from typing import Any

from bluetooth_data_tools import human_readable_name
import voluptuous as vol

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS, CONF_NAME

from .const import DOMAIN
from .device import (
    CannotConnectError,
    LampDevice,
    NoConnectionPathError,
    NotInRangeError,
    WeakSignalError,
)
from .protocol import model_from_name


class LotusLampConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up lamps found over Bluetooth."""

    VERSION = 1

    def __init__(self) -> None:
        """Start without a lamp."""
        self._address = ""
        self._name = ""
        self._found: dict[str, str] = {}

    @property
    def _title(self) -> str:
        """Tell lamps with the same name apart by the end of the address."""
        return human_readable_name(None, self._name, self._address)

    async def _async_try_connect(self) -> str | None:
        """Connect once, return the error key if it fails."""
        model = model_from_name(self._name)
        assert model is not None
        device = LampDevice(self.hass, self._address, self._name, model)
        try:
            await device.async_send()
        except NoConnectionPathError:
            return "no_connection_path"
        except NotInRangeError:
            return "not_in_range"
        except WeakSignalError:
            return "weak_signal"
        except CannotConnectError:
            return "cannot_connect"
        finally:
            await device.async_disconnect()
        return None

    def _create_entry(self) -> ConfigFlowResult:
        return self.async_create_entry(
            title=self._title,
            data={CONF_ADDRESS: self._address, CONF_NAME: self._name},
        )

    async def async_step_bluetooth(
        self, discovery_info: bluetooth.BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a lamp found by Home Assistant."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        if model_from_name(discovery_info.name) is None:
            return self.async_abort(reason="not_supported")
        self._address = discovery_info.address
        self._name = discovery_info.name
        self.context["title_placeholders"] = {"name": self._title}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask before adding a found lamp; it may be the neighbour's."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if (error := await self._async_try_connect()) is None:
                return self._create_entry()
            errors["base"] = error
        else:
            self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": self._title},
            errors=errors,
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick one of the lamps in range."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._address = user_input[CONF_ADDRESS]
            self._name = self._found[self._address]
            await self.async_set_unique_id(self._address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            if (error := await self._async_try_connect()) is None:
                return self._create_entry()
            errors["base"] = error

        configured = self._async_current_ids(include_ignore=False)
        for info in bluetooth.async_discovered_service_info(
            self.hass, connectable=False
        ):
            if info.address not in configured and model_from_name(info.name):
                self._found[info.address] = info.name
        if not self._found:
            return self.async_abort(reason="no_devices_found")

        schema = vol.Schema(
            {
                vol.Required(CONF_ADDRESS): vol.In(
                    {
                        address: human_readable_name(None, name, address)
                        for address, name in self._found.items()
                    }
                )
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )
