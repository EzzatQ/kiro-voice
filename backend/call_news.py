"""What the voice should tell the owner, and when: never over anyone, and nothing new before the subject is over.

News about the subject the owner is on comes at the next pause. News about any other one waits for "next", for the owner
to go there, or for a rest in which nobody speaks and no tool runs. "Stay on this" stops that rest from counting, and so does being put through to somebody.
"""

from __future__ import annotations

import math
import re
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any

from .call_floor import Floor
from .call_lines import Pieces

LOOK_EVERY = 0.25
WAIT_AT_MOST = 20.0
TAKEN_WITHIN = 6.0
GREETED = 2.0               # the owner is back and the voice has said so: news that comes at once cuts that short with Nova
REST = 8.0                  # nobody speaks and no tool runs for this long: the subject is over
REST_AFTER_ASKING = 20.0    # the voice has just asked something: the owner may be thinking
OWN_AFTER_ASKING = 10.0      # the same, before more news on the subject the question was about
HEARD_AFTER = 2.0           # seconds of speech; a shorter turn was no news
NAMES_ENOUGH = 3            # words of the news that the voice said: then it was the news
PLAYED_TO = 1.0             # an interruption this close to the end took nothing away
PLAYED_WITHIN = 5.0
LOST_AFTER = 90.0           # a turn that never ends
SOUND_AGAIN = 60.0
VOICE_BYTES = 48_000        # a second of the voice: 24 kHz, 16 bit

BUSY, ASKED, RESTING, STAY = "busy", "asked", "rest", "stay"
_WORD = re.compile(r"[^\W_]+")


def _always() -> bool:
    return True


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if len(w) >= 5 or w.isdigit()}


@dataclass
class Item:
    note: Callable[[], str]
    announce: dict[str, Any] | None = None
    wanted: Callable[[], bool] = _always       # asked just before it goes in
    told: Callable[[], None] | None = None
    doubted: Callable[[], bool] | None = None  # it may not have arrived: is it told once more?
    spared: Callable[[], None] | None = None   # the owner put it off
    topic: str | None = None                   # None: belongs to the call itself, whatever the subject
    title: str = ""
    rank: Callable[[], int] = lambda: -1       # lower ones first
    approval: Callable[[], bool] = lambda: False
    retry: bool = True
    because: Callable[[], int] = lambda: 0      # the event in the debug log it comes from
    # for `note`
    moves: bool = field(default=False, init=False)      # it changes the subject
    others: int = field(default=0, init=False)          # how many more subjects wait
    # while it waits
    tries: int = field(default=0, init=False)
    due_at: float | None = field(default=None, init=False)
    after_turn: bool = field(default=False, init=False)  # it was cut off: first the voice answers the owner
    put_at: float = field(default=0.0, init=False)
    sounded_at: float | None = field(default=None, init=False)
    more: bool = field(default=False, init=False)       # something new came there while it waits


@dataclass
class _Telling:
    """An item in the voice's hands."""
    item: Item
    text: str
    at: float
    back: tuple[str | None, str]    # the subject before it
    began: float | None = None
    seconds: float = 0.0
    over_at: float | None = None
    taken: bool = False
    said: Pieces = field(default_factory=Pieces)
    owner_said: bool = False


