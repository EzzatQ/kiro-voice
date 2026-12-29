"""The latest full reply of each of the owner's sessions, from the gateway's live event stream.

The session list carries only an 80-character preview, and an app may not read the transcript of a session it did not
start. The event stream (`/api/ws`, open to this app through `permissions.events: ["slots:user"]`) delivers each new
message in full, so a reply that arrives while the app runs can be read out. Kept in memory only, one reply per
session, and dropped when the connection drops: an old reply must not pass for the current one.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections import OrderedDict
from contextlib import AbstractAsyncContextManager
from typing import AsyncIterator, Awaitable, Callable

log = logging.getLogger("kiro-voice")

MAX_SESSIONS = 200
MAX_ANSWER = 40_000               # characters kept of one reply, enough to read a long one to its end
LIST_CLIP = 75
MAX_FRAME = 16 * 1024 * 1024     # one frame can hold the whole session list
RETRY_FIRST, RETRY_MAX = 2.0, 60.0
_HEAD = re.compile(r'\s*\{\s*"type"\s*:\s*"chat_message"')
_NOISE = re.compile(r"[\W_]+")
_LINK = re.compile(r"\[([^\]\n]*)\]\([^)\s]*\)")   # the list's preview shows a link's text without its address
_LIST_MARK = re.compile(r"^[ \t>]*(?:[-*+][ \t]+)?(?:\d{1,3}[.)][ \t]+)?(?:\[[ xX]\][ \t]+)?", re.MULTILINE)     # and a list without its numbers
_ONLY_START_WITHIN = 120

Connect = Callable[[str, str], AbstractAsyncContextManager[AsyncIterator[str]]]


def _core(text: str) -> str:
    return _NOISE.sub("", _LINK.sub(r"\1", text)).lower()


def same_reply(preview: str, full: str) -> bool:
    """Is `preview` (cut, without markdown) the start of `full`?"""
    core, start = _core(preview), full[:2000]
    return bool(core) and any(_core(text).startswith(core) for text in (start, _LIST_MARK.sub("", start)))


def only_start(preview: str) -> bool:
    """The list cuts a longer message at about 80 characters; a shorter one is there in full."""
    return preview.rstrip().endswith(("…", "...")) or len(preview) >= LIST_CLIP


def cut_short(text: str) -> bool:
    """Is this only such a preview, and not an answer?"""
    return len(text) <= _ONLY_START_WITHIN and text.rstrip().endswith(("…", "..."))


class LiveReplies:
    def __init__(self, base: str, token: Callable[[], Awaitable[str]], connect: Connect,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                 on_reply: Callable[[str, str], None] = lambda _key, _text: None) -> None:
        self._url = base.rstrip("/") + "/api/ws"
        self._token, self._connect, self._sleep = token, connect, sleep
        self._replies: OrderedDict[str, str] = OrderedDict()
        self._job: asyncio.Task[None] | None = None
        self._on_reply = on_reply
        self.connected = False

    def latest(self, key: str) -> str:
        return self._replies.get(key, "")

    def start(self) -> None:
        if self._job is None or self._job.done():
            self._job = asyncio.create_task(self._run())

    async def close(self) -> None:
        job, self._job = self._job, None
        if job is not None:
            job.cancel()
            await asyncio.gather(job, return_exceptions=True)

    def feed(self, frame: str) -> None:
        if not _HEAD.match(frame):
            return  # most frames are session lists: do not parse them
        try:
            data = json.loads(frame).get("data")
        except ValueError:
            return
        if not isinstance(data, dict) or data.get("role") not in ("assistant", "agent"):
            return
        key, text = data.get("slot"), data.get("content")
        if not isinstance(key, str) or not isinstance(text, str) or not text.strip():
            return
        self._on_reply(key, text)
        self._replies[key] = text[:MAX_ANSWER]
        self._replies.move_to_end(key)
        while len(self._replies) > MAX_SESSIONS:
            self._replies.popitem(last=False)

    async def _run(self) -> None:
        delay, last = RETRY_FIRST, ""
        while True:
            try:
                async with self._connect(self._url, await self._token()) as frames:
                    log.info("live replies: connected")
                    delay, last, self.connected = RETRY_FIRST, "", True
                    async for frame in frames:
                        self.feed(frame)
                why = "closed"
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # the address holds the token: name the kind of error, never its text
                status = getattr(exc, "status", 0)
                why = type(exc).__name__ + (f" HTTP {status}" if status else "")
            self.connected = False
            self._replies.clear()
            if why != last:
                log.info("live replies: not connected (%s); trying again", why)
                last = why
            await self._sleep(delay)
            delay = min(RETRY_MAX, delay * 2)
