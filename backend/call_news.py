"""The queue of things the voice should tell the owner, one at a time and without talking over anyone."""

from __future__ import annotations

from collections import deque
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any

from .call_floor import Floor

LOOK_EVERY = 0.25
WAIT_AT_MOST = 20.0
TAKEN_WITHIN = 6.0


def _always() -> bool:
    return True


@dataclass
class Item:
    note: Callable[[], str]
    announce: dict[str, Any] | None = None
    wanted: Callable[[], bool] = _always       # asked just before it goes in
    told: Callable[[], None] | None = None
    key: tuple[Any, ...] = ()                  # the same news is not queued twice
    retry: bool = True
    because: int = 0                           # the event in the debug log it comes from
    taken: bool = field(default=False, init=False)


class NewsQueue:
    def __init__(self, floor: Floor, *, give: Callable[[Item, bool], Awaitable[None]], blocked: Callable[[], bool],
                 spawn: Callable[[Coroutine[Any, Any, None]], object], clock: Callable[[], float],
                 sleep: Callable[[float], Awaitable[Any]]) -> None:
        self._floor, self._give, self._blocked, self._spawn = floor, give, blocked, spawn
        self._clock, self._sleep = clock, sleep
        self._items: deque[Item] = deque()
        self._given: Item | None = None     # in the voice's hands, its turn has not ended yet
        self._running = self._closed = False
        self.count = 0

    def put(self, item: Item) -> None:
        if self._closed:
            return
        known = [*self._items, *([self._given] if self._given else [])]
        if item.key and any(item.key == other.key for other in known):
            return
        self._items.append(item)
        if not self._running:
            self._running = True
            self._spawn(self._run())

    def voice_began(self) -> None:
        if self._given is not None:
            self._given.taken = True

    def turn_done(self) -> bool:
        """Was this turn about the news?"""
        item = self._given
        if item is None or not item.taken:
            return False
        self._given = None
        if item.told is not None:
            item.told()
        return True

    def cut(self) -> None:
        if self._given is not None and self._given.taken:
            self._given = None

    def drop(self) -> None:
        self._closed, self._given = True, None
        self._items.clear()

    async def _run(self) -> None:
        try:
            while self._items:
                item = self._items[0]
                try:
                    await self._tell(item)
                finally:            # also after an error: one bad item must not block the rest
                    if self._items and self._items[0] is item:
                        self._items.popleft()
        finally:
            self._running = False

    async def _tell(self, item: Item) -> None:
        for first in (True, False) if item.retry else (True,):
            await self._opening()
            if self._closed or not item.wanted():
                return
            self._given = item
            self.count += 1
            await self._give(item, first)
            if await self._taken_up(item) or self._closed:
                return
            self._given = None

    async def _opening(self) -> None:
        since = self._clock()
        while not self._closed:
            if self._floor.paused or self._blocked():
                since = self._clock()
            elif (self._given is None and self._floor.silent) or self._clock() - since >= WAIT_AT_MOST:
                return
            await self._sleep(LOOK_EVERY)

    async def _taken_up(self, item: Item) -> bool:
        since = self._clock()
        while not item.taken and not self._closed:
            waited = self._clock() - since
            if waited >= WAIT_AT_MOST or (waited >= TAKEN_WITHIN and self._floor.silent):
                return False
            await self._sleep(LOOK_EVERY)
        return item.taken
