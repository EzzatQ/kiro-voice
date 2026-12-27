"""Books the minutes and the vendor's usage reports of one call."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from . import metering
from .settings import Settings

log = logging.getLogger("kiro-voice")

LOGGED_REPORTS = 2
LOGGED_LENGTH = 1500


def _numbers(value: Any) -> Any:
    """The report without any text in it."""
    if isinstance(value, dict):
        found = {str(name)[:60]: kept for name, part in value.items() if (kept := _numbers(part)) is not None}
        return found or None
    if isinstance(value, list):
        return [kept for part in value if (kept := _numbers(part)) is not None] or None
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


class Usage:
    """`model` is the usage key; empty for the test mode, which costs nothing and is not counted."""

    def __init__(self, settings: Settings, provider: str, model: str, clock: Callable[[], float]) -> None:
        self._settings, self._provider, self._model, self._clock = settings, provider, model, clock
        self._since: float | None = clock()     # None while no connection is open
        self._last: dict[str, Any] | None = None
        self._reports = 0

    def _record(self, change: Callable[[metering.Meter, str], object]) -> None:
        try:
            self._settings.record(change)
        except Exception as exc:  # a full disk must not end the call
            log.warning("usage: not saved (%s)", type(exc).__name__)

    def session(self) -> None:
        self._since = self._clock()
        if self._model:
            self._record(lambda meter, day: meter.session(day, self._model))

    def rest(self) -> None:
        self.minutes()
        self.turn_over()
        self._since = None

    def go_on(self) -> None:
        if self._since is None:
            self._since = self._clock()

    def minutes(self) -> None:
        now = self._clock()
        if self._since is None:
            return
        amount, self._since = (now - self._since) / 60, now
        if self._model and amount > 0:
            self._record(lambda meter, day: meter.minutes(day, self._model, amount))

    def report(self, report: Any) -> None:
        if not self._model or not isinstance(report, dict):
            return
        self._reports += 1
        if self._reports <= LOGGED_REPORTS:
            log.info("usage report from %s: %s", self._provider, json.dumps(_numbers(report))[:LOGGED_LENGTH])
        if self._provider == "gemini":
            self._last = report     # repeated and growing during a turn: only the last one counts
        elif self._provider == "openai":
            self.tokens(self._model, metering.openai_counts(report))
        elif self._provider == "nova":
            self.tokens(self._model, metering.nova_counts(report))
        else:
            self._record(lambda meter, day: meter.reported(day, self._model, report))

    def turn_over(self) -> None:
        last, self._last = self._last, None
        if last is not None:
            self.tokens(self._model, metering.gemini_counts(last))

    def tokens(self, model: str, counts: dict[str, Any]) -> None:
        self._record(lambda meter, day: meter.tokens(day, model, counts))
