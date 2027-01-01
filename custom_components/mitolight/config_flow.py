"""Only offer observed ML4 peripherals. Never connect during discovery."""

import re

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import bluetooth
from homeassistant.const import CONF_ADDRESS, CONF_PASSWORD
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import DOMAIN, matches


class MitoFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_bluetooth(self, discovery_info):
        if not matches(discovery_info):
            return self.async_abort(reason="not_ml4")
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self.context["title_placeholders"] = {"name": discovery_info.name}
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input=None):
        errors = {}
        if user_input is not None:
            code = user_input[CONF_PASSWORD]
            if re.fullmatch(r"[0-9]{6}", code):
                self._abort_if_unique_id_configured()
                address = self.unique_id
                return self.async_create_entry(
                    title=f"MITO LIGHT ML4 {address[-5:]}",
                    data={CONF_ADDRESS: address, CONF_PASSWORD: code},
                )
            errors[CONF_PASSWORD] = "invalid_code"
        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            description_placeholders={"address": self.unique_id},
            errors=errors,
        )

    async def async_step_user(self, user_input=None):
        devices = {
            info.address: f"{info.name} ({info.address})"
            for info in bluetooth.async_discovered_service_info(
                self.hass, connectable=True
            )
            if matches(info) and info.address not in self._async_current_ids()
        }
        if not devices:
            return self.async_abort(reason="no_devices_found")
        if user_input and user_input[CONF_ADDRESS] in devices:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return await self.async_step_confirm()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_ADDRESS): vol.In(devices)}),
        )
