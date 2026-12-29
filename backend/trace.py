"""Debug mode: what happened in each call, in a file on this machine until the owner deletes it or its
time is over, when the owner chose one.

One JSON object per line. The first line says which call it is; each line after it is an event: `n` its number, `t`
seconds since the start, `kind`, `call` and `conn` the call and the voice connection it belongs to, and `because` the
number of the event that led to it. There is one call in a log today. Sound is counted, never kept. Everything goes
through `CallLog._store`, which takes credentials out before it writes.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import secrets
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO

from .privacy import Scrubber
from .providers import wire
from .providers.link import Trace, Words
from .settings import Settings

log = logging.getLogger("kiro-voice")

FORMAT = 1                      # goes up when an old page could misread a new log
MAX_LOG = 20_000_000            # bytes of one call: hours of talk, but not a full disk
PAGE = 1_000_000                # bytes read at once for the page
DAY = 86_400
VOICE_BYTES = 48_000            # one second of the voice, PCM16 at 24 kHz
_ID = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}")
_ACCOUNT = re.compile(r"(?<!\d)\d{12}(?!\d)")

# (log, event): a task inherits it, also one that lives longer than the call
_CAUSE: ContextVar[tuple[Any, int] | None] = ContextVar("kiro_voice_cause", default=None)


def _each_text(value: Any, change: Callable[[str], str]) -> Any:
    if isinstance(value, str):
        return change(value)
    if isinstance(value, dict):
        return {change(str(key)): _each_text(inner, change) for key, inner in value.items()}
    if isinstance(value, (list, tuple)):
        return [_each_text(inner, change) for inner in value]
    return value if value is None or isinstance(value, (bool, int, float)) else change(str(value))


class CallLog(Trace):
    """The log of one call. Nothing that goes wrong here may reach the call, and the call never waits for the disk: a
    thread of its own cleans and writes, in order."""

    def __init__(self, id_: str, file: BinaryIO, hide: Callable[[str], str], clock: Callable[[], float],
                 header: dict[str, Any]) -> None:
        self.id = id_
        self._file: BinaryIO | None = file
        self._hide, self._clock = hide, clock
        self._began = clock()
        self._size = self._last = 0
        self._connections = self._current = 0
        self._closed_ones: set[int] = set()
        self._line: tuple[str, float, str] | None = None       # who, since when, and what was said so far
        self._drafts: dict[tuple[str, str], str] = {}           # lines the vendor still corrects
        self._voice = self._microphone = 0.0
        self._writer = ThreadPoolExecutor(1, "debug-log")
        self._ended = False
        self._later(self._store, header)

    @property
    def open(self) -> bool:
        return self._file is not None

    def _later(self, work: Callable[..., None], *more: Any) -> None:
        if not self._ended:
            self._writer.submit(work, *more)

    def settle(self) -> None:
        """Waits until everything so far is in the file. Not for the event loop."""
        try:
            self._writer.submit(int).result()
        except RuntimeError:        # it takes nothing more, but may still be writing
            self._writer.shutdown()

    def _close(self) -> None:
        self._later(self._shut)
        self._ended = True
        self._writer.shutdown(wait=False)

    # In the thread

    def _store(self, row: dict[str, Any]) -> None:
        if self._file is None:
            return
        try:
            data = json.dumps(_each_text(row, self._hide), ensure_ascii=False).encode("utf-8", "replace") + b"\n"
            full = self._size + len(data) > MAX_LOG
            if full:
                data = json.dumps({"n": row.get("n", 0), "t": row.get("t", 0), "kind": "full"}).encode() + b"\n"
            self._file.write(data)
            self._file.flush()
            self._size += len(data)
            if full:
                self._shut()
        except Exception as exc:    # a full disk, or the folder is gone
            log.warning("debug log: writing stopped (%s)", type(exc).__name__)
            self._shut()

    def _shut(self) -> None:
        file, self._file = self._file, None
        try:
            if file is not None:
                file.close()
        except OSError:
            pass

    # Events

    def _event(self, kind: str, at: float, conn: int, more: dict[str, Any]) -> int:
        if self._ended or self._file is None:
            return 0
        self._last += 1
        cause = self.cause()
        # A copy: what is written later must be as it was now.
        self._later(self._store, {"n": self._last, "t": round(at - self._began, 2), "kind": kind, "call": 1,
                                  **({"conn": conn} if conn else {}), **({"because": cause} if cause else {}),
                                  **copy.deepcopy(more)})
        return self._last

    def add(self, kind: str, *, conn: int = 0, **more: Any) -> int:
        self._finish_line()
        return self._event(kind, self._clock(), conn or self._current, more)

    def cause(self) -> int:
        cause = _CAUSE.get()
        return cause[1] if cause is not None and cause[0] is self else 0

    @contextmanager
    def because(self, event: int) -> Iterator[None]:
        before = _CAUSE.set((self, event))
        try:
            yield
        finally:
            _CAUSE.reset(before)

    # The connection

    def opening(self, *, resumed: bool = False) -> int:
        self._connections += 1
        self.add("connection", conn=self._connections, state="opening", resumed=resumed)
        return self._connections

    def connection(self, number: int, state: str, reason: str = "") -> None:
        if number in self._closed_ones:
            return
        if state == "ready":
            self._current = number
        else:
            self._closed_ones.add(number)
        self.add("connection", conn=number, state=state, **({"reason": reason} if reason else {}))

    def sent(self, number: int, *messages: dict[str, Any] | bytes, failed: str = "") -> None:
        if len(messages) == 1 and (seconds := wire.sound(messages[0])):
            self._microphone += 0 if failed else seconds
            return
        self.add("sent", conn=number, wire=wire.exact(messages), **({"failed": failed} if failed else {}))

    # What was said

    def words(self, words: Words) -> None:
        if words.whole:
            key = (words.role, words.item)
            if words.final:
                self._drafts.pop(key, None)
                self._said(words.role, words.text)
            else:
                self._drafts[key] = words.text
            return
        role, since, text = self._line or (words.role, self._clock(), "")
        if role != words.role:
            self._finish_line()
            since, text = self._clock(), ""
        self._line = (words.role, since, text + words.text)

    def _said(self, role: str, text: str) -> None:
        self._finish_line()
        if text.strip():
            self._event("heard" if role == "user" else "said", self._clock(), self._current, {"text": text.strip()})

    def _finish_line(self) -> None:
        if self._line is None:
            return
        (role, since, text), self._line = self._line, None
        if text.strip():
            self._event("heard" if role == "user" else "said", since, self._current, {"text": text.strip()})

    def heard(self, pcm: bytes) -> None:
        self._voice += len(pcm) / VOICE_BYTES

    def _finish_drafts(self) -> None:
        for (role, _item), text in self._drafts.items():
            self._said(role, text)
        self._drafts.clear()

    def turn(self) -> None:
        self._finish_drafts()
        self.add("turn", voice=round(self._voice, 1), microphone=round(self._microphone, 1))
        self._voice = self._microphone = 0.0

    def end(self) -> None:
        if self._ended:
            return
        self._finish_drafts()
        self.add("end")
        self._close()

    def drop(self) -> None:
        """Stop without another word."""
        if not self._ended:
            self._close()


class Recorder:
    def __init__(self, settings: Settings, scrubber: Scrubber, *, now: Callable[[], float] = time.time,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.folder = Path(settings.root) / "debug"
        self._settings, self._scrubber = settings, scrubber
        self._now, self._clock = now, clock
        self.current: CallLog | None = None

    @property
    def on(self) -> bool:
        return bool(self._settings.get_config().get("debugMode"))

    @property
    def days(self) -> int:
        """How long a log is kept after its call; 0: until the owner deletes it."""
        return int(self._settings.get_config().get("debugDays") or 0)

    def begin(self, **header: Any) -> Trace:
        """The log of a call that starts now; one that writes nothing while debug mode is off."""
        if not self.on:
            return Trace()
        if self.current is not None:
            self.current.end()
        at = self._now()
        id_ = f"{datetime.fromtimestamp(at):%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self.folder.chmod(0o700)
            fd = os.open(self._path(id_), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            file = os.fdopen(fd, "wb")
        except OSError as exc:
            log.warning("debug log: could not be made (%s)", type(exc).__name__)
            return Trace()
        self.current = CallLog(id_, file, self._scrubber.without_keys, self._clock,
                               {"format": FORMAT, "id": id_, "at": round(at, 1), **header})
        return self.current

    def to_session(self, to: str, text: str) -> None:
        if self.current is not None and self.current.open:
            self.current.add("to_session", to=to, text=text)

    def settings_changed(self) -> None:
        """Turned off during a call: nothing more is written."""
        if self.current is not None and not self.on:
            self.current.end()

    # For the page. All of these read the disk, so not on the event loop.

    def _path(self, id_: str) -> Path:
        return self.folder / f"{id_}.jsonl"

    def _known(self, id_: str) -> Path:
        path = self._path(id_)
        if not _ID.fullmatch(id_) or not path.is_file():
            raise KeyError(id_)
        return path

    def _live(self, id_: str) -> bool:
        if self.current is None or self.current.id != id_:
            return False
        self.current.settle()
        return self.current.open

    def list(self) -> list[dict[str, Any]]:
        """Newest first."""
        found = []
        for path in self.folder.glob("*.jsonl") if self.folder.is_dir() else ():
            if not _ID.fullmatch(path.stem):
                continue
            try:
                with path.open("rb") as file:
                    header = _row(file.readline())
                about = path.stat()
            except OSError:         # deleted meanwhile
                continue
            at = header.get("at")
            at = at if isinstance(at, (int, float)) else about.st_mtime
            found.append({**header, "id": path.stem, "at": at, "seconds": max(0, round(about.st_mtime - at)),
                          "bytes": about.st_size, "live": self._live(path.stem)})
        return sorted(found, key=lambda row: (row["at"], row["id"]), reverse=True)

    def read(self, id_: str, start: int = 0, *, share: bool = False) -> dict[str, Any]:
        """Events from byte `start` on, and `next`, where to go on. To be shared, private details are taken out too."""
        live = self._live(id_)      # asked first: what is written until the end is then still read
        events, position = [], max(0, start)
        with self._known(id_).open("rb") as file:
            file.seek(position)
            while position - start < PAGE and (line := file.readline()).endswith(b"\n"):
                position += len(line)
                row = _row(line)
                if messages := row.get("wire"):
                    row["parts"] = wire.parts(messages)
                    if share:
                        del row["wire"]
                if row:
                    events.append(_each_text(row, self._shareable) if share else row)
        return {"events": events, "next": position, "more": position - start >= PAGE, "live": live}

    def _shareable(self, text: str) -> str:
        return _ACCOUNT.sub("[account]", self._scrubber.scrub(text))

    def delete(self, id_: str) -> None:
        path = self._known(id_)
        if self._live(id_):
            self.current.drop()
        path.unlink(missing_ok=True)

    def delete_all(self) -> None:
        for row in self.list():
            self.delete(row["id"])

    def expire(self) -> None:
        """Delete the logs that ended longer ago than the owner wants to keep them. Without a wish, all stay."""
        if not (days := self.days):
            return
        old = [row for row in self.list() if not row["live"] and self._now() - row["at"] - row["seconds"] > days * DAY]
        for row in old:
            try:
                self.delete(row["id"])
            except (KeyError, OSError) as exc:      # deleted meanwhile, or the disk refuses
                log.warning("debug log: could not be deleted (%s)", type(exc).__name__)
        if old:
            log.info("debug log: %d deleted, older than %d days", len(old), days)


def _row(line: bytes) -> dict[str, Any]:
    try:
        row = json.loads(line)
    except ValueError:
        return {}
    return row if isinstance(row, dict) else {}
