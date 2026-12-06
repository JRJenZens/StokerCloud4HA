from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.exceptions import HomeAssistantError

from .entity import StokerCloudEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    if coordinator.enable_controls:
        async_add_entities([
            Setting(coordinator, "set_target", "target", "boiler.temp", "°C", 30, 90),
            Setting(coordinator, "set_hopper", "hopper", "hopper.content", "kg", 0, 5000),
        ])


class Setting(StokerCloudEntity, NumberEntity):
    _attr_mode = NumberMode.BOX
    _attr_native_step = 1

    def __init__(self, coordinator, key, read_key, command, unit, low, high):
        super().__init__(coordinator, key)
        self.read_key = read_key
        self.command = command
        self._attr_native_unit_of_measurement = unit
        self._attr_native_min_value = low
        self._attr_native_max_value = high

    @property
    def reading(self):
        return self.coordinator.data.values.get(self.read_key)

    @property
    def available(self):
        return super().available and self.coordinator.client.can_write

    @property
    def native_value(self):
        return self.reading

    async def async_set_native_value(self, value):
        if not self.native_min_value <= value <= self.native_max_value or int(value) != value:
            raise HomeAssistantError("Værdien ligger uden for det tilladte interval eller trin.")
        await self.coordinator.send_command(self.command, int(value))
        if not self.coordinator.last_update_success or self.native_value != value:
            raise HomeAssistantError("Kommandoen blev sendt. Fyret har endnu ikke bekræftet værdien.")
