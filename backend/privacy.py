"""Keeps secrets out of logs, bug reports and text for a voice model."""

from __future__ import annotations

import logging
import os
import re
import sys
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from typing import Any, TextIO

MARK = "[redacted]"
KNOWN_MARK = "[secret]"
MIN_KNOWN_LENGTH = 6
SECRET_ENVIRONMENT = ("KIROCREW_PROXY_SECRET", "KIROCREW_GATEWAY_ORIGIN_PROOF")

_HOME = re.compile(
    r"""/(?:Users|home)/[^/\\\s"'<>:,;()\[\]{}]+
      | [A-Za-z]:\\{1,2}(?i:Users)\\{1,2}
        (?: [^\\/:*?"'<>|\r\n]+(?=\\) | [^\\/:*?"'<>|\s]+ )""",
    re.VERBOSE,
)

_GOOGLE = r"AIza[A-Za-z0-9_-]{20,}"
_GITHUB = r"(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"
_AWS = r"(?:AKIA|ASIA)[A-Z0-9]{16}"


def _dashed_keys(xai: int, sk: int) -> str:
    # The look-behind keeps words such as "task-" and "risk-" whole.
    return rf"(?<![A-Za-z0-9])(?:xai-[A-Za-z0-9_-]{{{xai},}}|sk-[A-Za-z0-9_-]{{{sk},}})"


