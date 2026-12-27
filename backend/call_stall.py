"""Notices a connection that is open but dead, and counts what goes through a call."""

from __future__ import annotations

import logging
import math
from collections.abc import Callable

log = logging.getLogger("kiro-voice")

UNHEARD_SPEECH = 6.0
NO_EVENT_FOR = 15.0
ANSWER_WITHIN = 8.0          # after the owner stopped: vendors send nothing while a long sentence goes on
SPEAKING_AT_MOST = 90.0      # a noisy room sounds like speech without an end
RECOVER_EVERY = 60.0
STATS_EVERY = 60.0
FRAME_GAP = 3.0
BYTES_PER_SECOND = 32000     # PCM16 mono at 16 kHz


class Traffic:
    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self.frames = self.dropped = self.events = self.turns = 0
        self._speech = 0.0
        self._speech_at = -math.inf
        self._event_at = self._stats_at = clock()
        self._frame_at: float | None = None
        self._recovered_at = -math.inf

    def frame(self) -> None:
        now = self._clock()
        if self._frame_at is not None and now - self._frame_at >= FRAME_GAP:
            log.info("call: no sound from the page for %.1f s", now - self._frame_at)
        self._frame_at = now
        self.frames += 1

    def speech(self, pcm: bytes) -> None:
        self._speech += len(pcm) / BYTES_PER_SECOND
        self._speech_at = self._clock()

    def event(self) -> None:
        self.events += 1
        self._speech, self._event_at = 0.0, self._clock()

    def stalled(self) -> bool:
        now = self._clock()
        waited = now - self._event_at
        return (self._speech >= UNHEARD_SPEECH and waited >= NO_EVENT_FOR
                and (now - self._speech_at >= ANSWER_WITHIN or waited >= SPEAKING_AT_MOST)
                and now - self._recovered_at >= RECOVER_EVERY)

    def recovering(self) -> None:
        self._recovered_at, self._speech = self._clock(), 0.0

    def log_stats(self, news: int) -> None:
        now = self._clock()
        if now - self._stats_at < STATS_EVERY:
            return
        self._stats_at = now
        log.info("call: frames=%d dropped=%d events=%d turns=%d news=%d unheard_speech=%.1fs last_event=%.0fs ago",
                 self.frames, self.dropped, self.events, self.turns, news, self._speech, now - self._event_at)
