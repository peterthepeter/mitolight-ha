from homeassistant.components.button import ButtonEntity

from . import MitoEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ReadButton(entry, "read")])


class ReadButton(MitoEntity, ButtonEntity):
    _attr_icon = "mdi:bluetooth-connect"

    async def async_press(self):
        await self.coordinator.read_once()
