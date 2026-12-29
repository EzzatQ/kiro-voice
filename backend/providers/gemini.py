"""Gemini Live over its raw WebSocket."""

from __future__ import annotations

import asyncio
import base64
from typing import Any

from .link import Call, Cut, Dropped, Event, Fault, Leaving, Setup, Sound, TurnDone, Used, Words
from .socket_link import Connector, Refused, Socket, SocketLink, close_note, decode, obj, rows, text, unique, websocket

MODEL = "models/gemini-4-live"
URL = ("wss://generativelanguage.googleapis.com/ws/"
       "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent")
SETUP_MESSAGES = 20
# Every turn is billed for all that the model still remembers. Without these the memory grows to about 100,000 tokens.
FORGET_AT, FORGET_DOWN_TO = 24_000, 12_000


def _function(tool: dict[str, Any]) -> dict[str, Any]:
    made = {"name": tool["name"], "description": tool["description"],
            "behavior": "NON_BLOCKING" if tool.get("async") else "BLOCKING"}
    if obj(tool.get("parameters")).get("properties"):
        made["parameters"] = tool["parameters"]
    return made


class GeminiLink(SocketLink):
    name = "gemini"
    vendor = "Gemini"
    setup_wait = 15.0                           # seconds for each message before `setupComplete`

    def __init__(self, setup: Setup, connect: Connector = websocket) -> None:
        super().__init__(setup, connect)
        self._handle = ""

    @property
    def can_rest(self) -> bool:
        return bool(self._handle)

    def _resumes(self) -> bool:
        return bool(self._handle)

    def _swap(self, found_by: str) -> str:
        was, self._handle = self._handle, found_by
        return was

    def _url(self) -> str:
        return URL

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self.setup.key}

    def _system(self, tag: str) -> dict[str, Any]:
        return {"parts": [{"text": self.setup.instructions(tag)}]}

    def _first(self) -> dict[str, Any]:
        setup: dict[str, Any] = {
            "model": MODEL,
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": self.setup.voice or "Kore"}},
                    "languageCode": self.language,
                },
            },
            "systemInstruction": self._system(self.language),
            "inputAudioTranscription": {"languageCodes": unique((self.language, *self.setup.also_spoken), 4)},
            "outputAudioTranscription": {},
            "sessionResumption": {"handle": self._handle} if self._handle else {},
            "contextWindowCompression": {"triggerTokens": str(FORGET_AT),
                                         "slidingWindow": {"targetTokens": str(FORGET_DOWN_TO)}},
        }
        if self.setup.tools:
            setup["tools"] = [{"functionDeclarations": [_function(tool) for tool in self.setup.tools]}]
        return {"setup": setup}

    async def _begin(self, socket: Socket) -> None:
        await self._put(socket, self._first())
        messages = aiter(socket)
        for _ in range(SETUP_MESSAGES):
            try:
                raw = await asyncio.wait_for(anext(messages), self.setup_wait)
            except TimeoutError:
                raise Refused(f"{self.vendor}: no answer to the set-up") from None
            except StopAsyncIteration:
                leaked = self.setup.key and self.setup.key in str(getattr(socket, "close_reason", ""))
                closed = "" if leaked else close_note(socket)
                raise Refused(f"{self.vendor}: closed the connection during set-up {closed}".strip()) from None
            if "setupComplete" in (decode(raw) or {}):
                return
        raise Refused(f"{self.vendor}: did not confirm the set-up")

    async def hear(self, pcm: bytes) -> None:
        await self._send_now({"realtimeInput": {"audio": {
            "data": base64.b64encode(pcm).decode(), "mimeType": "audio/pcm;rate=16000"}}})

    async def note(self, text: str) -> None:
        await self._send_now({"realtimeInput": {"text": text}})

    async def answer(self, call_id: str, name: str, result: Any, *, when_idle: bool = False) -> None:
        reply: dict[str, Any] = {"id": call_id, "name": name, "response": {"result": result}}
        if when_idle:
            reply["scheduling"] = "WHEN_IDLE"   # a field of FunctionResponse, beside `response`
        await self._send({"toolResponse": {"functionResponses": [reply]}})

    async def speak(self, tag: str) -> str:
        await self._send({"contextUpdate": {"systemInstruction": self._system(tag)}})
        self.language = tag
        return "context_update"

    async def _read(self, message: dict[str, Any]) -> list[Event]:
        events: list[Event] = []
        if usage := obj(message.get("usageMetadata")):
            events.append(Used(usage))          # before the content: it belongs to the turn that ends here
        events += self._content(obj(message.get("serverContent")))
        for call in rows(obj(message.get("toolCall")).get("functionCalls")):
            events.append(Call(text(call.get("id")), text(call.get("name")), obj(call.get("args"))))
        ids = obj(message.get("toolCallCancellation")).get("ids")
        if isinstance(ids, list) and ids:
            events.append(Dropped([one for one in ids if isinstance(one, str)]))
        if "goAway" in message:
            events.append(Leaving(text(obj(message["goAway"]).get("timeLeft"))))
        update = obj(message.get("sessionResumptionUpdate"))
        if update.get("resumable") is True and text(update.get("newHandle")):
            self._handle = update["newHandle"]
        return events

    @staticmethod
    def _content(content: dict[str, Any]) -> list[Event]:
        events: list[Event] = []
        for part in rows(obj(content.get("modelTurn")).get("parts")):
            blob = obj(part.get("inlineData"))
            if not blob or not text(blob.get("mimeType") or "audio/").startswith("audio/"):
                continue
            try:
                events.append(Sound(base64.b64decode(blob.get("data"), validate=True)))
            except (TypeError, ValueError):
                events.append(Fault("Gemini sent sound that cannot be read"))
        for field, role in (("inputTranscription", "user"), ("outputTranscription", "assistant")):
            if said := text(obj(content.get(field)).get("text")):
                events.append(Words(role, said))
        if content.get("interrupted"):
            events.append(Cut())
        if content.get("turnComplete"):
            events.append(TurnDone())
        return events
