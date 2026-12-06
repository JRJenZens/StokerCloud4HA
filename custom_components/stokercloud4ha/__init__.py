"""StokerCloud4HA for Home Assistant."""

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CloudError, LoginError, StokerCloud
from .const import CONF_SERIAL, CONF_WRITES, DOMAIN
from .readings import OfflineError, Snapshot

PLATFORMS = (Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON, Platform.NUMBER)


def make_client(hass, config):
    return StokerCloud(async_get_clientsession(hass), config[CONF_USERNAME],
                       config.get(CONF_PASSWORD, ""), config[CONF_SERIAL])


class StokerCloudCoordinator(DataUpdateCoordinator[Snapshot]):
    def __init__(self, hass, entry, client):
        super().__init__(hass, logging.getLogger(__name__), name=DOMAIN,
                         update_interval=timedelta(seconds=30), config_entry=entry)
        self.client = client
        self.enable_controls = entry.data.get(CONF_WRITES, False)

    async def _async_update_data(self):
        try:
            return await self.client.read()
        except LoginError as err:
            raise ConfigEntryAuthFailed(str(err)) from None
        except (CloudError, OfflineError) as err:
            raise UpdateFailed(str(err)) from None

    async def send_command(self, field, value, *, alarm_state=None):
        if not self.enable_controls:
            raise HomeAssistantError("Styring er slået fra i integrationen.")
        try:
            await self.client.command(field, value, alarm_state=alarm_state)
        except (CloudError, OfflineError) as err:
            raise HomeAssistantError(str(err)) from None
        # Always publish a real read-back, even when the change is still pending.
        await self.async_refresh()


async def async_setup_entry(hass, entry: ConfigEntry):
    coordinator = StokerCloudCoordinator(hass, entry, make_client(hass, entry.data))
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry: ConfigEntry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
