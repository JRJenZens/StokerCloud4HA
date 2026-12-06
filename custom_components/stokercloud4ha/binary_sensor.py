from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

from .entity import StokerCloudEntity, discover_readings


async def async_setup_entry(hass, entry, async_add_entities):
    discover_readings(entry, ("running", "alarm"), BoilerStatus, async_add_entities)


class BoilerStatus(StokerCloudEntity, BinarySensorEntity):
    def __init__(self, coordinator, key):
        super().__init__(coordinator, key)
        self._attr_device_class = (
            BinarySensorDeviceClass.RUNNING if key == "running" else BinarySensorDeviceClass.PROBLEM
        )

    @property
    def is_on(self):
        return self.reading
