"""MITO LIGHT control via Home Assistant Bluetooth."""

import asyncio
import logging

from bleak import BleakClient, BleakError
from bleak_retry_connector import establish_connection
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import (
    BaseCoordinatorEntity,
    DataUpdateCoordinator,
)
from homeassistant.util import dt

from .protocol import SERVICE, Replies, query

DOMAIN = "mitolight"
PLATFORMS = (
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SWITCH,
)
_LOGGER = logging.getLogger(__name__)


def matches(info):
    return bool(info and info.name.startswith("ML4 ") and SERVICE in info.service_uuids)


class Diagnostic(DataUpdateCoordinator[dict]):
    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry)
        self.address = entry.unique_id
        self.data = {"result": "idle"}
        self.lock = asyncio.Lock()

        self.cancel_check = None

    def cancel_timer(self):
        if self.cancel_check:
            self.cancel_check()
            self.cancel_check = None

    async def _check_end(self, now):
        self.cancel_check = None
        await self.read_once()

    async def read_once(self, change=None):
        if self.lock.locked():
            if change is None:
                return
            if change != ("running", False):
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="busy"
                )
        async with self.lock:
            self.cancel_timer()
            self.async_set_updated_data({"result": "reading"})
            replies = Replies()
            result = "error"
            try:
                async with asyncio.timeout(45):
                    result = await self._read(replies, change)
            except TimeoutError:
                result = "timeout"
            except (BleakError, OSError) as exc:
                _LOGGER.warning("ML4 Bluetooth error (%s)", type(exc).__name__)
                result = "connection_error"
            finally:
                self.async_set_updated_data(
                    {
                        **replies.values,
                        "result": result,
                        "last_attempt": dt.utcnow(),
                        "invalid_frames": replies.errors,
                    }
                )

            if (
                replies.values.get("running")
                and 0 < replies.values.get("remaining", 0) <= 1200
            ):
                self.cancel_check = async_call_later(
                    self.hass, replies.values["remaining"] + 1, self._check_end
                )
            if change is not None and result not in ("ok", "partial"):
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="control_failed",
                    translation_placeholders={"reason": result},
                )

    async def _read(self, replies, change):
        info = bluetooth.async_last_service_info(
            self.hass, self.address, connectable=True
        )
        if not matches(info):
            return "not_seen"
        client = await establish_connection(
            BleakClient, info.device, info.name, max_attempts=1
        )
        try:
            return await query(
                client, replies, self.config_entry.data["password"], change=change
            )
        finally:
            try:
                async with asyncio.timeout(5):
                    await client.disconnect()
            except (TimeoutError, BleakError, OSError):
                _LOGGER.warning("ML4 disconnect could not be confirmed")


class MitoEntity(BaseCoordinatorEntity[Diagnostic]):
    _attr_has_entity_name = True

    async def async_update(self):
        """Use explicit requests instead of platform polling."""

    def __init__(self, entry, key):
        super().__init__(entry.runtime_data)
        self.key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            name=entry.title,
            manufacturer="MITO LIGHT",
            model="ML4",
        )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    entry.runtime_data = Diagnostic(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    async with entry.runtime_data.lock:
        entry.runtime_data.cancel_timer()
        return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
