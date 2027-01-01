from homeassistant.components import bluetooth
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import callback

from . import MitoEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Running(entry, "running"), Visible(entry, "visible")])


class Running(MitoEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    @property
    def is_on(self):
        return self.coordinator.data.get(self.key)


class Visible(MitoEntity, BinarySensorEntity):
    """Report advertisement presence separately from the last session snapshot."""

    _attr_icon = "mdi:bluetooth"

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        address = self.coordinator.address
        self._attr_is_on = bluetooth.async_address_present(
            self.hass, address, connectable=True
        )
        self.async_on_remove(
            bluetooth.async_track_unavailable(
                self.hass, self._lost, address, connectable=True
            )
        )
        self.async_on_remove(
            bluetooth.async_register_callback(
                self.hass,
                self._seen,
                {"address": address, "connectable": True},
                bluetooth.BluetoothScanningMode.PASSIVE,
            )
        )

    @callback
    def _seen(self, info, change):
        if not self._attr_is_on:
            self._attr_is_on = True
            self.async_write_ha_state()

    @callback
    def _lost(self, info):
        self._attr_is_on = False
        self.async_write_ha_state()
