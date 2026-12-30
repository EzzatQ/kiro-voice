"""Finding out what went wrong: versions, page events and the bug report."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import os
import platform
import re
import shutil
import time
import unicodedata
from collections import deque
from collections.abc import Callable
from datetime import datetime
from functools import lru_cache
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
    "onlyMyVoice",
    "voiceMatch",
    "voiceShort",
    "allowOtherSessions",
    "audioOutput",
    "voiceName",
    "idleMinutes",
    "dailyCapMinutes",
    "soundCues",
    "heldTick",
    "greeting",
    "awsRegion",
    "patience",
    "improvePrompts",
    "ownVoices",
    "debugMode",
    "debugDays",
)

_BUILD = re.compile(r"""export const BUILD\s*=\s*(['"])(.*?)\1""")
_VERSION = re.compile(r"""^__version__\s*(?::[^=\n]+)?=\s*(['"])([\w.+!-]{1,40})\1""", re.MULTILINE)
_NOTABLE = re.compile(r"lifecycle|client|ERROR|WARNING|Traceback|(?i:failed|refused|crash)")

_HEADER = """\
Kiro Voice bug report
In it: versions, the system and the computer (kind, memory, free disk), which providers have a key saved (yes or no), some settings, \
and lines from the app's log.
Not in it: keys or parts of them, tokens, cookies, anything that was said, titles or messages, \
e-mail addresses, the name of the computer or of a user, outside network addresses.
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


@lru_cache(maxsize=1)
def started_as() -> dict[str, str]:
    """The versions this process runs. After an update without a restart, the files already say something else."""
    return {"app": identity(), "crew": host_version()}


PACKAGES = ("aiohttp", "boto3", "botocore", "aws-sdk-bedrock-runtime", "awscrt", "websockets")
_STARTED = time.time()


def _package(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except Exception:
        return "not found"


def _system() -> str:
    if mac := platform.mac_ver()[0]:
        return f"macOS {mac}"
    try:
        return platform.freedesktop_os_release().get("PRETTY_NAME", "")
    except OSError:
        return ""


def _gb(size: float) -> str:
    return f"{size / 1e9:.1f} GB"


def _memory() -> str:
    total = _gb(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
    try:
        free = re.search(r"^MemAvailable:\s+(\d+) kB", Path("/proc/meminfo").read_text("utf-8"), re.MULTILINE)
    except OSError:         # not Linux
        free = None
    return total + (f", {_gb(int(free[1]) * 1024)} free" if free else "")


def _disk(root: Path) -> str:
    usage = shutil.disk_usage(root)
    return f"{_gb(usage.free)} free of {_gb(usage.total)}"


def _debug_logs(root: Path) -> str:
    sizes = [path.stat().st_size for path in (root / "debug").glob("*.jsonl")]
    return f"{len(sizes)}, {sum(sizes) / 1e6:.1f} MB"


def computer(root: Path) -> list[str]:
    """The machine that runs Kiro Crew. Its name and its time zone stay out: they say whose it is, and where."""
    facts: tuple[tuple[str, Callable[[], Any]], ...] = (
        ("system", _system),
        ("processors", os.cpu_count),
        ("load", lambda: " ".join(f"{x:.2f}" for x in os.getloadavg())),
        ("memory", _memory),
        ("disk of the app's data", lambda: _disk(root)),
        ("in a container", lambda: "yes" if Path("/.dockerenv").exists() else "no"),
        ("clock", lambda: datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S UTC%z")),
        ("app running for", lambda: f"{(time.time() - _STARTED) / 3600:.1f} hours"),
        ("debug logs", lambda: _debug_logs(root)),
    )
    lines = []
    for name, ask in facts:
        try:
            value = ask()
        except Exception:       # one that this system does not tell must not cost the report
            value = None
        lines.append(f"  {name}: {value if value not in (None, '') else 'unknown'}")
    return lines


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
        *([f"App in memory, not restarted since the update: {running}"] if (running := started_as()["app"]) != identity() else []),
        f"Kiro Crew: {host_version()}",
        f"System: {platform.system()} {platform.release()} {platform.machine()}",
        f"Python: {platform.python_version()}",
        f"Provider: {config.get('provider', '?')}",
        "",
        "Computer:",
        *computer(Path(settings.root)),
        "",
        "Packages:",
        *(f"  {name}: {_package(name)}" for name in PACKAGES),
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
