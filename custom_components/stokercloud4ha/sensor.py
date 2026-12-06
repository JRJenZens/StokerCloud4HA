from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.helpers import entity_registry as er

from .const import CONF_DHW, CONF_FLOW, CONF_RETURN, CONF_STATE_CODE, DOMAIN
from .entity import StokerCloudEntity, discover_readings

TEMPERATURE = ("°C", SensorDeviceClass.TEMPERATURE)
TYPES = {
    "boiler": TEMPERATURE, "target": TEMPERATURE, "flue": TEMPERATURE,
    "shaft": TEMPERATURE, "return_temp": TEMPERATURE, "outside": TEMPERATURE,
    "dhw": TEMPERATURE, "dhw_target": TEMPERATURE,
    "power": ("kW", SensorDeviceClass.POWER), "load": ("%", None),
    "light": ("lx", SensorDeviceClass.ILLUMINANCE),
    "oxygen": ("%", None), "oxygen_target": ("%", None), "flow": ("L/h", None),
    "hopper": ("kg", SensorDeviceClass.WEIGHT), "auger": ("g/6 min", None),
    "consumption_day": ("kg", SensorDeviceClass.WEIGHT),
    "consumption_total": ("kg", SensorDeviceClass.WEIGHT),
    "consumption_area": ("kg/m²", None), "state_code": (None, None),
}


async def async_setup_entry(hass, entry, async_add_entities):
    has_tank = entry.options.get(CONF_DHW, True)
    optional_sensors = {
        "dhw": has_tank,
        "dhw_target": has_tank,
        "flow": entry.options.get(CONF_FLOW, True),
        "return_temp": entry.options.get(CONF_RETURN, True),
        "state_code": entry.options.get(CONF_STATE_CODE, False),
    }
    registry = er.async_get(hass)
    for key, enabled in optional_sensors.items():
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.unique_id}_{key}")
        if entity_id is None:
            continue
        record = registry.async_get(entity_id)
        if not enabled:
            if record.disabled_by is None:
                registry.async_update_entity(entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION)
            # Older HA versions can leave a restored state after the platform unloads.
            state = hass.states.get(entity_id)
            if state is not None and state.attributes.get("restored"):
                hass.states.async_remove(entity_id)
        elif record.disabled_by == er.RegistryEntryDisabler.INTEGRATION:
            registry.async_update_entity(entity_id, disabled_by=None)

    keys = [key for key in TYPES if optional_sensors.get(key, True)]
    discover_readings(entry, keys, Measurement, async_add_entities)
    async_add_entities([AccessSensor(entry.runtime_data, "access")])


class Measurement(StokerCloudEntity, SensorEntity):
    def __init__(self, coordinator, key):
        super().__init__(coordinator, key)
        self._attr_native_unit_of_measurement, self._attr_device_class = TYPES[key]
        if key == "consumption_total":
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        elif key == "state_code":
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        else:
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        return self.reading


class AccessSensor(StokerCloudEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["read_only", "write", "unknown"]

    @property
    def available(self):
        return self.coordinator.last_update_success

    @property
    def native_value(self):
        if self.coordinator.client.can_write:
            return "write"
        if self.coordinator.client.scope == "readonly":
            return "read_only"
        return "unknown"
