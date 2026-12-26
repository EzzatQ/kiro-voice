"""Follows the one session a Talk call is about and tells what happens in it."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from .live import same_reply

log = logging.getLogger("kiro-voice")

LOOK_EVERY = 2.5
MAX_FAILED = 3
PICKUP_WITHIN = 45.0
READ_LIMIT = 3


@dataclass(frozen=True)
class News:
    kind: Literal["done", "approval", "error"]
    title: str = ""
    text: str = ""
    again: bool = False   # already given to the voice once


class Crew(Protocol):
    async def get_slot(self, key: str, limit: int) -> dict[str, Any]: ...


@dataclass(frozen=True)
class _Look:
    title: str
    running: bool
    approval: bool
    queued: bool
    total: int | None
    reply: str
    error: str

    @classmethod
    def of(cls, row: dict[str, Any]) -> _Look:
        total = row.get("total")
        return cls(
            title=str(row.get("title") or ""),
            running=bool(row.get("running")),
            approval=bool(row.get("pending_approval")),
            queued=bool(row.get("queue_len")),
            total=total if type(total) is int else None,
            reply=str(row.get("last_assistant") or ""),
            error=str(row.get("last_error") or ""),
        )

    @property
    def idle(self) -> bool:
        return not (self.running or self.approval or self.queued)


@dataclass
class _Watch:
    """What is known about the watched session. A new watch gets a new object, so an old loop notices it is over."""

    key: str
    task: asyncio.Task[None] | None = None
    telling: bool = False
    fresh: bool = True              # no look yet
    awaited: bool = False
    prompts: int = 0
    asked_at: float = 0.0
    asked_total: int | None = None
    failed: int = 0
    running: bool = False           # at the last look
    ran: bool = False               # seen running since the last prompt or the last result
    approval: bool = False
    error: str = ""
    known: str | None = None        # the reply the owner knows; None: not learned yet
    total: int | None = None        # message count at the last result


class SessionWatch:
    def __init__(self, crew: Crew, *, tell: Callable[[News], Awaitable[None]],
                 sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._crew, self._tell, self._sleep, self._clock = crew, tell, sleep, clock
        self._watch: _Watch | None = None
        self.polls = 0

    @property
    def active(self) -> bool:
        return self._watch is not None

    @property
    def working(self) -> bool:
        w = self._watch
        return w is not None and (w.awaited or w.running)

    def follow(self, key: str) -> None:
        if self._watch is not None and self._watch.key == key:
            return
        self.stop()
        watch = self._watch = _Watch(key)
        watch.task = asyncio.create_task(self._run(watch))

    def expect(self, key: str, total: int | None) -> None:
        self.follow(key)
        w = self._watch
        if w is None or w.awaited:
            return
        w.awaited, w.asked_at, w.asked_total = True, self._clock(), total
        w.prompts += 1
        w.ran, w.failed = False, 0

    def stop(self) -> None:
        w, self._watch = self._watch, None
        # While news is being told, the loop ends by itself afterwards: cancelling would cut off the teller.
        if w is not None and w.task is not None and not w.telling:
            w.task.cancel()

    async def _run(self, w: _Watch) -> None:
        while self._watch is w:
            await self._sleep(LOOK_EVERY)
            if self._watch is not w:
                return
            prompts = w.prompts
            look = await self._read(w.key)
            if self._watch is not w:
                return
            if prompts != w.prompts:
                continue  # the read began before the prompt was sent and says nothing about it
            for news in self._failed(w) if look is None else self._judge(w, look):
                await self._give(w, news)
                if self._watch is not w:
                    return

    async def _read(self, key: str) -> _Look | None:
        self.polls += 1
        try:
            return _Look.of(await self._crew.get_slot(key, READ_LIMIT))
        except asyncio.CancelledError:
            task = asyncio.current_task()
            if task is not None and task.cancelling():
                raise
            why = "CancelledError"  # something inside the read was cancelled, not this loop
        except Exception as exc:
            why = type(exc).__name__
        log.debug("session watch: read failed (%s)", why)
        return None

    async def _give(self, w: _Watch, news: News) -> None:
        w.telling = True
        try:
            await self._tell(news)
        except Exception as exc:
            log.warning("session watch: telling %s failed (%s)", news.kind, type(exc).__name__)
        finally:
            w.telling = False

    def _failed(self, w: _Watch) -> list[News]:
        if not w.awaited:
            return []
        w.failed += 1
        if w.failed < MAX_FAILED:
            return []
        w.awaited, w.failed = False, 0
        return [News("error", text="The session could not be read, so its result is not known.")]

    def _judge(self, w: _Watch, look: _Look) -> list[News]:
        fresh, w.fresh = w.fresh, False
        w.failed, w.running = 0, look.running
        w.ran = w.ran or look.running
        new_error = look.error if look.error != w.error else ""
        new_approval = look.approval and not w.approval
        w.error, w.approval = look.error, look.approval
        if fresh:
            w.total = look.total
            if not w.awaited:
                w.known = "" if look.running else look.reply
                return []

        news: list[News] = []
        if new_error:
            w.awaited = False
            if look.idle:
                w.ran, w.total = False, look.total
            news.append(News("error", look.title, new_error))
        if new_approval:
            news.append(News("approval", look.title))
        if new_error or not look.idle:
            return news

        if self._finished(w, look):
            w.awaited = w.ran = False
            w.known, w.total = look.reply, look.total
            return [News("done", look.title, look.reply)]
        if w.known is None:
            w.known = look.reply
        if not w.ran or w.total is None:
            w.total = look.total
        if w.awaited and not w.ran and self._clock() - w.asked_at >= PICKUP_WITHIN:
            w.awaited = False
        return []

    @staticmethod
    def _finished(w: _Watch, look: _Look) -> bool:
        if w.awaited and (w.ran or _rose(w.asked_total, look.total, 2)):
            return True
        if w.known is not None and look.reply and not _same(w.known, look.reply):
            return True
        return w.ran and _rose(w.total, look.total, 1)


def _rose(before: int | None, now: int | None, by: int) -> bool:
    return before is not None and now is not None and now - before >= by


def _same(a: str, b: str) -> bool:
    """The session list shows only the start of a reply; that and the full text are one reply."""
    return a == b or same_reply(a, b) or same_reply(b, a)
