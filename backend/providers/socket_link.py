"""What the WebSocket vendors share: connecting, renewing, sending, and one stream of events over all connections."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections import OrderedDict
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from typing import Any, Protocol

from .link import Ended, Event, Fault, Link, Setup

MAX_MESSAGE = 8 * 1024 * 1024
OPEN_WAIT = 15.0
CLOSE_WAIT = 2.0


class Socket(Protocol):
    async def send(self, data: str | bytes) -> None: ...
    async def close(self) -> None: ...
    def __aiter__(self) -> AsyncIterator[str | bytes]: ...


Connector = Callable[[str, dict[str, str]], Awaitable[Socket]]


async def websocket(url: str, headers: dict[str, str]) -> Socket:
    from websockets.asyncio.client import connect  # imported late: tests do not need it

    # The library writes request headers, and so the key, to its log at debug level.
    log = logging.getLogger("kiro-voice.websocket")
    log.setLevel(logging.INFO)
    return await connect(url, additional_headers=headers, max_size=MAX_MESSAGE, open_timeout=OPEN_WAIT,
                         close_timeout=CLOSE_WAIT, logger=log)


def close_note(source: object) -> str:
    """The WebSocket close code and reason that an exception or a socket carries, or ""."""
    frame = getattr(source, "rcvd", None)
    code, reason = getattr(frame, "code", None), getattr(frame, "reason", None)
    if not code:
        code, reason = getattr(source, "close_code", None), getattr(source, "close_reason", None)
    return f"{int(code)} {str(reason or '')[:100]}".strip() if code else ""


def why(exc: BaseException) -> str:
    name, closed, message = type(exc).__name__, close_note(exc), str(exc)[:120]
    if closed:
        return f"{name} {closed}"
    return f"{name}: {message}" if message else name


def obj(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def rows(value: Any) -> list[dict[str, Any]]:
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def text(value: Any, limit: int | None = None) -> str:
    return value[:limit] if isinstance(value, str) else ""


def unique(values: Iterable[str], limit: int) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))[:limit]


class Recent:
    """The newest `limit` ids."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._ids: OrderedDict[str, None] = OrderedDict()

    def __contains__(self, item: str) -> bool:
        return item in self._ids

    def add(self, item: str) -> None:
        self._ids[item] = None
        if len(self._ids) > self._limit:
            self._ids.popitem(last=False)


class Refused(ConnectionError):
    """A set-up that failed with a message that is already fit to be shown."""


async def _shut(socket: Socket) -> None:
    with contextlib.suppress(Exception):
        await socket.close()


