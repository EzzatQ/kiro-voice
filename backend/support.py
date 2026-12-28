"""Finding out what went wrong: versions, page events and the bug report."""

from __future__ import annotations

import importlib.util
import json
import platform
import re
import time
import unicodedata
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from backend.privacy import Scrubber, outbound, short_home

APP_ROOT = Path(__file__).resolve().parent.parent
PAGE_LINE_MAX_BODY = 4096
MAX_LINE = 1000
MAX_NOTABLE = 80
MAX_LOG_BYTES = 4 * 1024 * 1024

SHARED_SETTINGS = (
    "provider",
    "geminiTier",
    "language",
    "transcriptionLanguages",
    "followSpokenLanguage",
    "confirmBeforeSending",
    "allowOtherSessions",
    "audioOutput",
    "voiceName",
    "idleMinutes",
    "dailyCapMinutes",
    "soundCues",
    "heldTick",
    "greeting",
)

_BUILD = re.compile(r"""export const BUILD\s*=\s*(['"])(.*?)\1""")
_VERSION = re.compile(r"""^__version__\s*(?::[^=\n]+)?=\s*(['"])([\w.+!-]{1,40})\1""", re.MULTILINE)
_NOTABLE = re.compile(r"lifecycle|client|ERROR|WARNING|Traceback|(?i:failed|refused|crash)")

_HEADER = """\
Kiro Voice bug report
In it: versions, the system, which providers have a key saved (yes or no), some settings, \
and lines from the app's log.
Not in it: keys or parts of them, tokens, cookies, anything that was said, titles or messages, \
e-mail addresses, device or user names, outside network addresses.
Please read it through before you post it."""


def _one_line(text: str) -> str:
    """Characters that could break or disguise a line become a space."""
    return "".join(" " if unicodedata.category(c) in _BREAKING else c for c in text)


_BREAKING = {"Cc", "Cf", "Co", "Cs", "Zl", "Zp"}


def app_version(root: Path | str = APP_ROOT) -> str:
    try:
        version = json.loads((Path(root) / "app.json").read_text("utf-8"))["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return "?"
    return (_one_line(version).strip()[:20] or "?") if isinstance(version, str) else "?"


def ui_build(root: Path | str = APP_ROOT) -> str:
    try:
        found = _BUILD.search((Path(root) / "ui" / "dist" / "build.mjs").read_text("utf-8"))
    except (OSError, ValueError):
        return "?"
    return (_one_line(found[2]).strip()[:40] or "?") if found else "?"


def identity(root: Path | str = APP_ROOT) -> str:
    return f"v={app_version(root)} build={ui_build(root)}"


def host_version() -> str:
    """The installed Kiro Crew version, read without running its code."""
    try:
        spec = importlib.util.find_spec("kiro_crew")
        found = _VERSION.search(Path(spec.origin).read_text("utf-8"))
        return found[2]
    except Exception:
        return "unknown"


def page_line(data: Any) -> str:
    """One log line for an event the page reported. Only the fields named here get in."""
    data = data if isinstance(data, dict) else {}

    def short(value: Any, limit: int, missing: str = "") -> str:
        # Credentials go before the cut, which could leave half of one.
        return outbound(_one_line(value))[:limit] if isinstance(value, str) and value else missing

    parts = [
        f"{name}={short(data.get(name), limit, missing)}"
        for name, limit, missing in (
            ("build", 40, "?"),
            ("page", 16, "?"),
            ("module", 32, "?"),
            ("event", 24, "?"),
            ("storeBuild", 40, "-"),
        )
    ]
    if message := short(data.get("msg"), 200):
        parts.append("msg=" + json.dumps(message, ensure_ascii=False))
    for name, count, limit in (("stack", 3, 160), ("keys", 40, 32)):
        values = data.get(name)
        texts = [short(v, limit) for v in values if isinstance(v, str)] if isinstance(values, list) else []
        if texts := texts[:count]:
            shown = json.dumps(texts, ensure_ascii=False) if name == "stack" else ",".join(texts)
            parts.append(f"{name}={shown}")
    return "client: " + " ".join(parts)


class Quota:
    """At most `limit` events in any `window` seconds."""

    def __init__(
        self, limit: int = 30, window: float = 60.0, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.dropped = 0
        self._limit = limit
        self._window = window
        self._clock = clock
        self._times: deque[float] = deque()

    def allow(self) -> bool:
        now = self._clock()
        while self._times and now - self._times[0] >= self._window:
            self._times.popleft()
        if len(self._times) >= self._limit:
            self.dropped += 1
            return False
        self._times.append(now)
        return True


def _log_lines(path: Path) -> list[str]:
    try:
        with path.open("rb") as file:
            start = max(0, file.seek(0, 2) - MAX_LOG_BYTES)
            file.seek(start)
            text = file.read(MAX_LOG_BYTES).decode("utf-8", "replace")
    except OSError:
        return []
    lines = [line.rstrip("\r") for line in text.split("\n")]
    if start:
        del lines[0]  # Its beginning is missing, and with it perhaps the name before a secret.
    return [line for line in lines if line.strip()]


def report(settings: Any, scrubber: Scrubber, *, tail: int = 300) -> dict[str, str]:
    """The bug report the owner copies."""
    path = Path(settings.root) / "logs" / "backend.log"
    config = settings.get_config()
    log = _log_lines(path)
    lines = [
        *_HEADER.split("\n"),
        "",
        f"App: {identity()}",
        f"Kiro Crew: {host_version()}",
        f"System: {platform.system()} {platform.release()} {platform.machine()}",
        f"Python: {platform.python_version()}",
        f"Provider: {config.get('provider', '?')}",
        "",
        "Key saved:",
        *(f"  {name}: {'yes' if view.get('set') else 'no'}" for name, view in settings.public_view().items()),
        "",
        "Settings:",
        *(
            f"  {name}: {json.dumps(config[name], ensure_ascii=False, default=str)}"
            for name in SHARED_SETTINGS
            if name in config
        ),
        f"  output device chosen: {'yes' if config.get('outputDeviceId') else 'no'}",
        "",
        f"Log: {short_home(str(path))}",
        "",
        "Notable log lines:",
        *[line for line in log if _NOTABLE.search(line)][-MAX_NOTABLE:],
        "",
        "Last log lines:",
        *(log[-tail:] if tail > 0 else []),
    ]
    text = "\n".join(scrubber.scrub(line)[:MAX_LINE] for line in lines)
    return {"text": text, "logPath": str(path), "logPathShort": short_home(str(path))}
