"""Home Assistant, as the satellite bridge and the `home` tool use it: over HA's WebSocket API, one short connection a call.

The token lives in data/secrets/home.json (mode 0600), never in config or logs.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any

import aiohttp

log = logging.getLogger("kiro-voice.home")

LOCAL_AGENT = "conversation.home_assistant"
TIMEOUT = 20.0
AGENT_TIMEOUT = 45.0       # the second agent may call tools of its own


class HomeError(Exception):
    pass


def load(root: Path) -> "Home | None":
    """The Home of data/secrets/home.json, or None when the demo is not set up."""
    path = root / "secrets" / "home.json"
    try:
        if path.stat().st_mode & 0o077:
            log.warning("home: secrets/home.json is readable by others; not used")
            return None
        conf = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    url, token = conf.get("url"), conf.get("token")
    if not (isinstance(url, str) and url.startswith(("http://", "https://")) and isinstance(token, str) and token):
        return None
    return Home(url, token, device_id=str(conf.get("device_id") or ""), agent=str(conf.get("agent") or ""))


class Home:
    def __init__(self, url: str, token: str, *, device_id: str = "", agent: str = "", language: str = "en",
                 connect: Any = None) -> None:
        self._ws_url = url.rstrip("/").replace("http", "ws", 1) + "/api/websocket"
        self._token = token
        self.device_id = device_id          # the satellite, so "the lamp" means the one in its room
        self.agent = agent                  # the second agent, asked when no local sentence matches
        self.language = language
        self._connect = connect or self._aiohttp_connect

    def __repr__(self) -> str:             # never the token
        return f"Home({self._ws_url!r})"

    async def _aiohttp_connect(self) -> Any:
        session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None))
        try:
            socket = await session.ws_connect(self._ws_url, heartbeat=30, max_msg_size=4 * 1024 * 1024)
        except BaseException:
            await session.close()
            raise
        return _Socket(session, socket)

    async def command(self, payload: dict[str, Any], timeout: float = TIMEOUT) -> Any:
        """One WebSocket command; its result, or HomeError."""
        try:
            async with asyncio.timeout(timeout):
                socket = await self._connect()
                try:
                    first = await socket.receive()
                    if first.get("type") != "auth_required":
                        raise HomeError("unexpected greeting")
                    await socket.send({"type": "auth", "access_token": self._token})
                    if (await socket.receive()).get("type") != "auth_ok":
                        raise HomeError("token refused")
                    await socket.send({"id": 1, **payload})
                    while True:
                        answer = await socket.receive()
                        if answer.get("id") == 1 and answer.get("type") == "result":
                            break
                finally:
                    await socket.close()
        except TimeoutError as exc:
            raise HomeError("Home Assistant did not answer in time") from exc
        except (aiohttp.ClientError, OSError) as exc:
            raise HomeError(f"Home Assistant unreachable: {type(exc).__name__}") from exc
        if not answer.get("success"):
            raise HomeError(str((answer.get("error") or {}).get("message") or "refused")[:200])
        return answer.get("result")

    async def local_match(self, text: str) -> bool:
        """Would HA's own sentences handle this? Only asks, runs nothing."""
        result = await self.command({"type": "conversation/agent/homeassistant/debug", "sentences": [text],
                                     "language": self.language, "device_id": self.device_id or None})
        rows = (result or {}).get("results") or []
        return bool(rows and rows[0] and rows[0].get("match"))

    async def process(self, text: str, agent: str, timeout: float = TIMEOUT) -> dict[str, Any]:
        data: dict[str, Any] = {"type": "conversation/process", "text": text, "agent_id": agent,
                                "language": self.language}
        if self.device_id:
            data["device_id"] = self.device_id
        result = await self.command(data, timeout)
        response = (result or {}).get("response") or {}
        speech = ((response.get("speech") or {}).get("plain") or {}).get("speech") or ""
        failed = response.get("response_type") == "error"
        return {"speech": speech, "failed": failed, "code": (response.get("data") or {}).get("code", "")}

    async def ask(self, request: str) -> dict[str, Any]:
        """The `home` tool: HA's own sentences first, then the second agent."""
        local = await self.process(request, LOCAL_AGENT)
        if not local["failed"] or not self.agent:
            return {"answer": local["speech"], "by": "local", "ok": not local["failed"]}
        second = await self.process(request, self.agent, AGENT_TIMEOUT)
        return {"answer": second["speech"], "by": "agent", "ok": not second["failed"]}

    async def call_service(self, domain: str, service: str, data: dict[str, Any]) -> Any:
        return await self.command({"type": "call_service", "domain": domain, "service": service,
                                   "service_data": data})

    async def state(self, entity_id: str) -> str:
        """One entity's state over REST: get_states would carry the whole house."""
        url = self._ws_url.replace("ws", "http", 1).removesuffix("/api/websocket") + f"/api/states/{entity_id}"
        try:
            async with (aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session,
                        session.get(url, headers={"Authorization": f"Bearer {self._token}"}) as answer):
                if answer.status != 200:
                    return "unknown"
                return str((await answer.json()).get("state"))
        except (aiohttp.ClientError, OSError, ValueError, TimeoutError):
            return "unknown"


class _Socket:
    def __init__(self, session: aiohttp.ClientSession, socket: aiohttp.ClientWebSocketResponse) -> None:
        self._session, self._socket = session, socket

    async def send(self, message: dict[str, Any]) -> None:
        await self._socket.send_str(json.dumps(message))

    async def receive(self) -> dict[str, Any]:
        message = await self._socket.receive()
        if message.type is not aiohttp.WSMsgType.TEXT:
            raise HomeError("connection closed")
        data = json.loads(message.data)
        return data if isinstance(data, dict) else {}

    async def close(self) -> None:
        try:
            await self._socket.close()
        finally:
            await self._session.close()


def write_secret(root: Path, conf: dict[str, Any]) -> Path:
    """Used by tools/satellite_setup.py: 0600 from the first byte."""
    folder = root / "secrets"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "home.json"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump(conf, out)
    os.chmod(path, 0o600)
    return path
