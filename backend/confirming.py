"""Confirm before sending, in calls from the Kiro Voice page.

What the voice wants to send is planned first: where it goes, every check, and the exact text. With the setting on, that
plan waits on a card, and the owner's press on Send carries it out as it stands. The voice's tool call is never run again.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from typing import Any

from .crew import CrewError
from .drafts import Draft, Drafts
from .prompts import fence

log = logging.getLogger("kiro-voice")

MOST = 3
EVENT = "[SESSION EVENT]"
SHOWN = 300
BY_HAND: ContextVar[bool] = ContextVar("by_hand", default=False)     # the owner pressed or typed it on the page: that is their press already
NEW = "new:"                    # before the title of a session that does not exist yet, in place of its key

RULE = ("The owner wants to confirm every message on the screen before it goes out. start_task and send_to_task therefore only put it on their screen; it goes out when they press Send. "
        "Only they can press it: a spoken 'yes' or 'send it' does not send it, so say that they must press Send. Call the tool all the same, at once, and do not ask 'shall I send it?' first. Say that something waits for "
        "their press, and say that it was sent only after a [SESSION EVENT] told you so. When they want it worded differently, call the tool again with the whole new text: it takes the place of "
        "the old one. When they do not want it any more, call drop_unsent.")
NOT_SENT = {"status": "not sent yet: it waits on the owner's screen until they press Send",
         "say": "Say in one short sentence that it is on their screen and that they must press Send. Never that it was sent, passed on or started."}
NOT_BEGUN = {"status": "not begun yet: it waits on the owner's screen until they press Send",
                "say": "Say in one short sentence, as yourself, that you begin as soon as they press Send on the screen. Never that you are on it."}
DROP_TOOL: dict[str, Any] = {
    "name": "drop_unsent", "description": "Take a message off the owner's screen that waits for their press on Send, so that it never goes out. Call it when the owner does not want to send it after all.",
    "parameters": {"type": "object", "properties": {"which": {"type": "string", "description": "The name of the session or Bot it is for. Leave it out to drop all that wait for a press."}}}}

Go = Callable[[Any], Awaitable[dict[str, Any]]]


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def waits_for_press(result: dict[str, Any]) -> bool:
    return result.get("status") in (NOT_SENT["status"], NOT_BEGUN["status"])


class Confirming:
    """The part of the Orchestrator that lets a message wait for the owner's press."""

    def _confirming(self, sleep: Callable[[float], Awaitable[None]]) -> None:
        self.page_says: Callable[[dict[str, Any]], Awaitable[Any]] | None = None    # set by the call: an event for the page
        self._drafts = Drafts(self._to_page, clock=self._clock, sleep=sleep, lapsed=self._lapsed)
        self._while_away: list[str] = []        # what became of drafts while the line was broken

    @property
    def confirm_first(self) -> bool:
        return self._settings.get_config()["confirmBeforeSending"]

    @property
    def pending(self) -> Draft | None:
        return self._drafts.first

    async def _to_page(self, event: dict[str, Any]) -> None:
        if self.page_says is None:
            return
        try:
            await self.page_says(event)
        except Exception as exc:        # a page that went away must not turn a sent message into a failed one
            log.warning("desk: event %s did not reach the page (%s)", event.get("t"), type(exc).__name__)

    def unsent(self) -> str:
        """For the voice when a conversation with the voice service begins: the rule, and what waits."""
        if not self.confirm_first:
            return ""
        rows = [f"{d.title}: {' '.join(d.data[1].split())[:SHOWN]}" for d in self._drafts.all]
        return "\n".join([RULE, *(["These wait for the owner's press now:\n" + fence("\n".join(rows), 1500)] if rows else []), *self._while_away])

    async def _send_or_wait(self, key: str, title: str, said: str, text: str, go: Go, *, before: Any = None, approval: bool = False) -> dict[str, Any]:
        """*go* sends *text*, which is what the card shows; *said* is it without the transcript. *before* is how the session stood a moment ago."""
        if BY_HAND.get() or not self.confirm_first:
            return await go(before)
        await self._drafts.drop_expired()
        waits = NOT_BEGUN if self.direct and key == self.line_key() else NOT_SENT
        old = next((d for d in self._drafts.all if d.key == key), None)
        if old is not None and _norm(old.data[1]) == _norm(said):
            return dict(waits)
        if old is None and len(self._drafts) >= MOST:
            return {"error": f"{MOST} messages wait for the owner's press already, and this one was not added", "say": "Ask the owner to press Send or Cancel on them first."}
        if old is not None:
            self._drafts.take(old)
            await self._to_page({"t": "pending_cleared", "pendingId": old.id, "reason": "replaced"})
        await self._drafts.add(key, title, text, data=(go, said), targetPendingApproval=approval, **({"newSession": True} if key.startswith(NEW) else {}))
        if old is None:
            return dict(waits)
        return {**waits, "took_the_place_of": fence(old.data[1], SHOWN),
                "note": "Only the new text goes out. If the owner wants both, call the tool again with both in one text."}

    # The owner

    async def confirm(self, draft_id: Any, nonce: Any) -> dict[str, Any]:
        """Only for the owner's page: the voice has no tool for this and never sees the code."""
        draft = await self._drafts.pressed(draft_id, nonce)
        if isinstance(draft, str):
            return {"ok": False, "error": draft}
        self._drafts.take(draft)        # before anything is awaited, so a second press finds nothing
        try:
            out = await draft.data[0](None)
        except CrewError as exc:
            out = {"error": exc.brief()}
        except Exception as exc:
            log.exception("a confirmed message was not sent")
            out = {"error": type(exc).__name__}
        if problem := out.get("error"):
            await self._to_page({"t": "pending_cleared", "pendingId": draft.id, "reason": "failed"})
            await self._to_page({"t": "error", "message": f"Not sent to {draft.title}: {problem}", "code": "gateway_error"})
            await self._heard_of(draft, f"The owner pressed Send, but the message to '{draft.title}' did not go out: {problem}.",
                                 "Say so in one short sentence, and do not try again unless the owner asks.")
        else:
            self.sent_at = self.acted_at = time.monotonic()
            await self._to_page({"t": "sent", "pendingId": draft.id, "title": draft.title})
            task = f" It is task {out['task_id']}." if out.get("task_id") else ""
            later = " It is still busy, so the message waits there until its current work is done." if str(out.get("status")).startswith("queued") else ""
            await self._heard_of(draft, f"The owner pressed Send, and the message to '{draft.title}' went out.{task}{later}",
                                 "Say one or two words, such as 'sent', or nothing if you are in the middle of something. Do not send it again.")
        await self._drafts.show()
        await self._push()
        return {"ok": not problem, **({"error": "gateway_error"} if problem else {})}

    async def reject(self, draft_id: Any) -> dict[str, Any]:
        draft = await self._drafts.withdraw(draft_id, "rejected")
        if draft is not None:
            await self._heard_of(draft, f"The owner pressed Cancel: the message to '{draft.title}' was not sent.",
                                 "Say 'okay' or ask in a few words what should be different. Do not send it again unless they ask.")
        return {"ok": draft is not None}

    async def _lapsed(self, draft: Draft) -> None:
        await self._heard_of(draft, f"The message to '{draft.title}' waited two minutes for the owner's press and was dropped. It was not sent.",
                             "Say so in one short sentence, and offer to put it on the screen again.")

    async def _heard_of(self, draft: Draft, what: str, how: str) -> None:
        """For whoever speaks now, also when the owner has moved on: they pressed it a moment ago."""
        if self.tell_voice is not None:
            as_me = " That is you: speak of it as your own work, such as 'I am on it' once it went out." if self.direct and draft.key == self.line_key() else ""
            await self.tell_voice(f"{EVENT} {what} {how}{as_me}")
        else:
            self._while_away = [*self._while_away, what][-MOST:]

    # The line

    def _line_is_gone(self, keep: bool) -> None:
        self.page_says = None
        self._while_away = []
        if not keep:
            self._drafts.take_all()

    async def _line_is_back(self, goes_on: bool) -> None:
        self._while_away = []       # the voice has it from its instructions
        if not goes_on:
            self._drafts.take_all()
        await self._drafts.drop_expired()
        await self._drafts.show()

    # The tool

    async def _t_drop_unsent(self, args: dict[str, Any]) -> dict[str, Any]:
        await self._drafts.drop_expired()
        want = _norm(str(args.get("which") or ""))
        chosen = [d for d in self._drafts.all if not want or want in _norm(d.title) or _norm(d.title) in want or want == d.key]
        if not chosen:
            waiting = [d.title for d in self._drafts.all]
            return {"error": "nothing with that name waits for a press" if waiting else "nothing waits for a press", **({"waiting": waiting} if waiting else {}),
                    "say": "Say so. What was sent already can only be stopped, or taken back while it is queued."}
        for draft in chosen:
            await self._drafts.drop(draft, "cancelled")
        return {"status": "dropped, and it never goes out", "dropped": [d.title for d in chosen], "still_waiting": len(self._drafts),
                "say": "Say in a few words that it was not sent."}
