from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


class StokerCloudEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, key):
        super().__init__(coordinator)
        serial = coordinator.client.serial
        self._key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{serial}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)}, name=f"Blackstar {serial}",
            manufacturer="NBE", serial_number=serial,
        )

    @property
    def reading(self):
        return self.coordinator.data.values.get(self._key)

    @property
    def available(self):
        return super().available and self.reading is not None


def discover_readings(entry, keys, factory, async_add_entities):
    """Add supported readings when first seen; keep IDs stable across refreshes."""
    coordinator = entry.runtime_data
    added = set()

    @callback
    def discover():
        if not coordinator.last_update_success:
            return
        new = [key for key in keys if key not in added and coordinator.data.values.get(key) is not None]
        if new:
            added.update(new)
            async_add_entities([factory(coordinator, key) for key in new])

    entry.async_on_unload(coordinator.async_add_listener(discover))
    discover()
