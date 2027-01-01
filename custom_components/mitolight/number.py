"""Write one setting and display only the returned value."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.exceptions import ServiceValidationError

from . import MitoEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [Setting(entry, key) for key in ("duration", "red", "nir")]
        + [TurnOffset(entry, "turn_offset")]
    )


class Setting(MitoEntity, NumberEntity):
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, entry, key):
        super().__init__(entry, key)
        timer = key == "duration"
        self._attr_native_unit_of_measurement = (
            UnitOfTime.MINUTES if timer else PERCENTAGE
        )
        self._attr_native_min_value = 1 if timer else 0
        self._attr_native_max_value = 20 if timer else 100
        self._attr_icon = "mdi:timer-outline" if timer else "mdi:brightness-percent"

    @property
    def native_value(self):
        value = self.coordinator.data.get(self.key)
        if value is not None and self.key == "duration":
            return value / 60 if 60 <= value <= 1200 else None
        return value

    async def async_set_native_value(self, value):
        if not (
            self.native_min_value <= value <= self.native_max_value
            and int(value) == value
        ):
            raise ServiceValidationError(
                translation_domain="mitolight", translation_key="invalid_setting"
            )
        await self.coordinator.read_once((self.key, int(value)))


class TurnOffset(MitoEntity, NumberEntity):
    """Stored locally, independent of the panel timer."""

    _attr_native_min_value = 0.5
    _attr_native_max_value = 19.5
    _attr_native_step = 0.5
    _attr_mode = NumberMode.SLIDER
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_icon = "mdi:timer-sand"

    @property
    def native_value(self):
        return self.coordinator.offset / 60

    async def async_set_native_value(self, value):
        if not (0.5 <= value <= 19.5 and (value * 2) % 1 == 0):
            raise ServiceValidationError(
                translation_domain="mitolight", translation_key="invalid_offset"
            )
        self.coordinator.configure(turn_seconds=int(value * 60))
