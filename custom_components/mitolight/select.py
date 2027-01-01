"""Local turn reminder mode."""

from homeassistant.components.select import SelectEntity

from . import MitoEntity
from .countdown import MODES


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ReminderMode(entry, "turn_mode")])


class ReminderMode(MitoEntity, SelectEntity):
    _attr_icon = "mdi:bell-cog-outline"

    def __init__(self, entry, key):
        super().__init__(entry, key)
        self._attr_options = list(MODES)

    @property
    def current_option(self):
        return self.coordinator.mode

    async def async_select_option(self, option):
        if option not in MODES:
            raise ValueError(option)
        self.coordinator.configure(turn_mode=option)
