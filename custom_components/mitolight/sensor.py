from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import PERCENTAGE, UnitOfTime

from . import MitoEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [
            Snapshot(entry, key)
            for key in (
                "result",
                "last_attempt",
                "duration",
                "remaining",
                "red",
                "nir",
                "progress",
                "until_turn",
                "end",
            )
        ]
    )


class Snapshot(MitoEntity, SensorEntity):
    def __init__(self, entry, key):
        super().__init__(entry, key)
        if key == "progress":
            self._attr_native_unit_of_measurement = PERCENTAGE
            self._attr_icon = "mdi:progress-clock"
        elif key in ("red", "nir"):
            self._attr_native_unit_of_measurement = PERCENTAGE
            self._attr_icon = "mdi:brightness-percent"
        elif key in ("duration", "remaining", "until_turn"):
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_native_unit_of_measurement = UnitOfTime.SECONDS
        elif key in ("last_attempt", "end"):
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        else:
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = [
                "idle",
                "reading",
                "ok",
                "partial",
                "auth_timeout",
                "no_data",
                "invalid",
                "not_seen",
                "connection_error",
                "timeout",
                "error",
                "incomplete",
                "unconfirmed",
                "busy_timer",
                "check_settings",
            ]

    @property
    def native_value(self):
        return self.coordinator.data.get(self.key)

    @property
    def extra_state_attributes(self):
        if self.key == "result":
            return {"invalid_frames": self.coordinator.data.get("invalid_frames", 0)}
        return None
