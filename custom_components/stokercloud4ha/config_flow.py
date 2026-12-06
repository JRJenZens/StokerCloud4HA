"""Account setup, reconfiguration and reauthentication."""

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.selector import BooleanSelector, TextSelector, TextSelectorConfig, TextSelectorType

from . import make_client
from .api import CloudError, LoginError, WrongController
from .const import CONF_SERIAL, CONF_STATE_CODE, CONF_WRITES, DOMAIN, EQUIPMENT_OPTIONS
from .readings import OfflineError


def sensor_fields(defaults, *, existing):
    return {
        **{vol.Optional(key, default=defaults.get(key, existing)): BooleanSelector()
           for key in EQUIPMENT_OPTIONS},
        vol.Optional(CONF_STATE_CODE, default=defaults.get(CONF_STATE_CODE, False)): BooleanSelector(),
    }


class SensorOptions(config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(data={**self.config_entry.options, **user_input})
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(sensor_fields(self.config_entry.options, existing=True)),
        )


class StokerCloudFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return SensorOptions()

    async def async_step_user(self, user_input=None):
        return await self._form("user", user_input)

    async def async_step_reconfigure(self, user_input=None):
        return await self._form("reconfigure", user_input, self._get_reconfigure_entry())

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._form("reauth_confirm", user_input, self._get_reauth_entry())

    async def _form(self, step, submitted, entry=None):
        defaults = entry.data if entry else {}
        errors = {}
        if submitted is not None:
            data = dict(submitted)
            data.setdefault(CONF_WRITES, False)
            data[CONF_SERIAL] = data[CONF_SERIAL].strip()
            data[CONF_USERNAME] = data[CONF_USERNAME].strip()
            if entry and data[CONF_SERIAL] != entry.unique_id:
                errors[CONF_SERIAL] = "wrong_controller"
            elif not data[CONF_SERIAL].isdigit() or not data[CONF_USERNAME]:
                errors["base"] = "invalid_input"
            else:
                client = make_client(self.hass, data)
                try:
                    await client.read()
                except LoginError:
                    errors["base"] = "invalid_auth"
                except WrongController:
                    errors[CONF_SERIAL] = "wrong_controller"
                except OfflineError:
                    errors["base"] = "offline"
                except CloudError:
                    errors["base"] = "cannot_connect"
                else:
                    if data[CONF_WRITES] and not client.can_write:
                        errors["base"] = "no_write_access"
                    else:
                        await self.async_set_unique_id(data[CONF_SERIAL])
                        if entry:
                            self._abort_if_unique_id_mismatch()
                            return self.async_update_reload_and_abort(entry, data=data)
                        self._abort_if_unique_id_configured()
                        options = {
                            **{key: data.pop(key, False) for key in EQUIPMENT_OPTIONS},
                            CONF_STATE_CODE: data.pop(CONF_STATE_CODE, False),
                        }
                        return self.async_create_entry(
                            title=f"Blackstar {data[CONF_SERIAL]}", data=data, options=options)
            defaults = data
        fields = {
            vol.Required(CONF_SERIAL, default=defaults.get(CONF_SERIAL, "")): str,
            vol.Required(CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")): TextSelector(
                TextSelectorConfig(type=TextSelectorType.TEXT, autocomplete="off")),
            vol.Optional(CONF_PASSWORD): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)),
            vol.Optional(CONF_WRITES, default=False, description={
                "suggested_value": defaults.get(CONF_WRITES, False),
            }): bool,
        }
        if step == "user":
            fields.update(sensor_fields(defaults, existing=False))
        return self.async_show_form(step_id=step, data_schema=vol.Schema(fields), errors=errors)
