"""Session switch. Never restore or start a session on setup."""

from homeassistant.components.switch import SwitchEntity

from . import MitoEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Session(entry, "session")])


class Session(MitoEntity, SwitchEntity):
    _attr_icon = "mdi:lightbulb-on-outline"

    @property
    def is_on(self):
        return self.coordinator.data.get("running")

    async def async_turn_on(self, **kwargs):
        await self.coordinator.read_once(("running", True))

    async def async_turn_off(self, **kwargs):
        await self.coordinator.read_once(("running", False))
