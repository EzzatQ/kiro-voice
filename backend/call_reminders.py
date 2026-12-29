"""Voices sometimes say "I sent it" without calling a tool. These notes put that right."""

from __future__ import annotations

import math
import time
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any

from .call_floor import OWNER_PAUSE
from .call_lines import Pieces
from .claims import (ANSWER_CHECKS, ANSWER_WINDOW, NOT_ANSWERED, NOT_BEGUN, NOT_CHECKED, NOT_SENT, SENT_GRACE, SENT_RECENT,
                     claims_check, claims_doing, claims_sent, is_asking)


def _now() -> float:
    """The desk stamps its times with this clock, so they are compared with it and not with the call's own."""
    return time.monotonic()


@dataclass
class _Question:
    task: Any
    news: int
    at: float
    checks: int = 0


@dataclass
class _Turn:
    said: Pieces = field(default_factory=Pieces)
    voiced: bool = False
    done: bool = False
    checked: bool = False


class Reminders:
    def __init__(self, desk: Any, *, note: Callable[[str], Awaitable[None]], busy: Callable[[], bool],
                 spawn: Callable[[Coroutine[Any, Any, None]], object], clock: Callable[[], float],
                 sleep: Callable[[float], Awaitable[Any]]) -> None:
        self._desk, self._note, self._busy, self._spawn = desk, note, busy, spawn
        self._clock, self._sleep = clock, sleep
        self._turn = _Turn()
        self._question: _Question | None = None
        self._noted = False          # the next answer is to an app note, not to the owner
        # A round is what the owner says between two answers.
        self._round = self._reminded = 0
        self._began = -math.inf
        self._spoke_at = -math.inf
        self._answered = self._has_words = False
        self._items: set[str] = set()

    # The owner

    def owner_spoke(self) -> None:
        now = self._clock()
        if not self._round or (self._answered and now - self._spoke_at >= OWNER_PAUSE):
            self._new_round()
        self._spoke_at, self._noted = now, False

    def owner_words(self, item: str) -> None:
        """Transcripts can come after the answer has begun: the first ones still belong to what was heard before it."""
        if item and item in self._items:
            return
        if not self._round or (self._answered and self._has_words):
            self._new_round()
            self._noted = False
        self._has_words = True
        if item:
            self._items.add(item)

    def owner_typed(self) -> None:
        self._new_round()
        self._has_words, self._noted, self._spoke_at = True, False, self._clock()

    def _new_round(self) -> None:
        self._round += 1
        self._began = _now()
        self._answered = self._has_words = False
        self._items.clear()

    # The voice

    def voice_began(self) -> None:
        if self._turn.done:
            self._turn = _Turn()
        self._turn.voiced = self._answered = True

    def voice_words(self, text: str, *, whole: bool, final: bool, item: str) -> None:
        turn = self._turn
        # One vendor sends captions after the turn; those still belong to it.
        if turn.done and (turn.checked or (item and item != turn.said.item)):
            turn = self._turn = _Turn()
        turn.said.add(text, whole=whole, final=final, item=item)
        self._answered = True

    def cut(self) -> None:
        self._turn = _Turn()

    def noted(self) -> None:
        self._noted = True

    def question_told(self, task: Any, news: int) -> None:
        known = self._question
        if known is None or (known.task, known.news) != (task, news):
            self._question = _Question(task, news, _now())
        else:
            known.at = _now()

    def turn_done(self, *, told_news: bool) -> None:
        turn, noted = self._turn, self._noted
        turn.done = self._answered = True
        if turn.voiced:
            self._noted = False
        if not (told_news or noted or self._busy()) and self._round and self._round != self._reminded:
            self._spawn(self._check(turn, self._round, self._clock()))

    async def _check(self, turn: _Turn, round_: int, ended: float) -> None:
        await self._sleep(SENT_GRACE)
        turn.checked = True
        if self._busy() or self._desk.pending is not None or self._round != round_ or self._spoke_at > ended or self._reminded == round_:
            return
        note = self._due(turn.said.text)
        if note:
            self._reminded = round_
            await self._note(note)

    def _due(self, answer: str) -> str:
        if not answer:
            return ""
        asked = self._question
        if asked is not None and self._desk.direct and ((of := self._desk.task(asked.task)) is None or of.target != self._desk.line_key()):
            asked = None        # another one's question: it waits until the owner is back
        if (asked is not None and asked.checks < ANSWER_CHECKS and not is_asking(answer)
                and 0 <= self._began - asked.at <= ANSWER_WINDOW):
            task = self._desk.task(asked.task)
            if task is None or task.status != "question" or task.news != asked.news or task.dismissed:
                return ""
            asked.checks += 1
            return NOT_ANSWERED.format(id=asked.task)
        if self._desk.direct:
            doing = claims_doing(answer) or claims_sent(answer) or claims_check(answer)
            return NOT_BEGUN if doing and not is_asking(answer) and self._long_ago(self._desk.acted_at) else ""
        if claims_sent(answer) and self._long_ago(self._desk.sent_at):
            return NOT_SENT
        if claims_check(answer) and self._long_ago(self._desk.acted_at):
            return NOT_CHECKED
        return ""

    def _long_ago(self, at: float | None) -> bool:
        return not at or (at < self._began and at < _now() - SENT_RECENT)
