"""MITO LIGHT control via Home Assistant Bluetooth."""

import asyncio
import logging
from time import monotonic

from bleak import BleakClient, BleakError
from bleak_retry_connector import establish_connection
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import (
    BaseCoordinatorEntity,
    DataUpdateCoordinator,
)
from homeassistant.util import dt

from .countdown import Countdown
from .protocol import SERVICE, Replies, query

DOMAIN = "mitolight"
PLATFORMS = (
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SWITCH,
    Platform.SELECT,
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
        self.clock = Countdown()
        self.visible = False
        self.monitoring = False
        self.cancel_poll = None
        self.cancel_tick = None
        self.background_read = False

    @property
    def mode(self):
        return self.config_entry.options.get("turn_mode", "automatic")

    @property
    def offset(self):
        return self.config_entry.options.get("turn_seconds", 120)

    def _save(self, **options):
        self.hass.config_entries.async_update_entry(
            self.config_entry, options={**self.config_entry.options, **options}
        )

    def configure(self, **options):
        self._save(**options)
        self._publish(self.data)

    def start(self):
        self.monitoring = True
        self.visible = bluetooth.async_address_present(
            self.hass, self.address, connectable=True
        )
        self.config_entry.async_on_unload(
            bluetooth.async_track_unavailable(
                self.hass, self._lost, self.address, connectable=True
            )
        )
        self.config_entry.async_on_unload(
            bluetooth.async_register_callback(
                self.hass,
                self._seen,
                {"address": self.address, "connectable": True},
                bluetooth.BluetoothScanningMode.PASSIVE,
            )
        )
        self.config_entry.async_on_unload(self.stop)
        self._schedule(1)

    def stop(self):
        self.monitoring = False
        self._cancel()

    def _cancel(self):
        if self.cancel_poll:
            self.cancel_poll()
            self.cancel_poll = None
        if self.cancel_tick:
            self.cancel_tick()
            self.cancel_tick = None

    @callback
    def _seen(self, info, change):
        if self.monitoring and not self.visible:
            self.visible = True
            self.async_update_listeners()
            self._schedule(1)

    @callback
    def _lost(self, info):
        self.visible = False
        self._cancel()
        self.clock = Countdown()
        self._publish(
            {"result": "not_seen", "last_attempt": self.data.get("last_attempt")}
        )

    def _schedule(self, delay):
        if self.cancel_poll:
            self.cancel_poll()
            self.cancel_poll = None
        if delay is not None and self.monitoring and self.visible:
            self.cancel_poll = async_call_later(self.hass, delay, self._poll)

    async def _poll(self, now):
        self.cancel_poll = None
        if self.monitoring and self.visible and not self.lock.locked():
            await self.read_once(background=True)

    @callback
    def _tick(self, now):
        self.cancel_tick = None
        self._publish(self.data)

    def _publish(self, sample):
        if self.cancel_tick:
            self.cancel_tick()
            self.cancel_tick = None
        now = monotonic()
        fired = self.clock.fired
        local = self.clock.render(now, self.mode, self.offset)
        if not fired and self.clock.due:
            self._save(turn_end=self.clock.end.timestamp())
        self.async_set_updated_data({**sample, **local})
        if (
            self.monitoring
            and self.clock.deadline is not None
            and local["remaining"] > 0
        ):
            # Align to panel seconds even after a slow GATT round trip.
            delay = self.clock.deadline - now - local["remaining"] + 1
            self.cancel_tick = async_call_later(self.hass, max(0.01, delay), self._tick)

    async def read_once(self, change=None, *, background=False):
        if self.lock.locked():
            if change is None:
                return
            if change != ("running", False) and not self.background_read:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="busy"
                )
        async with self.lock:
            self.background_read = background
            self._schedule(None)
            started = monotonic()
            if change == ("running", False):
                # Stop the local timer immediately while awaiting confirmation.
                self._cancel()
                self.clock = Countdown()
                self._publish({**self.data, "result": "reading"})
            elif not background:
                self.async_set_updated_data({**self.data, "result": "reading"})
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
                self.background_read = False
                now = monotonic()
                if self.monitoring and not self.visible:
                    replies.values.clear()
                    result = "not_seen"
                if replies.values.get("running") is False:
                    # An idle ML4 can report the preset as its remaining time.
                    replies.values["remaining"] = 0
                self.clock.sync(
                    replies.values,
                    replies.status_at or now,
                    now,
                    dt.utcnow(),
                    self.config_entry.options.get("turn_end"),
                )
                self._publish(
                    {
                        **replies.values,
                        "result": result,
                        "last_attempt": dt.utcnow(),
                        "invalid_frames": replies.errors,
                    }
                )
                delay = (15 if self.data.get("running") else 30) - (now - started)
                if self.data.get("running") and self.clock.deadline:
                    delay = min(delay, self.clock.deadline - now + 1)
                self._schedule(max(1, delay))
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
    entry.runtime_data.start()
    entry.runtime_data.async_update_listeners()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    async with entry.runtime_data.lock:
        return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
