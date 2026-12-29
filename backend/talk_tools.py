"""What the voice may do in a Talk call.

The voice model reads text from sessions, so it can be talked into anything. Two things hold whatever it asks for:
a message it worded itself waits for the owner's click, which needs a nonce that only the page gets; and a request is
passed on only when the owner said something that was not sent yet.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import re
import secrets
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from . import speech
from .crew import Crew, CrewError
from .live import only_start
from .prompts import clean_title, fence
from .reading import Reading
from .slots import slot_key, state_of
from .speech import Utterance, Utterances
from .textclean import clean

log = logging.getLogger("kiro-voice")

TTL = 120.0
MAX_TEXT = 1000
MAX_RESULT = 16_000       # bytes: one part of an answer in any script
STATUS_READ = 1500
ONLY_START = "Only the start of this reply is available. To hear more of it, offer to ask the session itself."
OWN_START = ("You have only the start of your latest message at hand; reading it again brings nothing more. This start is no answer. When the owner asks how you stand, or about "
             "anything that it does not say, do not offer to look: call relay_user_request at once with their question, and say in a few words that you are looking.")
OWN_SCOPE = ("This is only your latest message, not all of your work. Asked about anything earlier, or for all of something, such as every file or decision, call "
             "relay_user_request with the question. Never say that there was nothing else because it is not here.")
MAX_LISTED = 15
_LANGUAGE = re.compile(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8}){0,2}")
_THIS = {"", "current", "this", "focused", "this session", "current session"}

_SESSION = {"type": "string", "description": "Part of the session's title, or its key. Leave it out, or say "
                                             "\"current\", for the session this call is attached to."}


def _tool(name: str, description: str, properties: dict | None = None, required: tuple[str, ...] = (),
          background: bool = False) -> dict:
    return {"name": name, "description": description, "async": background,
            "parameters": {"type": "object", "properties": properties or {}, "required": list(required)}}


TOOLS = [
    _tool("list_sessions", "Lists the owner's sessions with their state, the latest first.", background=True),
    _tool("get_status", "Tells what one session is doing now, with the start of its last reply.",
          {"session": _SESSION}, background=True),
    _tool("read_latest", "Reads the last reply of one session, a long one part by part.",
          {"session": _SESSION, "next": {"type": "boolean", "description": "True to go on after the part you got last."},
           "part": {"type": "integer", "minimum": 1,
                    "description": "Only to jump to one part; 1, the start, if left out."}},
          background=True),
    _tool("send_instruction", "Prepares a message that you worded for a session, on the owner's explicit wish. It does "
                              "not send: the owner must confirm it on the screen.",
          {"session": _SESSION, "text": {"type": "string", "description": f"The message, at most {MAX_TEXT} "
                                                                          "characters."}}, ("text",)),
    _tool("relay_user_request", "Passes on what the owner just asked to the attached session. Call it once per request, "
                                "when the request is complete. It returns at once; the answer comes later.",
          {"message": {"type": "string", "description": "The full request in the owner's language, with every detail "
                                                        "and nothing added."}}, ("message",)),
    _tool("cancel_pending", "Drops the message that waits for the owner's confirmation.",
          {"pendingId": {"type": "string", "description": "The pendingId that the tool returned."}}, ("pendingId",)),
    _tool("set_language", "Changes the language you speak, when the owner asks for it.",
          {"bcp47": {"type": "string", "description": "Language tag, for example en-US or pl-PL."}}, ("bcp47",)),
    _tool("stop_listening", "Ends the call, when the owner asks for it."),
]


class _Refusal(Exception):
    def __init__(self, error: str, **more: Any) -> None:
        super().__init__(error)
        self.answer = {"error": error, **more}


class _Limit:
    """At least `gap` seconds between two uses, and at most `count` in `window` seconds."""

    def __init__(self, gap: float, count: int = 1, window: float = 0.0) -> None:
        self._gap, self._window = gap, window
        self._used: deque[float] = deque(maxlen=count)

    def free(self, now: float) -> bool:
        if self._used and now - self._used[-1] < self._gap:
            return False
        return len(self._used) < (self._used.maxlen or 1) or now - self._used[0] >= self._window

    def use(self, now: float) -> None:
        self._used.append(now)


@dataclass
class _Relay:
    turn_id: int
    parts: list[Utterance]
    rewritten: bool
    as_spoken: bool


@dataclass
class Pending:
    id: str
    nonce: str = field(repr=False)
    key: str
    title: str
    text: str = field(repr=False)
    made: float
    relay: _Relay | None = field(default=None, repr=False)
    timer: asyncio.Task[None] | None = field(default=None, repr=False)


def _same(given: Any, expected: str) -> bool:
    if not isinstance(given, str):
        return False
    return hmac.compare_digest(given.encode("utf-8", "surrogatepass"), expected.encode())


def _name(row: dict) -> str:
    return clean_title(row.get("bot") or row.get("title") or "")


def _summary(row: dict) -> dict:
    return {"title": _name(row), "state": state_of(row), "running": bool(row.get("running")),
            "pending_approval": bool(row.get("pending_approval"))}


def _latest_first(rows: list[dict]) -> list[dict]:
    times = [row.get("last_activity") or 0 for row in rows]
    numbers = all(isinstance(t, (int, float)) for t in times)
    return sorted(rows, key=lambda r: (r.get("last_activity") or 0) if numbers else str(r.get("last_activity") or ""),
                  reverse=True)


class TalkTools:
    def __init__(self, crew: Crew, *, emit: Callable[[dict], Awaitable[None]],
                 on_language: Callable[[str], Awaitable[Any]], on_stop: Callable[[], Awaitable[Any]],
                 focus: str = "", allow_others: bool = False, utterances: Utterances | None = None,
                 confirm_first: bool = False,
                 on_sent: Callable[[str, bool, int | None, int], Awaitable[Any]] | None = None,
                 on_send_failed: Callable[[str], Awaitable[Any]] | None = None,
                 tidy: Callable[[str], Awaitable[tuple[str, bool, str]]] | None = None,
                 sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._crew, self._page = crew, emit
        self._on_language, self._on_stop = on_language, on_stop
        self._on_sent, self._on_send_failed = on_sent, on_send_failed
        self._focus = slot_key(focus)
        self._locked = bool(self._focus) and not allow_others
        self._utterances, self._confirm_first, self._tidy = utterances, confirm_first, tidy
        self._sleep, self._clock = sleep, clock
        self.reading = Reading()
        self._rows: list[dict] | None = None
        self._pending: Pending | None = None
        self._jobs: set[asyncio.Task[None]] = set()
        self._in_order = asyncio.Lock()
        self._sends = _Limit(10.0)
        self._relays, self._relay_confirms = _Limit(1.0, 8, 60.0), _Limit(1.0, 8, 60.0)
        self._handlers: dict[str, Callable[[dict], Awaitable[dict]]] = {
            "list_sessions": self._list_sessions,
            "get_status": self._get_status,
            "read_latest": self._read_latest,
            "send_instruction": self._send_instruction,
            "relay_user_request": self._relay_user_request,
            "cancel_pending": self._cancel_pending,
            "set_language": self._set_language,
            "stop_listening": self._stop_listening,
        }

    @property
    def locked(self) -> bool:
        return self._locked

    @property
    def pending(self) -> Pending | None:
        return self._pending

    async def run(self, name: Any, args: Any) -> dict:
        handler = self._handlers.get(name) if isinstance(name, str) else None
        if handler is None or not isinstance(args, dict):
            return {"error": "unknown_tool"}
        try:
            result = await handler(args)
        except _Refusal as refusal:
            result = refusal.answer
        except CrewError as exc:
            await self._emit_error(exc)
            result = {"error": "gateway_error", "status": exc.status, "code": exc.code, "detail": exc.brief()}
        size = len(json.dumps(result, ensure_ascii=False, default=str).encode("utf-8", "replace"))
        return result if size <= MAX_RESULT else {"error": "result_too_large"}

    async def drain(self) -> None:
        while self._jobs:
            await asyncio.gather(*self._jobs, return_exceptions=True)

    def close(self) -> None:
        for job in self._jobs:
            job.cancel()
        self._take_pending()

    # The page

    async def _emit(self, event: dict) -> None:
        """A page that went away must not turn a sent message into a failed one, which would be sent again."""
        try:
            await self._page(event)
        except Exception as exc:
            log.warning("talk: event %s did not reach the page (%s)", event.get("t"), type(exc).__name__)

    async def _emit_error(self, exc: CrewError) -> None:
        await self._emit({"t": "error", "message": exc.brief(), "status": exc.status, "code": exc.code})

    # Finding a session

    async def _find(self, given: Any) -> str:
        """The key of the session the model means."""
        wanted = " ".join(given.split()).casefold() if isinstance(given, str) else ""
        this = given is None or (isinstance(given, str) and wanted in _THIS)
        if self._locked:
            if this or (isinstance(given, str) and await self._names_focus(given)):
                return self._focus
            raise _Refusal("other_sessions_disabled", hint="This call is about one session. A call on the Kiro Voice "
                           "page sees all of them, or the owner turns on 'Allow other sessions' in Settings.")
        if this:
            if self._focus:
                return self._focus
            raise _Refusal("session_required")
        if not isinstance(given, str):
            raise _Refusal("no_match")
        cached = self._rows is not None
        found = self._match(given, self._rows if self._rows is not None else await self._load())
        if not found and cached:
            found = self._match(given, await self._load())
        if not found:
            raise _Refusal("no_match")
        if len(found) > 1:
            raise _Refusal("ambiguous", candidates=[_name(row) for row in found[:5]])
        return slot_key(found[0]["key"])

    async def _names_focus(self, given: str) -> bool:
        if slot_key(given) == self._focus:
            return True
        part = clean_title(given).casefold()
        if len(part) < 3:
            return False
        title = _name(await self._crew.get_slot(self._focus)).casefold()
        return part in title or (len(title) >= 3 and title in part)

    async def _load(self) -> list[dict]:
        self._rows = await self._crew.list_slots()
        return self._rows

    @staticmethod
    def _match(given: str, rows: list[dict]) -> list[dict]:
        key = slot_key(given)
        exact = [row for row in rows if slot_key(row["key"]) == key]
        if exact:
            return exact[:1]
        part = clean_title(given).casefold()
        return [row for row in rows if part in _name(row).casefold()] if part else []

    # Reading

    async def _list_sessions(self, args: dict) -> dict:
        if self._locked:
            row = await self._crew.get_slot(self._focus)
            return {"sessions": [_summary(row) | {"current": True}],
                    "note": "This call sees only the session it is attached to."}
        return {"sessions": [_summary(row) for row in _latest_first(await self._load())[:MAX_LISTED]]}

    async def _get_status(self, args: dict) -> dict:
        key = await self._find(args.get("session"))
        row = await self._crew.get_slot(key)
        last = row.get("last_assistant") or ""
        short = key == self._focus and last != (row.get("latest_reply") or "") and only_start(last)
        return _summary(row) | {"last_assistant": fence(last, STATUS_READ)} | ({"note": OWN_START} if short else {})

    async def _read_latest(self, args: dict) -> dict:
        key = await self._find(args.get("session"))
        row = await self._crew.get_slot(key)
        own = key == self._focus
        last, full = row.get("last_assistant") or "", row.get("latest_reply") or ""
        text, note = self.reading.give(key, last or full, args.get("part"), args.get("next"))
        if last and last != full and only_start(last):       # the session list has only the start of a reply
            text, note = fence(last, STATUS_READ), OWN_START if own else ONLY_START
        elif own and text:
            note = f"{note} {OWN_SCOPE}".strip()
        return _summary(row) | ({"last_assistant": text} if text else {}) | ({"note": note} if note else {})

    async def _set_language(self, args: dict) -> dict:
        tag = args.get("bcp47")
        if not isinstance(tag, str) or not _LANGUAGE.fullmatch(tag):
            raise _Refusal("invalid_language")
        return {"ok": True, "method": await self._on_language(tag)}

    async def _stop_listening(self, args: dict) -> dict:
        await self._on_stop()
        return {}

    # The one message that waits for the owner's click

    def _expired(self, pending: Pending) -> bool:
        return self._clock() - pending.made >= TTL

    def _take_pending(self) -> Pending | None:
        pending, self._pending = self._pending, None
        if pending is not None and pending.timer is not None and pending.timer is not asyncio.current_task():
            pending.timer.cancel()
        return pending

    async def _drop_pending(self, reason: str) -> None:
        if (pending := self._take_pending()) is not None:
            await self._emit({"t": "pending_cleared", "pendingId": pending.id, "reason": reason})

    async def _drop_expired(self) -> None:
        if self._pending is not None and self._expired(self._pending):
            await self._drop_pending("expired")

    async def _expire_later(self, pending: Pending) -> None:
        await self._sleep(TTL)
        if self._pending is pending:
            await self._drop_pending("expired")

    async def _wait_for_click(self, detail: dict, key: str, text: str, relay: _Relay | None = None,
                              more: dict | None = None) -> Pending:
        # No await before the message is in place: two calls at once must not both get here.
        if self._pending is not None:
            raise _Refusal("pending_exists", pendingId=self._pending.id)
        pending = Pending(secrets.token_hex(8), secrets.token_urlsafe(24), key, _name(detail), text, self._clock(),
                          relay)
        self._pending = pending
        pending.timer = asyncio.create_task(self._expire_later(pending))
        await self._emit({"t": "pending", "pendingId": pending.id, "nonce": pending.nonce, "title": pending.title,
                          "text": text, "keyTail": key[-8:],
                          "targetPendingApproval": bool(detail.get("pending_approval")), "ttl": int(TTL),
                          **(more or {})})
        return pending

    async def _send_instruction(self, args: dict) -> dict:
        given = args.get("text")
        text = clean(given) if isinstance(given, str) else ""
        if not text:
            raise _Refusal("text_required")
        if len(text) > MAX_TEXT:
            raise _Refusal("text_too_long", max=MAX_TEXT)
        await self._drop_expired()
        if self._pending is not None:
            raise _Refusal("pending_exists", pendingId=self._pending.id)
        key = await self._find(args.get("session"))
        pending = await self._wait_for_click(await self._crew.get_slot(key), key, text)
        return {"pendingId": pending.id, "status": "awaiting_user_click"}

    async def _cancel_pending(self, args: dict) -> dict:
        return {"cancelled": await self._withdraw(args.get("pendingId"), "cancelled")}

    async def reject(self, pending_id: Any) -> dict:
        return {"ok": await self._withdraw(pending_id, "rejected")}

    async def _withdraw(self, pending_id: Any, reason: str) -> bool:
        await self._drop_expired()
        if self._pending is None or not _same(pending_id, self._pending.id):
            return False
        await self._drop_pending(reason)
        return True

    async def confirm(self, pending_id: Any, nonce: Any) -> dict:
        """Only for the owner's page: the model has no way to call this and never sees the nonce."""
        pending = self._pending
        if pending is None:
            return {"ok": False, "error": "no_pending"}
        right_id, right_nonce = _same(pending_id, pending.id), _same(nonce, pending.nonce)
        if not (right_id and right_nonce):
            return {"ok": False, "error": "bad_nonce"}
        if self._expired(pending):
            await self._drop_pending("expired")
            return {"ok": False, "error": "expired"}
        limit, now = self._relay_confirms if pending.relay else self._sends, self._clock()
        if not limit.free(now):
            return {"ok": False, "error": "rate_limited"}
        limit.use(now)
        self._take_pending()  # before anything is awaited, so a second click finds nothing
        relay = pending.relay
        try:
            total = await self._total(pending.key) if relay else None
            queued = bool((await self._crew.send_chat(pending.key, pending.text)).get("queued"))
        except Exception as exc:
            error = exc if isinstance(exc, CrewError) else CrewError(type(exc).__name__)
            await self._emit_error(error)
            if relay:
                await self._relay_failed(relay.parts, error.brief())
            return {"ok": False, "error": "gateway_error"}
        await self._emit({"t": "sent", "pendingId": pending.id, "title": pending.title})
        if relay:
            await self._relayed(relay, pending.text, queued, total)
        return {"ok": True}

    # Passing on what the owner said

    async def _relay_user_request(self, args: dict) -> dict:
        await self._drop_expired()
        # From here to the marks on the parts nothing is awaited, so two calls cannot take the same words.
        if not self._focus:
            raise _Refusal("no_session_attached")
        if self._utterances is None:
            raise _Refusal("relay_unavailable")
        last = self._utterances.pick(args.get("turn_id"))
        if last is None:
            raise _Refusal("unknown_turn")
        if last.sent:
            raise _Refusal("already_relayed")
        if not clean(last.text):
            raise _Refusal("empty", hint="No words have arrived. Nothing was sent. Ask the owner to say it again.")
        now = self._clock()
        if not self._relays.free(now):
            raise _Refusal("rate_limited")
        if self._confirm_first and self._pending is not None:
            raise _Refusal("pending_exists", pendingId=self._pending.id)
        given = args.get("message")
        message = clean(given) if isinstance(given, str) else ""
        if len(message) > speech.MAX_REQUEST:
            raise _Refusal("too_long", hint="Nothing was sent. Say it in fewer words.")
        parts = self._utterances.parts(last, unbroken=not message)
        for part in parts:
            part.sent = True
        self._relays.use(now)
        job = asyncio.create_task(self._relay(last, parts, message))
        self._jobs.add(job)
        job.add_done_callback(self._jobs.discard)
        say = ("Say in one short line that the owner must confirm the message on the screen." if self._confirm_first
               else "If you have not said so yet, say in a few words, as yourself, that you are on it, then keep listening.")
        return {"status": "accepted", "turnId": last.id, "say": say}

    async def _relay(self, last: Utterance, parts: list[Utterance], message: str) -> None:
        try:
            async with self._in_order:  # a later request must not overtake this one
                await self._prepare_and_send(last, parts, message)
        except CrewError as exc:
            await self._relay_failed(parts, exc.brief(), tell_page=True)
        except _Refusal as refusal:
            await self._relay_failed(parts, refusal.answer["error"], tell_page=True)
        except Exception as exc:  # its text could repeat what was said
            await self._relay_failed(parts, type(exc).__name__, tell_page=True)

    async def _prepare_and_send(self, last: Utterance, parts: list[Utterance], message: str) -> None:
        assert self._utterances is not None
        await self._utterances.settle(last, sleep=self._sleep)
        words = " ".join(text for part in parts if (text := clean(part.text)))
        problem = speech.problem(words[-speech.MAX_REQUEST:] if message else words)
        if problem is None and message:
            problem = speech.problem(message)
        if problem is not None:
            await self._relay_failed([], problem, tell_page=True)
            return
        text, rewritten = (speech.with_own_words(message, words), False) if message else await self._tidied(words)
        relay = _Relay(last.id, parts, rewritten, self._tidy is not None and not message and not rewritten)
        if self._confirm_first:
            detail = await self._crew.get_slot(self._focus)
            await self._drop_expired()
            await self._wait_for_click(detail, self._focus, text, relay,
                                       {"relay": True, "original": words if rewritten else ""})
            return
        total = await self._total(self._focus)
        queued = bool((await self._crew.send_chat(self._focus, text)).get("queued"))
        await self._relayed(relay, text, queued, total)

    async def _tidied(self, words: str) -> tuple[str, bool]:
        if self._tidy is None:
            return words, False
        try:
            text, rewritten, _reason = await self._tidy(words)
            text = clean(text)
            if rewritten and speech.problem(text) is None:
                return text, True
        except Exception as exc:
            log.warning("talk: the request goes out as spoken (%s)", type(exc).__name__)
        return words, False

    async def _total(self, key: str) -> int | None:
        try:
            return (await self._crew.get_slot(key)).get("total")
        except CrewError:
            return None

    async def _relayed(self, relay: _Relay, text: str, queued: bool, total: int | None) -> None:
        await self._emit({"t": "relayed", "turnId": relay.turn_id, "text": text, "queued": queued,
                          "rewritten": relay.rewritten, "asSpoken": relay.as_spoken})
        await self._tell(self._on_sent, text, queued, total, relay.turn_id)

    async def _relay_failed(self, retry: list[Utterance], reason: str, tell_page: bool = False) -> None:
        """`retry`: the parts that count as not sent again."""
        for part in retry:
            part.sent = False
        if tell_page:
            await self._emit({"t": "error", "message": f"relay: {reason}"})
        await self._tell(self._on_send_failed, reason)

    async def _tell(self, listener: Callable[..., Awaitable[Any]] | None, *news: Any) -> None:
        """The message is already sent or failed: a listener that raises must not change that."""
        if listener is None:
            return
        try:
            await listener(*news)
        except Exception as exc:
            log.warning("talk: a listener failed (%s)", type(exc).__name__)
