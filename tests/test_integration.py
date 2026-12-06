"""Public V2 formats, isolated HTTP and Home Assistant regression tests."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aiohttp import ClientSession, web
from aiohttp.test_utils import TestServer
from homeassistant import bootstrap, config_entries, core, loader
from homeassistant.helpers import entity_registry as er

from custom_components.stokercloud4ha import api
from custom_components.stokercloud4ha.readings import decode, OfflineError, SCREEN

SERIAL = "33333"
FIXTURE = {
    "serial": SERIAL, "notconnected": 0,
    "frontdata": [{"id": "boilertemp", "value": "66,2"},
                  {"id": "hoppercontent", "value": "-12.0"}],
    "boilerdata": [{"id": 2, "value": "70"}, {"id": "3", "value": 152},
                   {"id": "7", "value": 35}, {"id": "12", "value": 9.4}],
    "hopperdata": [{"id": "2", "value": 660}, {"id": 3, "value": "2.486"},
                   {"id": 4, "value": 1234}],
    "miscdata": {"running": 1, "alarm": 0, "output": 7.2, "outputpct": "48",
                 "state": {"value": "state_5"}},
}


class ReadingsTest(unittest.TestCase):
    def test_explicit_target_without_frontdata_target(self):
        values = decode(FIXTURE).values
        self.assertEqual((values["boiler"], values["target"], values["flue"]), (66.2, 70, 152))
        self.assertEqual((values["running"], values["alarm"]), (True, False))
        self.assertEqual((values["auger"], values["hopper"]), (660, -12))
        self.assertIn("b1,2,b2,3", SCREEN)

    def test_unavailable_target_does_not_copy_actual(self):
        data = copy.deepcopy(FIXTURE)
        data["boilerdata"][0]["value"] = "N/A"
        self.assertIsNone(decode(data).values["target"])
        data["frontdata"].append({"id": "-wantedboilertemp", "value": "64,5"})
        self.assertEqual(decode(data).values["target"], 64.5)

    def test_sensor_markers_zero_and_missing(self):
        data = copy.deepcopy(FIXTURE)
        data["boilerdata"].extend([{"id": 17, "value": 999.9}, {"id": 10, "value": "NaN"}])
        data["miscdata"].update(running="0", alarm="invalid", output=0, outputpct="inf")
        values = decode(data).values
        self.assertEqual((values["running"], values["power"]), (False, 0))
        for key in ("alarm", "flow", "load", "return_temp"):
            self.assertIsNone(values[key])

    def test_missing_smoke_temperature_is_independent_of_shaft(self):
        data = copy.deepcopy(FIXTURE)
        data["boilerdata"] = [{"id": 3, "value": "-99.0"}, {"id": 7, "value": "36"}]
        data["weatherdata"] = [{"id": 7, "value": "-9.5"}]
        values = decode(data).values
        self.assertIsNone(values["flue"])
        self.assertEqual(values["shaft"], 36)
        self.assertEqual(values["outside"], -9.5)
        data["boilerdata"][0]["value"] = "174"
        self.assertEqual(decode(data).values["flue"], 174)

    def test_offline(self):
        with self.assertRaises(OfflineError):
            decode({"notconnected": "1"})


class HomeAssistantTest(unittest.IsolatedAsyncioTestCase):
    """Run real HA config flows, discovery, polling and writes against a local test server."""

    async def asyncSetUp(self):
        self.payload = copy.deepcopy(FIXTURE)
        self.logins = self.reads = 0
        self.writes = []
        self.reply = {"status": 0}
        self.expired = False
        self.report_change = True
        self.account_scope = "full"

        app = web.Application()
        app.router.add_post("/login.php", self.login)
        app.router.add_get("/login.php", self.login)
        app.router.add_get("/controllerdata2.php", self.read)
        app.router.add_post("/updatevalue.php", self.write)
        self.server = TestServer(app)
        await self.server.start_server()
        self.addAsyncCleanup(self.server.close)
        local_session = ClientSession()
        self.addAsyncCleanup(local_session.close)
        session_patch = patch("custom_components.stokercloud4ha.async_get_clientsession",
                              return_value=local_session)
        session_patch.start()
        self.addCleanup(session_patch.stop)
        self.env = patch.object(api, "BASE", str(self.server.make_url("/")))
        self.env.start()
        self.addCleanup(self.env.stop)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root = Path(__file__).resolve().parents[1]
        (Path(self.folder.name) / "custom_components").symlink_to(root / "custom_components")
        self.hass = core.HomeAssistant(self.folder.name)
        self.hass.config.skip_pip = True
        self.hass.config.time_zone = "Europe/Copenhagen"
        loader.async_setup(self.hass)
        self.hass.config_entries = config_entries.ConfigEntries(self.hass, {})
        await bootstrap.async_load_base_functionality(self.hass)
        self.addAsyncCleanup(self.hass.async_stop, force=True)

    async def login(self, req):
        self.logins += 1
        if req.query.get("password") == "incorrect":
            return web.json_response({"status": 1, "message": "invalid login"})
        return web.json_response({"status": 0, "token": "test-session",
                                  "credentials": self.account_scope if req.query.get("password") else "readonly"})

    async def read(self, req):
        self.reads += 1
        if self.expired:
            self.expired = False
            return web.json_response({"status": 1, "message": "invalid token"})
        if req.query.get("token") != "test-session":
            return web.Response(status=401)
        return web.json_response(self.payload)

    async def write(self, req):
        body = await req.post()
        field = req.query.get("name") or body.get("name")
        self.writes.append((field, body.get("value")))
        if self.reply.get("status") == 0 and self.report_change:
            if field == "boiler.temp":
                self.payload["boilerdata"][0]["value"] = body["value"]
            elif field == "hopper.content":
                self.payload["frontdata"][1]["value"] = body["value"]
            elif field == "misc.reset_alarm":
                self.payload["miscdata"]["alarm"] = 0
            elif field in ("misc.start", "misc.stop"):
                self.payload["miscdata"]["running"] = int(field == "misc.start")
        return web.json_response(self.reply)

    async def setup_flow(self, password="", writes=False, serial=SERIAL, **sensor_options):
        flow = self.hass.config_entries.flow
        result = await flow.async_init("stokercloud4ha", context={"source": "user"})
        self.assertEqual(result["type"], "form")
        return await flow.async_configure(result["flow_id"], {
            "serial": serial, "username": "fixture", "password": password, "enable_controls": writes, **sensor_options,
        })

    async def configured(self, **kw):
        result = await self.setup_flow(**kw)
        self.assertEqual(result["type"], "create_entry", result.get("errors"))
        await self.hass.async_block_till_done()
        entry = result["result"]
        self.assertEqual(entry.state, config_entries.ConfigEntryState.LOADED)
        return entry

    def entity(self, platform, key):
        return er.async_get(self.hass).async_get_entity_id(platform, "stokercloud4ha", f"{SERIAL}_{key}")

    async def test_guest_sensor_discovery_and_expiry(self):
        entry = await self.configured(has_return_probe=True)
        self.assertEqual(self.hass.states.get(self.entity("sensor", "target")).state, "70.0")
        self.assertEqual(self.hass.states.get(self.entity("sensor", "access")).state, "read_only")
        self.assertEqual(self.hass.states.get(self.entity("binary_sensor", "running")).state, "on")
        self.assertIsNone(self.entity("button", "start"))
        self.assertIsNone(self.entity("button", "reset_alarm"))
        self.assertIsNone(self.entity("sensor", "return_temp"))
        self.expired = True
        self.payload["boilerdata"].append({"id": "17", "value": "52.5"})
        logins_before = self.logins
        await entry.runtime_data.async_refresh()
        await self.hass.async_block_till_done()
        self.assertEqual(self.logins, logins_before + 1)
        self.assertEqual(self.hass.states.get(self.entity("sensor", "return_temp")).state, "52.5")
        self.payload["notconnected"] = 1
        await entry.runtime_data.async_refresh()
        self.assertEqual(self.hass.states.get(self.entity("binary_sensor", "running")).state, "unavailable")
        self.assertEqual(self.writes, [])

    async def test_flue_recovers_on_the_same_entity_after_a_reload(self):
        entry = await self.configured()
        entity_id = self.entity("sensor", "flue")
        smoke_probe = next(row for row in self.payload["boilerdata"] if str(row["id"]) == "3")
        self.assertEqual(self.hass.states.get(entity_id).state, "152.0")

        smoke_probe["value"] = -99
        await entry.runtime_data.async_refresh()
        self.assertEqual(self.hass.states.get(entity_id).state, "unavailable")
        await self.hass.config_entries.async_reload(entry.entry_id)
        await self.hass.async_block_till_done()
        self.assertEqual(self.entity("sensor", "flue"), entity_id)

        smoke_probe["value"] = 168
        await entry.runtime_data.async_refresh()
        await self.hass.async_block_till_done()
        self.assertEqual(self.hass.states.get(entity_id).state, "168.0")
        self.assertEqual(self.writes, [])

    async def test_guest_form_accepts_only_visible_required_fields(self):
        import voluptuous as vol

        flow = self.hass.config_entries.flow
        form = await flow.async_init("stokercloud4ha", context={"source": "user"})
        required = {str(k) for k in form["data_schema"].schema if isinstance(k, vol.Required)}
        self.assertEqual(required, {"serial", "username"})
        result = await flow.async_configure(form["flow_id"], {"serial": SERIAL, "username": "fixture"})
        self.assertEqual(result["type"], "create_entry")
        await self.hass.async_block_till_done()
        self.assertFalse(result["result"].runtime_data.enable_controls)
        self.assertIsNone(self.entity("button", "start"))
        self.assertEqual(self.writes, [])

    async def test_setup_checks_credentials_scope_and_identity(self):
        self.assertEqual((await self.setup_flow(password="incorrect"))["errors"]["base"], "invalid_auth")
        self.assertEqual((await self.setup_flow(writes=True))["errors"]["base"], "no_write_access")
        self.assertEqual((await self.setup_flow(serial="11111"))["errors"]["serial"], "wrong_controller")
        self.assertEqual(self.writes, [])

    async def test_owner_control_readback_and_rejection(self):
        from homeassistant.exceptions import HomeAssistantError
        entry = await self.configured(password="test-only", writes=True)
        self.assertEqual(self.hass.states.get(self.entity("sensor", "access")).state, "write")
        self.assertEqual(self.writes, [])
        async def set_target(value):
            await self.hass.services.async_call("number", "set_value", {
                "entity_id": self.entity("number", "set_target"), "value": value}, blocking=True)
        await set_target(71)
        self.assertEqual(self.writes, [("boiler.temp", "71")])
        self.assertEqual(self.hass.states.get(self.entity("number", "set_target")).state, "71.0")
        self.reply = {"status": 3, "message": "denied"}
        with self.assertRaises(HomeAssistantError):
            await set_target(72)
        self.reply = {"status": 0}
        self.report_change = False
        with self.assertRaises(HomeAssistantError):
            await set_target(73)
        self.assertEqual(self.hass.states.get(self.entity("number", "set_target")).state, "71.0")
        self.report_change = True
        await self.hass.services.async_call("button", "press", {
            "entity_id": self.entity("button", "stop")}, blocking=True)
        self.assertEqual(self.hass.states.get(self.entity("binary_sensor", "running")).state, "off")
        count = len(self.writes)
        self.payload["serial"] = "99999"
        with self.assertRaises(HomeAssistantError):
            await set_target(74)
        self.assertEqual(len(self.writes), count)
        await self.hass.config_entries.async_unload(entry.entry_id)

    async def test_sensor_options_do_not_create_absent_equipment(self):
        self.payload["dhwdata"] = [{"id": 1, "value": 55}, {"id": 2, "value": 60}]
        entry = await self.configured()
        for key in ("dhw", "dhw_target", "state_code"):
            self.assertIsNone(self.entity("sensor", key))
        self.assertIsNotNone(self.entity("sensor", "target"))
        self.assertIsNotNone(self.entity("binary_sensor", "alarm"))

        async def change(tank, state_code):
            options = self.hass.config_entries.options
            flow = await options.async_init(entry.entry_id, context={"source": "user"})
            self.assertEqual(flow["type"], "form")
            result = await options.async_configure(flow["flow_id"], {
                "has_dhw_tank": tank, "show_state_code": state_code,
            })
            self.assertEqual(result["type"], "create_entry")
            await self.hass.async_block_till_done()

        await change(True, True)
        registry = er.async_get(self.hass)
        dhw = self.entity("sensor", "dhw")
        target = self.entity("sensor", "dhw_target")
        code = self.entity("sensor", "state_code")
        self.assertEqual(self.hass.states.get(dhw).state, "55.0")
        self.assertEqual(self.hass.states.get(target).state, "60.0")
        self.assertEqual(registry.async_get(code).entity_category.value, "diagnostic")
        self.assertEqual(self.hass.states.get(code).state, "state_5")
        registry.async_update_entity(dhw, disabled_by=er.RegistryEntryDisabler.USER)
        await change(False, False)
        self.assertEqual(registry.async_get(dhw).disabled_by, er.RegistryEntryDisabler.USER)
        for entity_id in (target, code):
            self.assertEqual(registry.async_get(entity_id).disabled_by, er.RegistryEntryDisabler.INTEGRATION)
            self.assertIsNone(self.hass.states.get(entity_id))
        await change(True, False)
        self.assertEqual(self.hass.states.get(target).state, "60.0")
        self.assertEqual(registry.async_get(dhw).disabled_by, er.RegistryEntryDisabler.USER)
        self.assertIsNone(self.hass.states.get(code))

    async def test_optional_flow_and_return_are_independent(self):
        self.payload["boilerdata"].extend([{"id": 10, "value": "0"}, {"id": 17, "value": "51"}])
        self.payload["dhwdata"] = [{"id": 1, "value": "53"}]
        entry = await self.configured(has_flow_meter=True)
        flow_id = self.entity("sensor", "flow")
        self.assertEqual(self.hass.states.get(flow_id).state, "0.0")
        self.assertIsNone(self.entity("sensor", "return_temp"))
        self.assertIsNone(self.entity("sensor", "dhw"))

        manager = self.hass.config_entries.options
        form = await manager.async_init(entry.entry_id, context={"source": "user"})
        await manager.async_configure(form["flow_id"], {
            "has_flow_meter": False, "has_return_probe": True, "has_dhw_tank": True,
        })
        await self.hass.async_block_till_done()
        self.assertIsNone(self.hass.states.get(flow_id))
        self.assertEqual(self.hass.states.get(self.entity("sensor", "return_temp")).state, "51.0")
        self.assertEqual(self.hass.states.get(self.entity("sensor", "dhw")).state, "53.0")

        self.hass.config_entries.async_update_entry(entry, options={"has_dhw_tank": False})
        await self.hass.config_entries.async_reload(entry.entry_id)
        await self.hass.async_block_till_done()
        self.assertEqual(self.hass.states.get(flow_id).state, "0.0")
        self.assertEqual(self.hass.states.get(self.entity("sensor", "return_temp")).state, "51.0")
        self.assertIsNone(self.hass.states.get(self.entity("sensor", "dhw")))
        self.assertEqual(self.writes, [])

    async def test_initial_tank_choice_and_legacy_entries(self):
        self.payload["dhwdata"] = [{"id": 1, "value": 42}]
        entry = await self.configured(has_dhw_tank=True)
        self.assertEqual(self.hass.states.get(self.entity("sensor", "dhw")).state, "42.0")
        self.assertIsNone(self.entity("sensor", "state_code"))
        self.hass.config_entries.async_update_entry(entry, options={})
        await self.hass.config_entries.async_reload(entry.entry_id)
        await self.hass.async_block_till_done()
        self.assertEqual(self.hass.states.get(self.entity("sensor", "dhw")).state, "42.0")
        self.assertEqual(self.writes, [])

    async def test_manual_alarm_reset(self):
        from homeassistant.auth import auth_manager_from_config
        from homeassistant.auth.const import GROUP_ID_ADMIN
        from homeassistant.exceptions import HomeAssistantError

        entry = await self.configured(password="test-only", writes=True)
        self.hass.auth = await auth_manager_from_config(self.hass, [], [])
        owner = await self.hass.auth.async_create_user("Operator", group_ids=[GROUP_ID_ADMIN])
        other = await self.hass.auth.async_create_user("Another operator", group_ids=[GROUP_ID_ADMIN])
        button = self.entity("button", "reset_alarm")
        self.assertEqual(self.hass.states.get(button).state, "unavailable")

        async def press(user=None, parent=None):
            await self.hass.services.async_call(
                "button", "press", {"entity_id": button}, blocking=True,
                context=core.Context(user_id=user.id if user else None, parent_id=parent),
            )

        self.payload["miscdata"]["alarm"] = 1
        await entry.runtime_data.async_refresh()
        self.assertNotEqual(self.hass.states.get(button).state, "unavailable")
        with self.assertRaises(HomeAssistantError) as err:
            await press()
        self.assertEqual(err.exception.translation_key, "manual_reset")
        with self.assertRaises(HomeAssistantError) as err:
            await press(owner, "automation")
        self.assertEqual(err.exception.translation_key, "manual_reset")
        with patch("custom_components.stokercloud4ha.button.monotonic") as clock:
            for now, user in [(10, owner), (11, owner), (14, other), (15, owner), (50, owner)]:
                clock.return_value = now
                with self.assertRaises(HomeAssistantError) as err:
                    await press(user)
                self.assertEqual(err.exception.translation_key, "confirm_reset")
            self.assertEqual(self.writes, [])
            clock.return_value = 55
            await press(owner)
        self.assertEqual(self.writes, [("misc.reset_alarm", "1")])
        self.assertEqual(self.hass.states.get(button).state, "unavailable")
        self.assertEqual(self.hass.states.get(self.entity("binary_sensor", "alarm")).state, "off")

    async def test_alarm_recheck_and_delayed_readback(self):
        from homeassistant.auth import auth_manager_from_config
        from homeassistant.exceptions import HomeAssistantError

        self.payload["miscdata"]["alarm"] = 1
        entry = await self.configured(password="test-only", writes=True)
        self.hass.auth = await auth_manager_from_config(self.hass, [], [])
        owner = await self.hass.auth.async_create_user("Operator")
        button = self.entity("button", "reset_alarm")

        async def press():
            await self.hass.services.async_call(
                "button", "press", {"entity_id": button}, blocking=True,
                context=core.Context(user_id=owner.id),
            )

        with patch("custom_components.stokercloud4ha.button.monotonic") as clock:
            clock.return_value = 100
            with self.assertRaises(HomeAssistantError):
                await press()
            # Simulate the controller changing between confirmation and the next poll.
            self.payload["miscdata"]["state"]["value"] = "state_43"
            clock.return_value = 104
            with self.assertRaises(HomeAssistantError):
                await press()
            self.assertEqual(self.writes, [])
            await entry.runtime_data.async_refresh()
            self.report_change = False
            clock.return_value = 110
            with self.assertRaises(HomeAssistantError):
                await press()
            clock.return_value = 113
            with self.assertRaises(HomeAssistantError) as err:
                await press()
            self.assertEqual(err.exception.translation_key, "reset_pending")
            self.assertEqual(self.writes, [("misc.reset_alarm", "1")])
            self.assertEqual(self.hass.states.get(self.entity("binary_sensor", "alarm")).state, "on")

    async def test_guest_can_reconfigure_to_owner(self):
        entry = await self.configured()
        flow = self.hass.config_entries.flow
        result = await flow.async_init("stokercloud4ha", context={
            "source": "reconfigure", "entry_id": entry.entry_id})
        result = await flow.async_configure(result["flow_id"], {
            "serial": SERIAL, "username": "fixture", "password": "test-only", "enable_controls": True,
        })
        self.assertEqual(result["reason"], "reconfigure_successful")
        await self.hass.async_block_till_done()
        self.assertIsNotNone(self.entity("button", "start"))
        self.assertEqual(entry.unique_id, SERIAL)
        self.assertEqual(self.writes, [])
