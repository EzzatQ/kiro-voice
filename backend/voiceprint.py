"""The owner's voice print: numbers that the page made of their speech at set-up. The backend keeps them and does no more."""

from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path
from typing import Any

from .settings import write_private

KINDS = ("computer", "phone")       # their microphones differ
SIZE = 192
_MODEL = re.compile(r"[a-z0-9.\-]{1,60}")


class VoicePrints:
    def __init__(self, root: Path) -> None:
        self._file = Path(root) / "voice.json"

    def all(self) -> dict[str, dict[str, Any]]:
        try:
            saved = json.loads(self._file.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            return {}
        return {kind: saved[kind] for kind in KINDS if self._good(saved.get(kind))} if isinstance(saved, dict) else {}

    def when(self) -> dict[str, float]:
        """For the settings: which are there, and since when."""
        return {kind: one.get("at") or 0 for kind, one in self.all().items()}

    def save(self, kind: Any, model: Any, numbers: Any) -> None:
        one = {"model": model, "print": numbers, "at": time.time()}
        if kind not in KINDS or not self._good(one):
            raise ValueError("This is not a voice print.")
        write_private(self._file, json.dumps(self.all() | {kind: one}))

    def forget(self) -> None:
        self._file.unlink(missing_ok=True)

    @staticmethod
    def _good(one: Any) -> bool:
        if not isinstance(one, dict) or not isinstance(one.get("model"), str) or not _MODEL.fullmatch(one["model"]):
            return False
        numbers = one.get("print")
        return (isinstance(numbers, list) and len(numbers) == SIZE
                and all(type(x) in (int, float) and math.isfinite(x) and abs(x) <= 1 for x in numbers)
                and 0.9 < math.sqrt(sum(x * x for x in numbers)) < 1.1)
