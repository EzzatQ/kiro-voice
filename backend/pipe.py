"""A call over plain HTTP, for a page the direct WebSocket cannot reach.

Down: one long event stream. Up: small POSTs, each with a counter, so that a retry does no harm.
"""

from __future__ import annotations

import asyncio
import base64
import json
import secrets
import struct
from collections import deque
from collections.abc import AsyncIterator
from typing import Any, Protocol

SOUND, TEXT, HANG_UP = 0, 1, 2
ID_LENGTH = 32
MAX_WAITING = 256 * 1024       # sound beyond this is dropped
MAX_TEXT_WAITING = 4 * 1024 * 1024    # text is never dropped: beyond this the call has to go
WRITE_TIMEOUT = 20.0

_FRAME = struct.Struct("<BI")

Frame = bytes | str | None


class Writer(Protocol):
    async def write(self, data: bytes) -> None: ...


def read_frames(data: bytes) -> list[Frame]:
    """The frames of one POST; None stands for hanging up."""
    frames: list[Frame] = []
    at = 0
    while at < len(data):
        if len(data) - at < _FRAME.size:
            raise ValueError("a frame header is cut off")
        kind, length = _FRAME.unpack_from(data, at)
        at += _FRAME.size
        payload = data[at:at + length]
        if len(payload) != length:
            raise ValueError("a frame is cut off")
        at += length
        if kind == SOUND:
            frames.append(payload)
        elif kind == TEXT:
            frames.append(payload.decode("utf-8"))   # UnicodeDecodeError is a ValueError
        elif kind == HANG_UP:
            frames.append(None)
        else:
            raise ValueError("unknown frame type")
    return frames


class Pipe:
    def __init__(self, response: Writer) -> None:
        self.id = secrets.token_hex(ID_LENGTH // 2)
        self.ended = False
        self._response = response
        self._writing = asyncio.Lock()
        self._counter = 0
        self._waiting: deque[Frame] = deque()
        self._waiting_bytes = 0
        self._news = asyncio.Event()

    # Down

    async def opened(self) -> None:
        await self.send_json({"t": "_open", "id": self.id})

    async def send_json(self, message: dict[str, Any]) -> None:
        await self._write(_event(message))

    async def send_bytes(self, sound: bytes) -> None:
        await self._write(b"data: a" + base64.b64encode(sound) + b"\n\n")

    async def beat(self) -> None:
        await self._write(b": hb\n\n")

    async def close(self, code: int) -> None:
        await self._write(_event({"t": "_close", "code": code}), last=True)

    async def _write(self, data: bytes, *, last: bool = False) -> None:
        async with self._writing:
            if self.ended:
                return
            try:
                async with asyncio.timeout(WRITE_TIMEOUT):
                    await self._response.write(data)
            except (OSError, RuntimeError):   # the page is gone, or takes nothing any more (TimeoutError)
                last = True
            finally:
                if last:
                    self.end()

    def end(self) -> None:
        self.ended = True
        self._news.set()

    # Up

    def take(self, counter: int, frames: list[Frame]) -> bool:
        if self.ended:
            return False
        if counter == self._counter and counter > 0:
            return True
        if counter != self._counter + 1:
            return False
        if self._waiting_bytes + sum(len(f) for f in frames if isinstance(f, str)) > MAX_TEXT_WAITING:
            self.end()
            return False
        self._counter = counter
        for frame in frames:
            size = len(frame) if frame is not None else 0
            if isinstance(frame, bytes) and self._waiting_bytes + size > MAX_WAITING:
                continue
            self._waiting.append(frame)
            self._waiting_bytes += size
        self._news.set()
        return True

    async def messages(self) -> AsyncIterator[bytes | str]:
        while not self.ended:
            if not self._waiting:
                self._news.clear()
                await self._news.wait()
                continue
            frame = self._waiting.popleft()
            if frame is None:
                return
            self._waiting_bytes -= len(frame)
            yield frame


def _event(message: dict[str, Any]) -> bytes:
    # JSON escapes line breaks, so a message can never end its event early.
    return b"data: j" + json.dumps(message).encode() + b"\n\n"
