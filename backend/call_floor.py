"""Who has the floor in a call right now: the owner, the voice, or nobody."""

from __future__ import annotations

import math
from array import array
from collections import deque
from collections.abc import Callable

LOUD = 700
OWNER_PAUSE = 1.2      # shorter than this, the owner may only be taking a breath
HEARING = 0.8
OVER_FRAMES, OVER_AMONG = 3, 5     # so many frames of speech among the last ones: somebody talks over the voice
OVER_AFTER = 0.5       # speech this soon after the voice began is the end of the question
NOISE_AFTER, NOISE_GAP = 60.0, 5.0     # loud for this long without one word heard: a street, not the owner


def is_speech(pcm: bytes) -> bool:
    samples = array("h", pcm)[::4]
    return bool(samples) and math.sqrt(sum(s * s for s in samples) / len(samples)) > LOUD


class Floor:
    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self.paused = False
        self._audible = self._answering = False
        self._audible_since = -math.inf
        self.din = False            # loud all the time; ends with a second of quiet
        self._over: deque[bool] = deque(maxlen=OVER_AMONG)
        self.owner_came = False    # the owner said or typed something in this call
        self._spoke_at = self._loud_since = self._words_at = -math.inf
        self._busy_at = clock()    # when the voice, a tool or a pause last held the floor
        self.active_at = clock()   # the last sign of life from either side

    @property
    def audible(self) -> bool:
        """The page still plays the voice."""
        return self._audible

    @audible.setter
    def audible(self, on: bool) -> None:
        if self._audible:
            self.busy()
        elif on:
            self._audible_since = self._clock()
            self._over.clear()
        self._audible = on

    @property
    def answering(self) -> bool:
        """From the first sound of an answer until the turn ends."""
        return self._answering

    @answering.setter
    def answering(self, on: bool) -> None:
        if self._answering:
            self.busy()
        self._answering = on

    def touch(self) -> None:
        self.active_at = self._clock()

    def busy(self) -> None:
        self._busy_at = self._clock()

    def owner_spoke(self, *, active: bool = True) -> None:
        now = self._clock()
        if now - self._spoke_at >= NOISE_GAP:
            self._loud_since = now
        self.owner_came = True
        self._spoke_at = now
        if active:
            self.touch()

    def somebody_speaks(self) -> None:
        """Perhaps the owner: with the voice filter it takes a moment to know. Nothing may start meanwhile, but it is no sign of life yet."""
        self._spoke_at = self._clock()

    def frame(self, speech: bool) -> bool:
        """Does the owner talk over the voice, as far as the sound tells? A cough or a click is shorter."""
        self.din = self.din and self.quiet_for < 1
        if not self.audible:
            self._over.clear()      # it was cut off: what the owner still says is over nothing
        self._over.append(speech and not self.din and self.audible and self._clock() - self._audible_since >= OVER_AFTER)
        return not self.din and sum(self._over) >= OVER_FRAMES

    @property
    def quiet_for(self) -> float:
        return self._clock() - self._spoke_at

    def owner_words(self) -> None:
        self.owner_came = True
        self._words_at = self._clock()

    def voice_sounds(self) -> None:
        self.answering = self.audible = True
        self.touch()

    @property
    def hearing(self) -> bool:
        return self._clock() - self._spoke_at < HEARING

    @property
    def talked_over(self) -> bool:
        """The owner spoke while the page played the rest of an answer that is complete."""
        return self.audible and not self.answering and self._spoke_at - self._audible_since >= OVER_AFTER

    @property
    def silent(self) -> bool:
        return not self.answering and not self.audible and self._clock() - self._spoke_at >= OWNER_PAUSE

    @property
    def _noise(self) -> bool:
        return self._spoke_at - max(self._loud_since, self._words_at) > NOISE_AFTER

    @property
    def free(self) -> bool:
        """As `silent`, but noise around the owner does not count as speech."""
        return not self.answering and not self.audible and (self._noise or self.silent)

    @property
    def since_words(self) -> float:
        return self._clock() - self._words_at

    @property
    def resting_since(self) -> float:
        return max(self._busy_at, self._words_at, -math.inf if self._noise else self._spoke_at)
