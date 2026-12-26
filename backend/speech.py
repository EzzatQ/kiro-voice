"""What the owner said in one call, put together from transcript events."""

from __future__ import annotations

import asyncio
import math
import re
import time
import unicodedata
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from .textclean import clean

KEEP = 20
JOIN_WITHIN = 2.5
REPEAT_MIN = 12
REQUEST_SPAN = 120.0
STEP = 0.1

MAX_REQUEST = 2000
MIN_REQUEST = 4
MIN_SIGNS = 3
MAX_WORDS_NOTE = 1500

_ANSWERS = frozenset("yes no ok okay yep nope go continue proceed tak nie".split())
_FILLERS = frozenset(
    "um uh er erm ah oh eh hm hmm mm mhm uhm yeah yea hey hello hi hiya right so well like".split())
_DRAWN_OUT = re.compile(r"u+h*m+|u+h+|h+m+|m+h*m+|a+h+|o+h+|e+r*m*")


@dataclass
class Utterance:
    id: int
    text: str = ""
    cut: bool = False    # the voice answered after it, so later words are a new utterance
    done: bool = False   # the vendor says the transcript is complete
    sent: bool = False
    at: float = 0.0      # when the last piece came
    item: str = ""       # vendor item id


class Utterances:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.items: list[Utterance] = []
        self._clock = clock
        self._last_id = 0
        # Outlives `items`: a late event of a dropped item must not open a second utterance.
        self._by_item: dict[str, Utterance] = {}

    def heard(self, text: str, *, whole: bool = False, done: bool = False, item: str = "") -> Utterance:
        now = self._clock()
        if item:
            known = self._by_item.get(item)
            if known is None:
                known = self._by_item[item] = self._open(item)
            elif known.sent or (known.done and not done):
                return known
            known.text = text
        else:
            known = self.items[-1] if self.items else None
            if known is None or known.cut or known.done or known.sent or now - known.at > JOIN_WITHIN:
                known = self._open()
            known.text = text if whole else _joined(known.text, text)
        known.done = known.done or done
        known.at = now
        return known

    def cut(self) -> None:
        if self.items:
            self.items[-1].cut = True

    def pick(self, id: int | None = None) -> Utterance | None:
        if id is not None:
            return next((u for u in self.items if type(id) is int and u.id == id), None)
        waiting = (u for u in reversed(self.items) if u.text.strip() and not u.sent)
        return next(waiting, self.items[-1] if self.items else None)

    def parts(self, last: Utterance, *, unbroken: bool) -> list[Utterance]:
        found = [last]
        for u in reversed(self.items):
            if u.id >= last.id:
                continue
            if u.sent or last.at - u.at > REQUEST_SPAN or (unbroken and u.cut):
                break
            found.append(u)
        return found[::-1]

    async def settle(self, utterance: Utterance, *, quiet: float = 0.6, timeout: float = 3.0,
                     sleep: Callable[[float], Awaitable[object]] = asyncio.sleep) -> str:
        """Wait until the transcript of *utterance* stops growing."""
        for _ in range(math.ceil(round(timeout / STEP, 6))):
            if utterance.done or (utterance.text.strip() and self._clock() - utterance.at >= quiet):
                break
            await sleep(STEP)
        return clean(utterance.text)

    def _open(self, item: str = "") -> Utterance:
        self._last_id += 1
        opened = Utterance(self._last_id, item=item)
        self.items.append(opened)
        del self.items[:-KEEP]
        return opened


def _joined(held: str, piece: str) -> str:
    """Some vendors send the whole sentence again instead of the next piece."""
    old, new = held.strip(), piece.strip()
    if len(old) >= REPEAT_MIN and new.startswith(old):
        return piece
    if len(new) >= REPEAT_MIN and new in old:
        return held
    return held + piece


def _words(text: str) -> list[str]:
    """Lower-case words without punctuation. Combining marks stay: many scripts write vowels with them."""
    plain = "".join(c if unicodedata.category(c)[0] in "LNM" else " " for c in text)
    return plain.casefold().split()


def problem(text: str) -> str | None:
    """Why *text* cannot be sent as a request, or None when it can."""
    text = clean(text)
    if not text:
        return "empty"
    if len(text) > MAX_REQUEST:
        return "too_long"
    words = _words(text)
    if len(words) == 1 and words[0] in _ANSWERS:
        return None
    if len(text) < MIN_REQUEST:
        return "too_short"
    if sum(c.isalnum() for c in text) < MIN_SIGNS:
        return "noise"
    if all(w in _FILLERS or _DRAWN_OUT.fullmatch(w) for w in words):
        return "noise"
    return None


def with_own_words(message: str, words: str) -> str:
    """*message* as the voice worded it, plus what the owner really said when that differs."""
    words = clean(words)
    if not words or _same(message, words):
        return message
    if len(words) > MAX_WORDS_NOTE:
        words = "…" + words[-MAX_WORDS_NOTE:]
    return (f"{message}\n\n[This came from a voice call. The owner's own words, as transcribed; "
            f"details may have been heard wrongly: {words}]")


def _same(a: str, b: str) -> bool:
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()
