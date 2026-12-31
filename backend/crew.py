"""The only way to Kiro Crew.

Nothing here answers an approval, changes an approval mode or touches agents, and nothing here ever may: the voice's own code holds this.
The owner's press on an approval goes through approvals.py, which only the page can reach.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import quote

from .live import LiveReplies, same_reply
from .slots import BOT_PREFIX, list_row, own_detail, row_detail, row_key, slot_key

Transport = Callable[..., Awaitable[tuple[int, Any]]]

_CODE = re.compile(r"[a-z0-9_]{1,64}")
_TIMEOUT = 15.0
_BOT_TIMEOUT = 1800.0
_SUMMARY_TIMEOUT = 4.0          # the voice waits for it before it answers
_TOKEN_LIFE, _TOKEN_MARGIN, _CREW_TOKEN_LIFE = 300.0, 20.0, 240.0


class CrewError(Exception):
    def __init__(self, message: str, status: int = 0, code: str = "") -> None:
        super().__init__(message)
        self.message, self.status, self.code = message, status, code

    @property
    def offline(self) -> bool:
        """Kiro Crew itself is away: this says nothing about a session."""
        return self.code == "transport" or self.status in (502, 503, 504)

    def brief(self) -> str:
        extra = f" code={self.code}" if self.code and self.code not in self.message else ""
        return self.message[:200 - len(extra)] + extra


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _dicts(value: Any) -> list[dict]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _str(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _id(value: Any) -> str | int | None:
    usable = isinstance(value, (str, int)) and not isinstance(value, bool) and value != ""
    return value if usable else None


def _segment(value: str | int) -> str:
    text = str(value)
    if text in ("", ".", ".."):  # quote() leaves dots alone, and these would name another path
        raise CrewError("unusable key", code="bad_key")
    return quote(text, safe="")


def _code(value: Any) -> str:
    return value if isinstance(value, str) and _CODE.fullmatch(value) else ""


class Crew:
    def __init__(self, *, base: str, app_name: str, secret: str, transport: Transport,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._base, self._app, self._secret = base.rstrip("/"), app_name, secret
        self._transport, self._clock = transport, clock
        self._app_token, self._app_until = "", 0.0
        self._crew_token, self._crew_until = "", 0.0
        self._folder_lock = asyncio.Lock()
        self.live: LiveReplies | None = None
        self.on_sent: Callable[[str, str], object] = lambda _to, _text: None     # what the app wrote to a session or Bot

    # Tokens and requests

    async def _request(self, method: str, path: str, **options: Any) -> tuple[int, Any]:
        options.setdefault("timeout", _TIMEOUT)
        try:
            return await self._transport(method, self._base + path, **options)
        except CrewError:
            raise
        except Exception as exc:  # its text can hold the address with the token, so only its kind is kept
            kind = type(exc).__name__
        raise CrewError(f"{method} {path}: no answer ({kind})", code="transport")

    async def _exchange(self, body: dict | None, code: str = "") -> dict:
        path = f"/api/apps/{_segment(self._app)}/token"
        status, answer = await self._request("POST", path, headers={"X-App-Secret": self._secret}, json=body)
        if status != 200:
            raise CrewError(f"POST {path}: HTTP {status}", status, code or _code(_dict(answer).get("code")))
        return _dict(answer)

    async def app_token(self, fresh: bool = False) -> str:
        if fresh or not self._app_token or self._clock() >= self._app_until:
            answer = await self._exchange(None)
            token, life = _str(answer.get("token")), answer.get("expires_in")
            if not token:
                raise CrewError("the token answer has no token", 200, "no_token")
            if isinstance(life, bool) or not isinstance(life, (int, float)) or not life > 30:
                life = _TOKEN_LIFE
            self._app_token, self._app_until = token, self._clock() + life - _TOKEN_MARGIN
        return self._app_token

    async def _crew_api_token(self, fresh: bool) -> str:
        if fresh or not self._crew_token or self._clock() >= self._crew_until:
            answer = await self._exchange({"audience": "crew-api"}, "no_crew_grant")
            token = _str(answer.get("token")) or _str(answer.get("access_token"))
            if not token:
                raise CrewError("the token answer has no token", 200, "no_crew_grant")
            self._crew_token, self._crew_until = token, self._clock() + _CREW_TOKEN_LIFE
        return self._crew_token

    async def _call(self, method: str, path: str, *, params: dict | None = None, json: Any = None,
                    accept: tuple[int, ...] = (200, 202), timeout: float = _TIMEOUT) -> Any:
        for fresh in (False, True):
            query = {**(params or {}), "token": await self.app_token(fresh)}
            status, answer = await self._request(method, path, params=query, json=json, timeout=timeout)
            if status not in (401, 403):
                break
        if status not in accept:
            raise CrewError(f"{method} {path}: HTTP {status}", status, _code(_dict(answer).get("code")))
        return answer

    async def _crew_api(self, method: str, path: str, *, json: Any = None, timeout: float = _TIMEOUT) -> dict:
        for fresh in (False, True):
            headers = {"Authorization": f"Bearer {await self._crew_api_token(fresh)}"}
            status, answer = await self._request(method, path, headers=headers, json=json, timeout=timeout)
            if status != 401:
                break
        if status != 200:
            code = _code(_dict(_dict(answer).get("error")).get("code"))
            raise CrewError(f"{method} {path}: HTTP {status}", status, code)
        return _dict(answer)

    # Sessions

    async def _rows(self) -> list:
        answer = await self._call("GET", "/api/chat/slots")
        rows = answer.get("slots") if isinstance(answer, dict) else answer
        if not isinstance(rows, list):  # an empty list would say that every session is gone
            raise CrewError("GET /api/chat/slots: unreadable answer", 200, "bad_answer")
        return rows

    async def list_slots(self) -> list[dict]:
        return [row for raw in await self._rows() if (row := list_row(raw))]

    async def get_slot(self, key: str, limit: int = 3) -> dict:
        """The state of any session, from its row in the list: an app may not read a session it does not own."""
        wanted = slot_key(key)
        raw = next((r for r in await self._rows() if wanted and slot_key(row_key(r)) == wanted), None)
        if raw is None:
            raise CrewError(f"session ...{wanted[-8:]} is not in the list", 404, "slot_not_visible")
        detail = row_detail(raw) | {"latest_reply": ""}
        if self.live is not None and (full := self.live.latest(wanted)):
            detail["latest_reply"] = full
            if same_reply(detail["last_assistant"], full):
                detail["last_assistant"] = full
        return detail

    async def send_chat(self, key: str, text: str) -> dict:
        slot = slot_key(key)
        try:
            # Without ws=1 the answer stays open until the turn ends.
            answer = await self._call("POST", "/api/chat", params={"ws": "1"}, json={"slot": slot, "message": text})
        except CrewError as exc:
            if exc.status == 404 and slot.startswith(BOT_PREFIX):
                raise CrewError("This Bot's chat is closed. Open the Bot once in Kiro Crew, and allow Bot chats for "
                                "Kiro Voice on its page in Apps.", 404, "bot_chat_closed") from None
            raise
        self.on_sent(slot, text)
        return {"queued": bool(_dict(answer).get("queued"))}

    async def create_session(self, name: str, title: str, agent: str = "") -> str:
        body = {"name": name, "title": title[:80]} | ({"agent": agent} if agent else {})
        answer = _dict(await self._call("POST", "/api/chat/slots", json=body))
        slot = answer.get("slot")
        if isinstance(slot, str) and slot:
            return slot
        for source in (_dict(slot), answer):
            for field in ("key", "name", "id"):
                if _str(source.get(field)):
                    return source[field]
        raise CrewError("POST /api/chat/slots: the answer names no session", 200, "bad_answer")

    async def file_session(self, key: str, folder: str) -> None:
        async with self._folder_lock:
            folder_id = await self._folder_id(folder)
        await self._call("PATCH", f"/api/chat/slots/{_segment(slot_key(key))}/folder", json={"folder_id": folder_id})

    async def _folder_id(self, name: str) -> str | int:
        answer = await self._call("GET", "/api/chat/folders")
        folders = _dicts(answer.get("folders") if isinstance(answer, dict) else answer)
        wanted = name.strip().casefold()
        ours = [f for f in folders if f.get("owner_app") == self._app]
        same_name = [f for f in folders if _str(f.get("name")).strip().casefold() == wanted]
        for found in ours + same_name:
            if (folder_id := _id(found.get("id"))) is not None:
                return folder_id
        made = _dict(await self._call("POST", "/api/chat/folders", json={"name": name}, accept=(200, 201)))
        for source in (_dict(made.get("folder")), made):
            if (folder_id := _id(source.get("id"))) is not None:
                return folder_id
        raise CrewError("POST /api/chat/folders: the answer has no id", 200, "bad_answer")

    async def read_own(self, key: str, limit: int = 12) -> dict:
        raw = await self._call("GET", f"/api/chat/slots/{_segment(slot_key(key))}", params={"limit": str(limit)})
        detail = own_detail(raw)
        activity = detail["activity"] if isinstance(detail["activity"], list) else []
        kinds = [_str(a.get("kind")) if isinstance(a, dict) else _str(a) for a in activity]
        return detail | {"needs_input": bool(raw.get("needs_input")),
                         "still_working": any(k and k != "automation" for k in kinds)}

    async def read_summary(self, key: str) -> dict:
        """Kiro Crew's own summary of a session that this app started, as it is stored. Free; it never writes one."""
        return _dict(await self._call("GET", f"/api/chat/slots/{_segment(slot_key(key))}/summary", timeout=_SUMMARY_TIMEOUT))

    async def write_summary(self, key: str, within: float) -> dict:
        """Has the summary brought up to date, which costs credits unless it is current. Refused while the session works."""
        return _dict(await self._call("POST", f"/api/chat/slots/{_segment(slot_key(key))}/summary", timeout=within))

    async def read_queue(self, key: str) -> list[dict]:
        """What the owner's messages in the queue say. Only for a session this app started; reports of helpers are left out."""
        raw = _dict(await self._call("GET", f"/api/chat/slots/{_segment(slot_key(key))}", params={"limit": "1"}))
        rows = [(m, _dict(m.get("meta"))) for m in _dicts(raw.get("queue"))]
        return [{"id": m["id"], "text": _str(m.get("content"))} for m, meta in rows
                if _id(m.get("id")) is not None and _str(m.get("content")).strip() and not meta.get("kind") and not meta.get("written")]

    async def cancel_queued(self, key: str, message_id: str | int) -> bool:
        """False: the message is not in the queue any more."""
        return await self._in_queue("DELETE", key, message_id)

    async def edit_queued(self, key: str, message_id: str | int, text: str) -> bool:
        return await self._in_queue("PATCH", key, message_id, {"content": text})

    async def _in_queue(self, method: str, key: str, message_id: str | int, body: dict | None = None) -> bool:
        try:
            await self._call(method, f"/api/chat/slots/{_segment(slot_key(key))}/queue/{_segment(message_id)}", json=body)
        except CrewError as exc:
            if exc.status in (404, 409):
                return False
            raise
        return True

    async def stop_session(self, key: str) -> None:
        path = f"/api/chat/slots/{_segment(slot_key(key))}"
        # Stopping ends only the running turn: a message left in the queue would start the next one.
        raw = _dict(await self._call("GET", path, params={"limit": "1"}))
        for message in _dicts(raw.get("queue")):
            if (message_id := _id(message.get("id"))) is not None:
                await self._call("DELETE", f"{path}/queue/{_segment(message_id)}", accept=(200, 404, 409))
        await self._call("POST", f"{path}/stop")

    # Memory, Bots, notifications

    async def search_memory(self, query: str, limit: int = 5) -> list[str]:
        """Names no store, so only the shared memory is searched."""
        answer = _dict(await self._call("GET", "/api/memory/episodic/search",
                                        params={"q": query[:500], "limit": str(limit)}))
        texts = (next((r[f] for f in ("text", "content", "summary") if _str(r.get(f)).strip()), "")
                 for r in _dicts(answer.get("results")))
        return [text for text in texts if text]

    async def list_bots(self) -> list[dict]:
        """Only the Bots the owner ticked for this app: Kiro Crew does not say which others there are."""
        answer = await self._crew_api("GET", "/v1/crew/bots?limit=100")     # the most it gives; without a limit it stops after 20
        return [{"id": bot["id"], "name": (_str(bot.get("name")) or bot["id"])[:60],
                 "description": _str(bot.get("description"))[:160], "busy": bot.get("status") == "busy"}
                for bot in _dicts(answer.get("data")) if _str(bot.get("id"))]

    async def ask_bot(self, bot: str, text: str, conversation: str = "") -> dict:
        body = {"model": bot, "input": text} | ({"conversation": conversation} if conversation else {})
        self.on_sent(bot, text)     # not afterwards: the answer can take many minutes
        answer = await self._crew_api("POST", "/v1/responses", json=body, timeout=_BOT_TIMEOUT)
        parts = [_str(part.get("text")) for item in _dicts(answer.get("output")) if item.get("type") == "message"
                 for part in _dicts(item.get("content")) if part.get("type") == "output_text"]
        error = _dict(answer.get("error"))
        return {"status": _str(answer.get("status")), "text": "\n".join(p for p in parts if p),
                "conversation": _str(_dict(answer.get("conversation")).get("id")) or conversation,
                "error": (_str(error.get("message")) or _str(error.get("code")))[:200]}

    async def notify(self, title: str, body: str) -> None:
        await self._call("POST", "/api/notifications/push", json={
            "channel": "waiting", "title": title[:120], "body": body[:500], "url": f"/apps/{self._app}"})
