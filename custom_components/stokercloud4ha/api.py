"""Small HTTPS client. Access tokens are held in memory and never logged."""

import asyncio
import json

import aiohttp

from .readings import DataError, SCREEN, decode


BASE = "https://stokercloud.dk/v2/dataout2/"


class CloudError(Exception):
    pass


class LoginError(CloudError):
    pass


class WriteAccessDenied(CloudError):
    pass


class SessionExpired(CloudError):
    pass


class WrongController(CloudError):
    pass


class StokerCloud:
    def __init__(self, session, username, password, serial):
        self.session = session
        self.username = username
        self._password = password
        self.serial = serial
        self._token = None
        self.scope = "unknown"
        self._lock = asyncio.Lock()

    @property
    def can_write(self):
        return bool(self._password and self.scope in {"full", "readwrite", "write", "read_write"})

    async def _request(self, method, path, *, params, data=None):
        # The V2 login accepts credentials in the HTTPS query. Never propagate
        # an aiohttp exception, request URL or server reply into HA logs.
        try:
            async with self.session.request(
                method, BASE + path, params=params, data=data,
                allow_redirects=False, timeout=aiohttp.ClientTimeout(total=12),
            ) as response:
                if response.status in (401, 403):
                    if path == "login.php":
                        raise LoginError("StokerCloud afviste login.")
                    if path == "updatevalue.php" and response.status == 403:
                        raise WriteAccessDenied("StokerCloud afviste skriveadgangen.")
                    raise SessionExpired("Sessionen blev afvist.")
                if response.status != 200:
                    raise CloudError(f"StokerCloud svarede med HTTP {response.status}.")
                result = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, json.JSONDecodeError, UnicodeError, ValueError):
            raise CloudError("Intet gyldigt svar fra StokerCloud.") from None
        if not isinstance(result, dict):
            raise CloudError("StokerCloud sendte et ukendt svarformat.")
        return result

    @staticmethod
    def _expired(reply):
        message = str(reply.get("message", "")).lower()
        return ("token" in message and any(w in message for w in ("invalid", "expired", "not valid"))) or (
            "session" in message and "expired" in message
        )

    async def _login(self):
        auth = {"user": self.username}
        if self._password:
            auth["password"] = self._password
        self._token = None
        self.scope = "unknown"
        method = "POST" if self._password else "GET"
        reply = await self._request(method, "login.php", params=auth)
        token = reply.get("token")
        if str(reply.get("status", "0")) != "0" or not isinstance(token, str) or not token.strip():
            raise LoginError("Kontrollér brugernavn og adgangskode.")
        self._token = token
        self.scope = str(reply.get("credentials", "unknown")).strip().lower()

    async def _read(self):
        if not self._token:
            await self._login()
        reply = await self._request("GET", "controllerdata2.php",
                                    params={"token": self._token, "screen": SCREEN})
        if self._expired(reply):
            raise SessionExpired("StokerCloud-sessionen er udløbet.")
        if str(reply.get("status", "0")) != "0":
            raise CloudError("StokerCloud afviste aflæsningen.")
        try:
            snapshot = decode(reply)
        except DataError as err:
            raise CloudError(str(err)) from None
        if snapshot.serial != self.serial:
            raise WrongController("StokerCloud svarede for et andet serienummer.")
        return snapshot

    async def _read_with_login(self):
        try:
            return await self._read()
        except SessionExpired:
            await self._login()
            return await self._read()

    async def read(self):
        async with self._lock:
            return await self._read_with_login()

    async def command(self, field, value, *, alarm_state=None):
        # A fresh read binds the active login to the configured boiler. Never
        # repeat a write after a timeout: the controller could have received it.
        async with self._lock:
            snapshot = await self._read_with_login()
            if not self.can_write:
                raise WriteAccessDenied("Den aktuelle StokerCloud-session har kun læseadgang.")
            params = {"token": self._token, "name": field}
            body = {"value": str(value)}
            if field == "hopper.content":
                body.update(params, menu=field)
                params = {}
            elif field == "boiler.temp":
                params["menu"] = field
            elif field == "misc.reset_alarm":
                if snapshot.values["alarm"] is not True or snapshot.values["state_code"] != alarm_state:
                    raise CloudError("Alarmtilstanden har ændret sig. Kontrollér fyret igen.")
            elif field not in ("misc.start", "misc.stop"):
                raise CloudError("Ukendt kommando.")
            try:
                reply = await self._request("POST", "updatevalue.php", params=params, data=body)
            except SessionExpired:
                self._token = None
                raise CloudError("Sessionen udløb. Kommandoen blev ikke gentaget.") from None
            if str(reply.get("status")) != "0" or reply.get("updated_field", field) != field:
                raise CloudError("StokerCloud bekræftede ikke kommandoen. Kontrollér fyrets status.")
