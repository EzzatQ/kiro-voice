"""Removes characters nobody can see from text that is shown, sent or stored."""

from __future__ import annotations

import unicodedata

_INVISIBLE = {"Cc", "Cf", "Co", "Cs"}


def printable(text: str) -> str:
    """The text without control, format, private-use and surrogate characters."""
    return "".join(c for c in text if c in "\n\t" or unicodedata.category(c) not in _INVISIBLE)


def clean(text: str) -> str:
    """Like `printable`, and trimmed."""
    return printable(text).strip()
