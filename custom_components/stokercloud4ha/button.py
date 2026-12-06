from time import monotonic

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.components.button import ButtonEntity

from .const import DOMAIN
from .entity import StokerCloudEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    if coordinator.enable_controls:
        async_add_entities([
            BoilerCommand(coordinator, "start"),
            BoilerCommand(coordinator, "stop"),
            AlarmReset(coordinator, "reset_alarm"),
        ])


class BoilerCommand(StokerCloudEntity, ButtonEntity):
    @property
    def available(self):
        return self.coordinator.last_update_success and self.coordinator.client.can_write

    async def async_press(self):
        await self.coordinator.send_command(f"misc.{self._key}", 1)


class AlarmReset(BoilerCommand):
    """Require a second deliberate press from the same user for this alarm."""

    def __init__(self, coordinator, key):
        super().__init__(coordinator, key)
        self._confirmation = None
        self._first_press_time = 0.0
        self._first_context_id = None
        self._sending = False

    @property
    def available(self):
        return super().available and self.coordinator.data.values.get("alarm") is True

    @callback
    def _handle_coordinator_update(self):
        if not self.available or (
            self._confirmation is not None
            and self._confirmation[1] != self.coordinator.data.values.get("state_code")
        ):
            self._confirmation = None
        super()._handle_coordinator_update()

    async def async_press(self):
        context = self._context
        if not context or not context.user_id or context.parent_id:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="manual_reset")
        if not self.available or self._sending:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="reset_unavailable")

        state_code = self.coordinator.data.values.get("state_code")
        confirmation = (context.user_id, state_code)
        now = monotonic()
        elapsed = now - self._first_press_time
        if self._confirmation != confirmation or elapsed > 30:
            self._confirmation = confirmation
            self._first_press_time = now
            self._first_context_id = context.id
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="confirm_reset")
        if elapsed < 2 or context.id == self._first_context_id:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="confirm_reset")

        self._confirmation = None
        self._sending = True
        try:
            await self.coordinator.send_command("misc.reset_alarm", 1, alarm_state=state_code)
            if (not self.coordinator.last_update_success
                    or self.coordinator.data.values.get("alarm") is not False):
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="reset_pending")
        finally:
            self._sending = False
