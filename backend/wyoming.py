"""The Wyoming protocol, the few parts a satellite bridge needs (wire format of wyoming 1.x, `wyoming/event.py`).

One event: a JSON line {"type", "data_length"?, "payload_length"?, "version"}, then the data as JSON, then the payload.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

VERSION = "1.12.0"
MAX_LINE = 64 * 1024
MAX_DATA = 256 * 1024
MAX_PAYLOAD = 1024 * 1024


@dataclass
class Event:
    type: str
    data: dict[str, Any] = field(default_factory=dict)
    payload: bytes | None = None


async def read_event(reader: asyncio.StreamReader) -> Event | None:
    """None at the end of the stream or on anything malformed: the caller hangs up."""
    try:
        line = await reader.readline()
        if not line or len(line) > MAX_LINE:
            return None
        header = json.loads(line)
        if not isinstance(header, dict) or not isinstance(header.get("type"), str):
            return None
        data = header.get("data") or {}
        if not isinstance(data, dict):
            return None
        size = header.get("data_length") or 0
        if not isinstance(size, int) or not 0 <= size <= MAX_DATA:
            return None
        if size:
            more = json.loads(await reader.readexactly(size))
            if not isinstance(more, dict):
                return None
            data.update(more)
        length = header.get("payload_length") or 0
        if not isinstance(length, int) or not 0 <= length <= MAX_PAYLOAD:
            return None
        payload = await reader.readexactly(length) if length else None
        return Event(header["type"], data, payload)
    except (asyncio.IncompleteReadError, ValueError, RecursionError, ConnectionError):
        return None


async def write_event(writer: asyncio.StreamWriter, kind: str, data: dict[str, Any] | None = None,
                      payload: bytes | None = None) -> None:
    header: dict[str, Any] = {"type": kind, "version": VERSION}
    body = json.dumps(data, ensure_ascii=False).encode() if data else b""
    if body:
        header["data_length"] = len(body)
    if payload:
        header["payload_length"] = len(payload)
    writer.write(json.dumps(header, ensure_ascii=False).encode() + b"\n" + body + (payload or b""))
    await writer.drain()


def audio_format(rate: int, width: int = 2, channels: int = 1) -> dict[str, int]:
    return {"rate": rate, "width": width, "channels": channels}