_HEADER = re.compile(
    r"""( \b(?:authorization|set-cookie|cookie|x-goog-api-key|x-kirocrew-[\w-]+)
          [\\"']* \s* [:=] [ \t]* (?:b(?=["']))?[\\"']* )
        (?!\[redacted\](?:\s|$))
        [^\s"']+
        (?: (?<!,)[ \t]+[^\s"']+ )?
        (?: (?<=;)[ \t]*[^\s"']+ )*      # a cookie header goes on after each ";"
    """,
    re.VERBOSE | re.IGNORECASE,
)
_BEARER = re.compile(r"\b(Bearer\s+)[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_TICKET = re.compile(r"""(kv-ticket\.)[^\s"',;]+""")
_SHAPES = re.compile(
    "|".join(
        (_GOOGLE, _dashed_keys(12, 16), _GITHUB, _AWS, r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
    )
)
# A name counts at the start of a word, after "_" or "-", or as the last hump of a camelCase name.
_NAMED = re.compile(
    r"""( (?: (?<![A-Za-z0-9]) | (?-i:(?<=[a-z0-9])(?=[A-Z])) )
          (?:api[_-]?key|key|token|ticket|nonce|secret|password|signature|sig)
          [\\"']* \s* (?:[:=]|%3[AD]) \s* (?:b(?=["']))?\\* )
        (?! ["']?\[(?:redacted|secret)\](?:[\s"'&,;)}\]\\]|$) )
        (?: "[^"\r\n]{6,}"? | '[^'\r\n]{6,}'? | [^\s"'&]{6,} )""",
    re.VERBOSE | re.IGNORECASE,
)
_RUNS = re.compile(r"[0-9A-Fa-f]{32,}|(?<![A-Za-z0-9_-])(?=[_-]*[A-Za-z0-9])[A-Za-z0-9_-]{40,}")
_EMAIL = re.compile(r"[\w.+%-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63})+")
_IPV4 = re.compile(r"(?<!\d)(?<!\d\.)\d{1,3}(?:\.\d{1,3}){3}(?!\d|\.\d)")

_OUTBOUND = re.compile("|".join((_GOOGLE, _dashed_keys(16, 16), _GITHUB, _AWS)))
# These two have no shape of their own; only the name before them gives them away.
_OUTBOUND_AWS = re.compile(r"""(aws_?(?:secret_?access_?key|session_?token)["']?\s*[:=]\s*["']?)[A-Za-z0-9/+=]{16,}""",
                           re.IGNORECASE)
_OUTBOUND_BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{16,}", re.IGNORECASE)


def outbound(text: str) -> str:
    """Text for a voice model: credentials go, the owner's own content stays."""
    text = _OUTBOUND_AWS.sub(rf"\1{MARK}", text)
    return _OUTBOUND.sub(MARK, _OUTBOUND_BEARER.sub(MARK, text))


def short_home(path: str) -> str:
    return _HOME.sub("~", str(path), count=1)


def _hide_named(match: re.Match[str]) -> str:
    name = match[1]
    quote = match[0][len(name)]
    return f"{name}{quote}{MARK}{quote}" if quote in "\"'" else name + MARK


def _hide_address(match: re.Match[str]) -> str:
    address = match[0]
    octets = [int(part) for part in address.split(".")]
    if max(octets) > 255 or octets[0] == 127 or not any(octets):
        return address
    return "[ip]"


class Scrubber:
    def __init__(
        self,
        known: Callable[[], Iterable[Any]] | None = None,
        refresh: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._known = known
        self._refresh = refresh
        self._clock = clock
        self._values: tuple[str, ...] = ()
        self._read_at: float | None = None

    def _known_values(self) -> tuple[str, ...]:
        if self._known is None:
            return ()
        now = self._clock()
        if self._read_at is None or now - self._read_at >= self._refresh:
            # Set first: reading the keys may log, which comes back here.
            self._read_at = now
            try:
                found = {v for v in self._known() if isinstance(v, str) and len(v) >= MIN_KNOWN_LENGTH}
                self._values = tuple(sorted(found, key=len, reverse=True))
            except Exception:
                self._values = ()
        return self._values

    def without_keys(self, text: str) -> str:
        """Credentials go; names, addresses and everything that was said stay."""
        for value in self._known_values():
            text = text.replace(value, KNOWN_MARK)
        return _SHAPES.sub(MARK, _TICKET.sub(rf"\1{MARK}", outbound(text)))

    def scrub(self, text: str) -> str:
        text = str(text)
        for value in self._known_values():
            text = text.replace(value, KNOWN_MARK)
        text = _HOME.sub("~", text)
        text = _HEADER.sub(rf"\1{MARK}", text)
        text = _BEARER.sub(rf"\1{MARK}", text)
        text = _TICKET.sub(rf"\1{MARK}", text)
        text = _SHAPES.sub(MARK, text)
        text = _NAMED.sub(_hide_named, text)
        text = _RUNS.sub(MARK, text)
        text = _EMAIL.sub("[email]", text)
        return _IPV4.sub(_hide_address, text)

    def outbound(self, text: str) -> str:
        return outbound(text)


def saved_secrets(read_keys: Callable[[], Mapping[str, Any]]) -> Callable[[], list[str]]:
    """A `known` callable: the saved keys and the secrets the host passed in the environment."""

    def known() -> list[str]:
        values = [os.environ.get(name) for name in SECRET_ENVIRONMENT]
        try:
            values.extend(read_keys().values())
        except Exception:
            pass  # The environment secrets must still be hidden.
        return [value for value in values if isinstance(value, str)]

    return known


class _Active:
    """The scrubber in use, shared by the log handler and the stderr wrapper."""

    scrubber = Scrubber()


class _Formatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return _Active.scrubber.scrub(super().format(record))


class _Handler(logging.StreamHandler):
    pass


class _ScrubbedStream:
    """Stands in for stderr and passes on whole, scrubbed lines."""

    def __init__(self, raw: TextIO) -> None:
        self.raw = raw
        self._pending = ""
        self._lock = threading.RLock()

    def write(self, text: str) -> int:
        with self._lock:
            *lines, self._pending = (self._pending + text).split("\n")
            for line in lines:
                self.raw.write(_Active.scrubber.scrub(line) + "\n")
        return len(text)

    def writelines(self, lines: Iterable[str]) -> None:
        for line in lines:
            self.write(line)

    def flush(self) -> None:
        with self._lock:
            pending, self._pending = self._pending, ""
            if pending:
                self.raw.write(_Active.scrubber.scrub(pending))
            self.raw.flush()

    def __getattr__(self, name: str) -> Any:
        if name in ("raw", "buffer", "detach"):  # The last two would lead around the scrubber.
            raise AttributeError(name)
        return getattr(self.raw, name)


def start_logging(
    scrubber: Scrubber | None = None, *, level: int = logging.INFO, stream: TextIO | None = None
) -> logging.Handler:
    """Scrub everything this process logs. Called again, it only takes the new scrubber."""
    if scrubber is not None:
        _Active.scrubber = scrubber
    root = logging.getLogger()
    for handler in root.handlers:
        if isinstance(handler, _Handler):
            if stream is not None:
                handler.setStream(stream)
            return handler

    if stream is None:
        if not isinstance(sys.stderr, _ScrubbedStream):
            sys.stderr = _ScrubbedStream(sys.stderr)
        stream = sys.stderr.raw
        for handler in list(root.handlers):
            if isinstance(handler, logging.StreamHandler) and handler.stream is stream:
                root.removeHandler(handler)
    handler = _Handler(stream)
    handler.setFormatter(_Formatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
    root.addHandler(handler)
    root.setLevel(level)
    logging.captureWarnings(True)
    return handler