class SocketLink(Link):
    vendor = ""

    def __init__(self, setup: Setup, connect: Connector = websocket) -> None:
        self.setup = setup
        self.language = setup.language
        self._connect = connect
        self._socket: Socket | None = None      # set only while it is set up and ready
        self._closed = False
        self._settled = asyncio.Event()         # cleared while `renew` works
        self._settled.set()
        self._renewing = asyncio.Lock()
        self._failure = ""
        self._number = 0                        # of the connection, in the debug log
        self._talk = ""                         # the conversation that goes on, and how the vendor finds each of the others
        self._left: dict[str, str] = {}

    # What an adapter fills in

    def _url(self) -> str:
        raise NotImplementedError

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.setup.key}"}

    def _resumes(self) -> bool:
        """Will the next connection still know the conversation?"""
        return False

    def _swap(self, found_by: str) -> str:
        """What the vendor finds the conversation by from now on, "" for a new one. Returns what it was."""
        return ""

    def _fresh(self) -> None:
        """Forget what belonged to the connection before."""

    async def _begin(self, socket: Socket) -> None:
        """Set the new connection up; it is ready when this returns."""
        raise NotImplementedError

    async def _read(self, message: dict[str, Any]) -> list[Event]:
        raise NotImplementedError

    async def _receive(self, raw: str | bytes) -> list[Event]:
        message = decode(raw)
        return [] if message is None else await self._read(message)

    # Connection

    def _clean(self, message: str) -> str:
        return message.replace(self.setup.key, "[key]") if self.setup.key else message

    def _why(self, exc: BaseException) -> str:
        # Cut first and the start of a key could survive, so an error that repeats the key loses all of its text.
        told = f"{exc} {getattr(getattr(exc, 'rcvd', None), 'reason', '')} {getattr(exc, 'close_reason', '')}"
        return type(exc).__name__ if self.setup.key and self.setup.key in told else why(exc)

    async def open(self) -> None:
        self._closed = False
        await self._dial()

    async def _dial(self) -> None:
        self._fresh()
        trace = self.setup.trace
        self._number = trace.opening(resumed=self._resumes())
        socket: Socket | None = None
        try:
            socket = await self._connect(self._url(), self._headers())
            await self._begin(socket)
        except BaseException as exc:
            trace.connection(self._number, "refused", str(exc) if isinstance(exc, Refused) else self._why(exc))
            if socket is not None:
                await _shut(socket)
            if isinstance(exc, Refused) or not isinstance(exc, Exception):
                raise
            raise ConnectionError(f"{self.vendor}: {self._why(exc)}") from None
        if self._closed:
            await _shut(socket)
            raise ConnectionError(f"{self.vendor}: closed while connecting")
        self._socket = socket
        trace.connection(self._number, "ready")

    async def close(self) -> None:
        self._closed = True
        self._settled.set()
        socket, self._socket = self._socket, None
        if socket is not None:
            await self._leave(socket)

    async def _leave(self, socket: Socket, reason: str = "") -> None:
        self.setup.trace.connection(self._number, "closed", reason)
        await _shut(socket)

    async def renew(self) -> None:
        async with self._renewing:
            if self._closed:
                raise ConnectionError(f"{self.vendor}: the call is closed")
            self._settled.clear()
            self._failure = "the renewal was stopped"
            old, self._socket = self._socket, None
            try:
                if old is not None:
                    await self._leave(old)
                await self._dial()
                self._failure = ""
            except Exception as exc:
                self._failure = str(exc)
                raise
            finally:
                self._settled.set()

    async def change(self, to: str) -> None:
        if to != self._talk:
            self._left[self._talk] = self._swap(self._left.get(to, ""))
            self._talk = to
        again = self._resumes()
        try:
            await self.renew()
        except ConnectionError:
            if not again or self._closed:
                raise
            self._swap("")      # the vendor does not know that conversation any more, or not with this set-up: begin a new one
            await self.renew()

    async def rest(self) -> None:
        async with self._renewing:
            if self._closed:
                return
            self._settled.clear()
            old, self._socket = self._socket, None
        if old is not None:         # not under the lock: going on again must not wait for the goodbye
            await self._leave(old)

    # Sending

    async def _put(self, socket: Socket, message: dict[str, Any] | bytes) -> None:
        failed = "stopped"
        try:
            await socket.send(message if isinstance(message, bytes) else json.dumps(message, ensure_ascii=False))
            failed = ""
        except Exception as exc:
            failed = type(exc).__name__
            raise
        finally:
            self.setup.trace.sent(self._number, message, failed=failed)

    async def _send(self, message: dict[str, Any] | bytes) -> None:
        """Send, after a renewal that is going on."""
        while True:
            await self._settled.wait()
            if self._socket is None:
                raise ConnectionError(f"{self.vendor}: not connected")
            if await self._send_now(message):
                return

    async def _send_now(self, message: dict[str, Any] | bytes) -> bool:
        """Send if there is a connection; False when there is none or a renewal took it away."""
        socket = self._socket
        if socket is None:
            return False
        try:
            await self._put(socket, message)
        except Exception as exc:
            if socket is not self._socket:
                return False
            raise ConnectionError(f"{self.vendor}: {self._why(exc)}") from None
        return True

    # Reading

    async def stream(self) -> AsyncIterator[Event]:
        while not self._closed:
            socket = self._socket
            if socket is None:
                if not self._settled.is_set():
                    await self._settled.wait()
                    continue
                if self._failure:
                    yield Fault(f"connection error: {self._failure}")
                break
            failure = ""
            try:
                async for raw in socket:
                    if socket is not self._socket:      # what was still queued belongs to the old connection
                        break
                    for event in await self._receive(raw):
                        yield event
            except Exception as exc:
                failure = f"connection error: {self._why(exc)}"
            if socket is not self._socket:
                continue
            self._socket = None
            await self._leave(socket, failure)
            if failure:
                yield Fault(failure)
            break
        yield Ended()


def decode(raw: str | bytes) -> dict[str, Any] | None:
    try:
        message = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    return message if isinstance(message, dict) else None
