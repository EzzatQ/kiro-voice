"""A fake WebSocket and helpers for the provider tests."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from backend.providers.link import Ended, Setup

KEY = "secret-key-123"
TOOLS = [
    {"name": "send", "description": "Send it", "async": False,
     "parameters": {"type": "object", "properties": {"text": {"type": "string"}}}},
    {"name": "status", "description": "Look", "async": True, "parameters": {"type": "object", "properties": {}}},
]


def setup(**changes: Any) -> Setup:
    return Setup(**{"instructions": lambda tag: f"Speak {tag}.", "tools": TOOLS, "key": KEY} | changes)


class FakeSocket:
    close_code: int | None = None
    close_reason = ""

    def __init__(self, *messages: Any) -> None:
        self.sent: list[Any] = []
        self.closed = False
        self.send_error: Exception | None = None
        self._inbox: asyncio.Queue[Any] = asyncio.Queue()
        self.give(*messages)

    def give(self, *messages: Any) -> None:
        """Queue dicts (as JSON), raw str or bytes, an exception to raise, or None for a normal end."""
        for message in messages:
            self._inbox.put_nowait(json.dumps(message) if isinstance(message, dict) else message)

    async def send(self, data: str | bytes) -> None:
        if self.send_error:
            raise self.send_error
        self.sent.append(json.loads(data) if isinstance(data, str) else data)

    async def close(self) -> None:
        self.closed = True
        self._inbox.put_nowait(None)

    async def __aiter__(self):
        while (message := await self._inbox.get()) is not None:
            if isinstance(message, Exception):
                raise message
            yield message

    def kinds(self) -> list[str]:
        return [message.get("type") for message in self.sent if isinstance(message, dict)]


class Dialer:
    """Hands out the given sockets in order; an exception in the list is raised."""

    def __init__(self, *sockets: Any) -> None:
        self.sockets = list(sockets)
        self.calls: list[tuple[str, dict[str, str]]] = []

    async def __call__(self, url: str, headers: dict[str, str]) -> Any:
        self.calls.append((url, headers))
        socket = self.sockets.pop(0)
        if isinstance(socket, Exception):
            raise socket
        return socket


async def soon(awaitable: Any) -> Any:
    return await asyncio.wait_for(awaitable, 1)


async def events(link: Any, socket: FakeSocket, *messages: Any) -> list[Any]:
    """Let the vendor send these and end; everything the link gives before `Ended`."""
    socket.give(*messages, None)

    async def collect() -> list[Any]:
        return [event async for event in link.stream()]

    got = await soon(collect())
    assert got.pop() == Ended()
    return got


class Feed:
    """Reads the stream step by step, for tests that act between two messages."""

    def __init__(self, link: Any, socket: FakeSocket) -> None:
        self.stream, self.socket = link.stream(), socket

    async def next(self) -> Any:
        return await soon(anext(self.stream))

    async def read(self, *messages: Any) -> list[Any]:
        """Everything these messages give; a caption marks where they end."""
        mark = {"type": "response.output_audio_transcript.delta", "delta": "#mark"}
        self.socket.give(*messages, mark)
        got = []
        while getattr(event := await self.next(), "text", "") != "#mark":
            got.append(event)
        return got
