"""Vendors that speak about a note or a tool result only when the client asks with `response.create`.

Two answers must never overlap. So the question waits until every open tool call is answered, the page has played
everything, no response is open or on its way, and the owner is not speaking.
"""

from __future__ import annotations

import json
from typing import Any

from .link import Setup
from .socket_link import Connector, SocketLink, websocket

UNNAMED = "?"                                   # a response is open, but its id is not known


def arguments(raw: Any) -> dict[str, Any] | None:
    """What a tool is called with; None if it cannot be read. A tool without any may come with an empty text."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "{}")
        except (ValueError, RecursionError):
            return None
    return raw if isinstance(raw, dict) else None


def function_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"type": "function", "name": tool["name"], "description": tool["description"],
             "parameters": tool.get("parameters") or {"type": "object", "properties": {}}} for tool in tools]


class ContinuingLink(SocketLink):
    def __init__(self, setup: Setup, connect: Connector = websocket) -> None:
        super().__init__(setup, connect)
        self._calls: set[str] = set()           # tool calls without an answer
        self._wish = False                      # something was added that nobody has spoken about
        self._played = False                    # the page went quiet after the wish, and no sound came since
        self._asked = False
        self._response = ""
        self._speaking = False

    def _fresh(self) -> None:
        self._asked = self._speaking = False
        self._response = ""

    async def note(self, text: str) -> None:
        if await self._send_now({"type": "conversation.item.create", "item": {
                "type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}}):
            self._wish = True

    async def answer(self, call_id: str, name: str, result: Any, *, when_idle: bool = False) -> None:
        output = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
        await self._send({"type": "conversation.item.create", "item": {
            "type": "function_call_output", "call_id": call_id, "output": output}})
        self._calls.discard(call_id)
        self._wish = True

    async def quiet(self) -> None:
        if self._wish:
            self._played = True
            await self._ask()

    async def _ask(self) -> None:
        if not (self._wish and self._played) or self._calls or self._asked or self._response or self._speaking:
            return
        self._wish = self._played = False
        self._asked = True
        if not await self._send_now({"type": "response.create"}):
            self._wish, self._asked = True, False   # a renewal took the connection away
            self._played = True

    def _sounded(self) -> None:
        self._played = False

    def _response_opened(self, response_id: str) -> None:
        self._asked = self._speaking = False    # an answer began, so the owner's turn is over
        self._response = response_id or UNNAMED

    async def _response_ended(self, response_id: str) -> None:
        if response_id and self._response not in ("", UNNAMED, response_id):
            return
        self._asked = False
        self._response = ""
        await self._ask()

    def _speech_started(self) -> None:
        self._speaking = True

    def _speech_stopped(self) -> None:
        """The server answers by itself now, and that answer covers whatever was waiting."""
        self._speaking = self._wish = self._played = False
