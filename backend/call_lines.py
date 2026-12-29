"""What was said in a call, put together from the pieces the vendors send."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

LINE_LIMIT = 1200
LOOK_BACK = 6     # a late transcript belongs to one of the last few lines
_NO_SPACE_BEFORE = tuple(".,;:!?)'’…")

Who = Literal["owner", "voice"]


def _join(held: str, piece: str) -> str:
    if not held or not piece or held[-1].isspace() or piece[0].isspace() or piece.startswith(_NO_SPACE_BEFORE):
        return held + piece
    return f"{held} {piece}"


class Pieces:
    """One speaker's text. Pieces of one vendor item bring their own spaces; others are joined with one."""

    def __init__(self) -> None:
        self._before = ""
        self._open = ""
        self._over = False
        self.item = ""

    def add(self, text: str, *, whole: bool = False, final: bool = False, item: str = "") -> None:
        if item != self.item or (self._over and not item):
            self._before, self._open = self.text, ""
        self.item, self._over = item, final
        if whole:
            self._open = text
        else:
            self._open = self._open + text if item else _join(self._open, text)

    @property
    def text(self) -> str:
        return " ".join(f"{self._before} {self._open}".split())[-LINE_LIMIT:]


class Turn:
    """What the voice says in one turn. A caption can come only after the sound was played, but some vendors tell the words before."""

    def __init__(self) -> None:
        self.said, self.planned = Pieces(), ""
        self.over = False
        self._began: float | None = None
        self._seconds = 0.0

    def sound(self, seconds: float, now: float) -> None:
        self._began = now if self._began is None else self._began
        self._seconds += seconds

    @property
    def begun(self) -> bool:
        return self._began is not None or bool(self.text)

    @property
    def text(self) -> str:
        return max(self.said.text, " ".join(self.planned.split()), key=len)

    def heard_since(self, now: float) -> str:
        """The words that were played by now and have no caption yet, as well as the length of the sound tells it."""
        words, reached = self._reached(now)
        return words[len(self.said.text):reached].strip()

    @property
    def left(self) -> str:
        """What is planned and has no caption yet."""
        return " ".join(self.planned.split())[len(self.said.text):].strip()

    def unsaid(self, now: float) -> str:
        words, reached = self._reached(now)
        return words[max(reached, len(self.said.text)):].strip()

    def _reached(self, now: float) -> tuple[str, int]:
        words = " ".join(self.planned.split())
        if self._began is None or not words:
            return words, 0
        reached = int(len(words) * min(1.0, (now - self._began) / max(self._seconds, 0.1)))
        if reached < len(words):
            reached = words.rfind(" ", 0, reached + 1)
        return words, max(0, reached)


@dataclass
class Line:
    who: Who
    said: Pieces = field(default_factory=Pieces)


class Lines:
    def __init__(self, keep: int) -> None:
        self._keep = max(1, keep)
        self._lines: list[Line] = []
        self.latest: Line | None = None

    def add(self, who: Who, text: str, *, whole: bool = False, final: bool = False, item: str = "") -> str:
        """The line this belongs to, as it now reads."""
        line = self._line(who, item)
        line.said.add(text, whole=whole, final=final, item=item)
        self.latest = line
        return line.said.text

    def _line(self, who: Who, item: str) -> Line:
        if item:
            for line in reversed(self._lines[-LOOK_BACK:]):
                if line.who == who and line.said.item == item:
                    return line
        if not self._lines or self._lines[-1].who != who:
            self._lines.append(Line(who))
            del self._lines[:-self._keep]
        return self._lines[-1]

    def spoken(self) -> list[tuple[str, str]]:
        return [(line.who, text) for line in self._lines if (text := line.said.text)]
