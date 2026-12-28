"""Reading a long answer part by part, so that the voice can go on where it stopped instead of repeating its start."""

from __future__ import annotations

from typing import Any

from .live import MAX_ANSWER
from .prompts import data_text, fence

PART = 3600              # characters: with its frame it still fits what the voice remembers after a renewal
_TAIL = PART // 3        # how far back a good place to cut is looked for
_BREAKS = ("\n\n", "\n", ". ", " ")
_KNOWN_BY = 200
_STILL_TO_TELL = ("Having read it is not the same as having told it. Asked for more, or what comes after something, look at what stands "
                  "after that point and tell what you have not said yet. Only when you have said all of it, say that this was all and "
                  "offer to ask the session itself for more.")


def parts(text: str) -> list[str]:
    """*text* cut into pieces of at most PART characters, between paragraphs, lines, sentences or words where possible."""
    rest, found = data_text(text), []     # made safe first: a key that lies across a cut would not be seen
    while len(rest) > PART:
        at = PART
        for mark in _BREAKS:
            place = rest.rfind(mark, PART - _TAIL, PART)
            if place > 0:
                at = place + len(mark)
                break
        found.append(rest[:at].rstrip())
        rest = rest[at:].lstrip()
    return [*found, rest]


def part_number(value: Any) -> int:
    """Voice models send numbers as 2, 2.0 or "2"."""
    try:
        return max(1, int(float(value))) if not isinstance(value, bool) else 1
    except (TypeError, ValueError, OverflowError):
        return 1


class Reading:
    """Where the voice is in each session's answer. Kept here, not by the voice: it may forget, and its connection is renewed."""

    def __init__(self) -> None:
        self._at: dict[str, tuple[str, int]] = {}     # the start of the answer, and the part given last

    def give(self, key: str, text: str, part: Any = 1, onward: Any = False) -> tuple[str, str]:
        """The fenced part, "" when there is none, and what the voice must know about it. *onward*: the one after the last."""
        found = parts(text)
        start = found[0][:_KNOWN_BY]
        known, last = self._at.get(key, (start, 0))
        number = last + 1 if onward is True or onward == "true" else part_number(part)
        changed = number > 1 and known != start
        if changed:
            number = 1
        self._at[key] = start, min(number, len(found))
        if number > len(found):
            return "", (f"Part {len(found)}, which you already have, was the last one. {_STILL_TO_TELL}")
        notes = ["This is a newer answer than the one you read from before, so it starts again with part 1."] if changed else []
        if number < len(found):
            notes.append(f"This is only part {number} of {len(found)}; you have not seen the rest. When the owner wants more than it holds, "
                         "read on with next. When they ask about something that is not in it, do that too, before you answer: say that the "
                         "answer does not mention it only after you have read the last part.")
        elif len(text) >= MAX_ANSWER:
            notes.append("The answer goes on, but only the session's own chat has the rest.")
        elif number > 1:
            notes.append(f"This is part {number} of {len(found)}, the last one. {_STILL_TO_TELL}")
        return fence(found[number - 1], PART), " ".join(notes)
