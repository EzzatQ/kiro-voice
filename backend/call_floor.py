"""Who has the floor in a call right now: the owner, the voice, or nobody."""

from __future__ import annotations

import math
from array import array
from collections.abc import Callable

LOUD = 700
OWNER_PAUSE = 1.2      # shorter than this, the owner may only be taking a breath
HEARING = 0.8


def is_speech(pcm: bytes) -> bool:
    samples = array("h", pcm)[::4]
    return bool(samples) and math.sqrt(sum(s * s for s in samples) / len(samples)) > LOUD


class Floor:
    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self.paused = False
        self.audible = False       # the page still plays the voice
        self.answering = False     # from the first sound of an answer until the turn ends
        self.owner_came = False    # the owner said or typed something in this call
        self._spoke_at = -math.inf
        self.active_at = clock()   # the last sign of life from either side

    def touch(self) -> None:
        self.active_at = self._clock()

    def owner_spoke(self, *, active: bool = True) -> None:
        self.owner_came = True
        self._spoke_at = self._clock()
        if active:
            self.touch()

    def voice_sounds(self) -> None:
        self.answering = self.audible = True
        self.touch()

    @property
    def hearing(self) -> bool:
        return self._clock() - self._spoke_at < HEARING

    @property
    def silent(self) -> bool:
        return not self.answering and not self.audible and self._clock() - self._spoke_at >= OWNER_PAUSE
