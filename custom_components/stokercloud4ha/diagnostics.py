"""Share field availability without account, access tokens or boiler identity."""


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    snapshot = coordinator.data
    return {
        "update_ok": coordinator.last_update_success,
        "controls_enabled": coordinator.enable_controls,
        "session_can_write": coordinator.client.can_write,
        "observed_field_ids": snapshot.field_ids if snapshot else {},
        "received_measurements": sorted(
            key for key, value in snapshot.values.items() if value is not None
        ) if snapshot else [],
    }
