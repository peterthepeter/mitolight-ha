from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)

from . import MitoEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [
            Running(entry, "running"),
            Visible(entry, "visible"),
            TurnDue(entry, "turn_due"),
        ]
    )


class Running(MitoEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    @property
    def is_on(self):
        return self.coordinator.data.get(self.key)


class Visible(MitoEntity, BinarySensorEntity):
    _attr_icon = "mdi:bluetooth"

    @property
    def is_on(self):
        return self.coordinator.visible


class TurnDue(MitoEntity, BinarySensorEntity):
    _attr_icon = "mdi:rotate-3d-variant"

    @property
    def is_on(self):
        return self.coordinator.data.get(self.key, False)