class NewsQueue:
    def __init__(self, floor: Floor, *, give: Callable[[Item, str, bool], Awaitable[None]], blocked: Callable[[], bool],
                 spawn: Callable[[Coroutine[Any, Any, None]], object], clock: Callable[[], float],
                 sleep: Callable[[float], Awaitable[Any]], busy: Callable[[], bool] = lambda: False,
                 asked: Callable[[], bool] = lambda: False,
                 cue: Callable[[list[Item], bool], Awaitable[None]] | None = None,
                 changed: Callable[[], Awaitable[None]] | None = None, on_line: Callable[[], str] = lambda: "") -> None:
        self._floor, self._give, self._blocked, self._spawn = floor, give, blocked, spawn
        self._clock, self._sleep, self._busy, self._asked, self._cue = clock, sleep, busy, asked, cue
        self._changed, self._on_line = changed, on_line
        self._items: list[Item] = []
        self._telling: _Telling | None = None
        self._put_off: _Telling | None = None    # cut off just now, so "stay on this" can still mean it
        self._rest: _Telling | None = None       # what the voice said since it was cut off: perhaps the rest of it
        self._running = self._closed = self._next = False
        self._answered = False                   # the voice spoke since it was cut off
        self._back_at: float | None = None       # the owner came back to Kiro Voice: what waited comes once the voice has greeted them
        self._spoke = self._greeted = False
        self.topic: str | None = None            # None: nobody has begun one yet
        self.title = ""
        self.staying = False
        self.count = 0

    # What waits

    def put(self, item: Item) -> None:
        if self._closed:
            return
        same = next((other for other in self._items if item.topic is not None and item.topic == other.topic), None)
        if same is not None:        # it tells everything that is new there
            same.more = True
            if item.approval():
                same.put_at, same.sounded_at = self._clock(), None
            return
        item.put_at = self._clock()
        self._items.append(item)
        self._start()

    def _start(self) -> None:
        if not self._running and not self._closed:
            self._running = True
            self._spawn(self._run())

    def _waiting(self) -> list[Item]:
        self._items = [item for item in self._items if item.wanted()]
        return sorted(self._items, key=lambda item: (item.rank(), item.put_at))

    def _own(self, item: Item) -> bool:
        if line := self._on_line():     # whatever was told there on request: the one on the line stays the subject
            return item.topic in (None, line)
        return item.topic is None or item.topic == self.topic or (self.topic is None and not self._floor.owner_came)

    # What the owner wants

    def go_on(self) -> bool:
        """"Next": the subject is over. Is there another?"""
        self.staying, self._put_off = False, None
        self._next = bool(self._waiting())
        return self._next

    def take(self, topic: str | None = None) -> str:
        """The next update for a voice that asks for it, or the one about *topic*; "" if none waits."""
        waiting = [item for item in self._waiting() if item.topic is not None and topic in (None, item.topic)]
        if self._telling is not None and not self._telling.taken and topic in (None, self._telling.item.topic):
            return self._telling.text
        if not waiting or self._telling is not None:
            return ""
        waiting.sort(key=lambda item: self._own(item) and topic is None)    # "next" is something else, if there is any
        return self._begin(waiting[0])

    def stay(self) -> bool:
        """"Stay on this". Also when the voice has just begun on the next subject: then that one waits again."""
        self.staying, self._next, self._rest = True, False, None
        now = self._put_off or (self._telling if self._telling and self._telling.item.moves else None)
        self._put_off = None
        if now is None:
            return False
        if self._telling is now:
            self._telling = None
        self.topic, self.title = now.back
        if now.item.spared is not None:
            now.item.spared()
        now.item.after_turn, now.item.due_at, now.item.tries = False, None, 0
        self.put(now.item)
        return True

    def move(self, topic: str, title: str) -> None:
        """The owner went to this subject."""
        if topic != self.topic:
            self.staying = self._next = False
            self._put_off = None
        self.topic, self.title = topic, title

    def leave(self) -> None:
        """The owner went to no subject in particular."""
        if self.topic is not None:
            self.staying = self._next = False
            self._put_off = None
        self.topic, self.title = None, ""

    def came_back(self) -> None:
        """The owner left the one on the line. What waited meanwhile need not wait for a rest as well."""
        self._back_at, self._spoke, self._greeted = self._clock(), False, False

    def _welcome(self, now: float) -> bool:
        return self._back_at is not None and (
            (self._greeted and now - self._floor.resting_since >= GREETED) or now - self._back_at >= TAKEN_WITHIN) and not (self._asked() or self._busy())

    # What happens in the call

    def voice_began(self) -> None:
        if self._telling is not None:
            self._telling.taken = True

    def voice_sound(self, size: int) -> None:
        now = self._telling
        self._answered, self._spoke = now is None, True
        if self._rest is not None:
            self._rest.began = self._rest.began if self._rest.began is not None else self._clock()
            self._rest.seconds += size / VOICE_BYTES
        if now is not None and now.over_at is None:
            now.began = now.began if now.began is not None else self._clock()
            now.seconds += size / VOICE_BYTES

    def voice_words(self, text: str, **how: Any) -> None:
        if self._telling is not None:
            self._telling.said.add(text, **how)
        elif self._rest is not None and self._rest.began is not None:       # before its sound: the late caption of what was cut off
            self._rest.said.add(text, **how)

    def owner_words(self) -> None:
        if self._telling is not None:
            self._telling.owner_said = True
        self._rest_told()       # what the voice says from here on answers something else

    def turn_done(self) -> bool:
        """Was this turn about the news?"""
        now = self._telling
        self._greeted = self._spoke
        if now is None or now.began is None:
            if self._answered:
                if self._rest is not None and self._rest.began is not None:
                    self._rest.over_at = self._clock()
                for item in self._items:
                    item.after_turn = False
                self._put_off = None
            return False
        if now.over_at is None:
            now.over_at = self._clock()
            if not self._floor.audible:
                self._judge(now)
        return True

    def played(self) -> None:
        if self._telling is not None and self._telling.over_at is not None:
            self._judge(self._telling)

    def cut(self, at: float | None = None) -> None:
        """*at*: when the sound stopped, if that was before now."""
        now, rest, stopped = self._telling, self._rest, self._clock() if at is None else at
        if rest is not None and rest.began is not None and (rest.over_at is None or stopped - rest.began < rest.seconds - PLAYED_TO):
            self._rest = self._since(rest)      # the rest was cut off as well
        if now is None or not now.taken:
            return
        if now.over_at is not None and now.began is not None and stopped - now.began >= now.seconds - PLAYED_TO:
            self._judge(now)
            return
        self._doubt(now, cut=True)

    def drop(self) -> None:
        self._closed, self._telling, self._rest = True, None, None
        self._items.clear()

    # Was it heard?

    def _judge(self, now: _Telling) -> None:
        long_enough = now.seconds >= HEARD_AFTER and not now.owner_said
        if not long_enough and len(_words(now.said.text) & _words(now.text)) < NAMES_ENOUGH:
            self._doubt(now)
            return
        self._telling = None
        if now.item.told is not None:
            now.item.told()

    def _doubt(self, now: _Telling, *, cut: bool = False) -> None:
        self._telling, self._answered = None, False
        if cut and now.item.moves:
            self._put_off = now
        if now.item.doubted is not None and now.item.doubted():
            now.item.after_turn, now.item.due_at, now.item.more = cut, None, False
            self.put(now.item)
            self._rest = self._since(now) if cut and now.item in self._items else None

    def _since(self, now: _Telling) -> _Telling:
        return _Telling(now.item, now.text, self._clock(), now.back)

    def _rest_told(self, item: Item | None = None) -> bool:
        """It was cut off, the owner let the voice go on, and it told the rest: that was heard, and is not told again."""
        rest = self._rest
        if rest is None or rest.over_at is None or item not in (None, rest.item):
            return False
        self._rest = None
        if rest.item not in self._items or rest.item.more or len(_words(rest.said.text) & _words(rest.text)) < NAMES_ENOUGH:
            return False
        self._items = [other for other in self._items if other is not rest.item]
        if rest.item.told is not None:
            rest.item.told()
        return True

    # Telling

    async def _run(self) -> None:
        try:
            while not self._closed and (self._items or self._telling is not None):
                before = len(self._items)
                try:
                    await self._look()
                except Exception:       # one bad item must not block the rest
                    self._telling = None
                    if len(self._items) == before:
                        self._items.pop(0)
                    raise
                finally:
                    if self._changed is not None and not self._closed:
                        await self._changed()
                if self._items or self._telling is not None:
                    await self._sleep(LOOK_EVERY)
        finally:
            self._running = False
            if self._items and not self._closed:
                self._start()

    async def _look(self) -> None:
        now = self._clock()
        if self._floor.paused or self._blocked():
            self._floor.busy()
            for item in self._items:
                item.due_at = None
            return
        if self._telling is not None:
            self._check(self._telling, now)
        item = self._ready(now) if self._telling is None else None
        if item is not None and self._rest_told(item):
            return
        if item is not None:
            first = item.tries == 0
            await self._give(item, self._begin(item), first)
        elif self._cue is not None:
            await self._sound(now)

    def _begin(self, item: Item) -> str:
        """The item goes to the voice."""
        self._items = [other for other in self._items if other is not item]
        item.moves = not self._own(item) or (item.topic is not None and self.topic is None)
        item.others = len({other.topic for other in self._waiting() if other.topic not in (None, item.topic)})
        item.tries += 1
        self._telling = _Telling(item, item.note(), self._clock(), (self.topic, self.title))
        self._put_off = self._rest = None
        self._next = self._next and not item.moves
        self._back_at = None
        if item.topic is not None and item.topic != self.topic and not self._on_line():
            self.topic, self.title, self.staying = item.topic, item.title, False
        self.count += 1
        return self._telling.text

    def _ready(self, now: float) -> Item | None:
        for item in self._waiting():
            if not (self._own(item) or self._next or self._welcome(now) or self.rest_left() == 0):
                item.due_at = None
                continue
            if item.due_at is None:
                item.due_at = now
            if item.topic is not None and self._own(item) and not self._next and (self._busy() or (
                    self._asked() and now - self._floor.resting_since < OWN_AFTER_ASKING)):
                item.due_at = None      # it is the owner's turn, or their answer comes first
                continue
            if item.after_turn and now - item.due_at < TAKEN_WITHIN:
                continue
            if self._floor.free or now - item.due_at >= WAIT_AT_MOST:
                return item
        return None

    def _check(self, now: _Telling, at: float) -> None:
        if now.over_at is not None:
            if at - now.over_at >= now.seconds + PLAYED_WITHIN:     # the page never said that it was played
                self._judge(now)
        elif now.began is not None:
            if at - now.began >= LOST_AFTER and self._floor.free:
                self._doubt(now)
        elif at - now.at >= WAIT_AT_MOST or (at - now.at >= TAKEN_WITHIN and self._floor.free and not self._busy()):
            self._telling = None        # the voice said nothing about it, so that was no telling
            if now.item.spared is not None:
                now.item.spared()
            if now.item.retry and now.item.tries < 2:
                self.put(now.item)

    # Showing

    @property
    def phase(self) -> str:
        """Where the current subject stands while others wait."""
        if not any(not self._own(item) for item in self._items):
            return ""
        if self.staying or self._on_line():      # on the line with one of them, only the owner brings up another
            return STAY
        if self._telling is not None or self._busy() or self._floor.paused or self._blocked() or not self._floor.free:
            return BUSY
        return ASKED if self._asked() else RESTING

    def rest_left(self) -> float:
        """Seconds until the subject counts as over; infinite while it goes on."""
        if self.phase not in (ASKED, RESTING):
            return math.inf
        limit = REST_AFTER_ASKING if self._asked() else REST
        return max(0.0, self._floor.resting_since + limit - self._clock())

    async def _sound(self, now: float) -> None:
        """A sound for what has to wait: at once for an approval, else at the next pause, one for all."""
        assert self._cue is not None
        held = [item for item in self._waiting() if not self._own(item)]
        for item in [item for item in held if item.approval()] if not self._on_line() else []:     # there it is one soft sign like the others
            again = item.sounded_at is not None
            if not again or now - item.sounded_at >= SOUND_AGAIN > item.sounded_at - item.put_at:
                item.sounded_at = now
                await self._cue([item], again)
        new = [item for item in held if item.sounded_at is None]
        if new and self._floor.free and not self.staying:
            for item in new:
                item.sounded_at = now
            await self._cue(new, False)
