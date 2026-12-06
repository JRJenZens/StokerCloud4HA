from homeassistant.components.button import ButtonEntity

from .entity import StokerCloudEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    if coordinator.enable_controls:
        async_add_entities([BoilerCommand(coordinator, key) for key in ("start", "stop")])


class BoilerCommand(StokerCloudEntity, ButtonEntity):
    @property
    def available(self):
        return self.coordinator.last_update_success and self.coordinator.client.can_write

    async def async_press(self):
        await self.coordinator.send_command(f"misc.{self._key}", 1)
