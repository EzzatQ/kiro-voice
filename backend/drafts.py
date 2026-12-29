"""Messages that wait for the owner's press on Send.

The press needs a one-time code that goes to the page and to nobody else: the voice has no way to press for the owner.
"""

from __future__ import annotations

import asyncio
import hmac
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

TTL = 120.0


def _same(given: Any, expected: str) -> bool:
    if not isinstance(given, str):
        return False
    return hmac.compare_digest(given.encode("utf-8", "surrogatepass"), expected.encode())


@dataclass
class Draft:
    id: str
    nonce: str = field(repr=False)
    key: str
    title: str
    text: str = field(repr=False)
    made: float
    card: dict[str, Any] = field(repr=False)            # what the page shows beside the text
    data: Any = field(default=None, repr=False)         # for whoever carries it out
    timer: asyncio.Task[None] | None = field(default=None, repr=False)


class Drafts:
    """The page shows the oldest one, and how many come after it."""

    def __init__(self, show: Callable[[dict[str, Any]], Awaitable[Any]], *, clock: Callable[[], float], sleep: Callable[[float], Awaitable[Any]],
                 lapsed: Callable[[Draft], Awaitable[Any]] | None = None) -> None:
        self._show, self._clock, self._sleep, self._lapsed = show, clock, sleep, lapsed
        self._all: list[Draft] = []

    def __len__(self) -> int:
        return len(self._all)

    @property
    def all(self) -> list[Draft]:
        return list(self._all)

    @property
    def first(self) -> Draft | None:
        return self._all[0] if self._all else None

    def expired(self, draft: Draft) -> bool:
        return self._clock() - draft.made >= TTL

    async def add(self, key: str, title: str, text: str, *, data: Any = None, **card: Any) -> Draft:
        """In place before anything is awaited: two calls at once must not both find it free."""
        draft = Draft(secrets.token_hex(8), secrets.token_urlsafe(24), key, title, text, self._clock(), card, data)
        self._all.append(draft)
        draft.timer = asyncio.create_task(self._expire_later(draft))
        await self.show()
        return draft

    async def show(self) -> None:
        if (draft := self.first) is not None:
            await self._show({"t": "pending", "pendingId": draft.id, "nonce": draft.nonce, "title": draft.title, "text": draft.text,
                              "ttl": max(0, int(TTL - (self._clock() - draft.made))), **draft.card,
                              **({"behind": len(self._all) - 1} if len(self._all) > 1 else {})})

    def take(self, draft: Draft) -> bool:
        if draft not in self._all:
            return False
        self._all.remove(draft)
        if draft.timer is not None and draft.timer is not asyncio.current_task():
            draft.timer.cancel()
        return True

    def take_all(self) -> list[Draft]:
        return [draft for draft in self.all if self.take(draft)]

    async def drop(self, draft: Draft, reason: str) -> bool:
        if not self.take(draft):
            return False
        await self._show({"t": "pending_cleared", "pendingId": draft.id, "reason": reason})
        await self.show()
        if reason == "expired" and self._lapsed is not None:
            await self._lapsed(draft)
        return True

    async def drop_expired(self) -> None:
        for draft in self.all:
            if self.expired(draft):
                await self.drop(draft, "expired")

    async def withdraw(self, draft_id: Any, reason: str) -> Draft | None:
        await self.drop_expired()
        draft = next((d for d in self._all if _same(draft_id, d.id)), None)
        return draft if draft is not None and await self.drop(draft, reason) else None

    async def pressed(self, draft_id: Any, nonce: Any) -> Draft | str:
        """The draft whose code this is, or what is wrong. It is still in place: take it before anything is awaited."""
        if not self._all:
            return "no_pending"
        draft = next((d for d in self._all if _same(draft_id, d.id)), None)
        if draft is None or not _same(nonce, draft.nonce):
            return "bad_nonce"
        if self.expired(draft):
            await self.drop(draft, "expired")
            return "expired"
        return draft

    async def _expire_later(self, draft: Draft) -> None:
        await self._sleep(TTL)
        await self.drop(draft, "expired")
