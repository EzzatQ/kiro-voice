"""OpenAI Realtime over WebSocket."""

from __future__ import annotations

import base64
import struct
from collections import OrderedDict
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from .continuing import UNNAMED, ContinuingLink, arguments, function_tools
from .link import Call, Cut, Event, Fault, Setup, Sound, TurnDone, Used, Words
from .socket_link import Connector, Recent, Socket, obj, text, unique, websocket

MODEL = "gpt-realtime-2.1"
URL = "wss://api.openai.com/v1/realtime?model="
ID_CHARS = 80
OPEN_CAPTIONS = 32
PCM_24K = {"type": "audio/pcm", "rate": 24000}


class Upsampler:
    """16 kHz to 24 kHz by linear interpolation: two samples in, three out, the same however the stream is cut."""

    def __init__(self) -> None:
        self._rest = b""

    def feed(self, pcm: bytes) -> bytes:
        data = self._rest + pcm
        count = len(data) // 2
        samples = struct.unpack(f"<{count}h", data[:count * 2])
        out: list[int] = []
        at = 0
        while at + 2 < count:
            a, b, c = samples[at:at + 3]
            out += (a, (a + 2 * b + 1) // 3, (2 * b + c + 1) // 3)
            at += 2
        self._rest = data[at * 2:]
        return struct.pack(f"<{len(out)}h", *out)


def language_codes(tags: tuple[str, ...]) -> list[str]:
    codes = (tag.split("-")[0].lower() for tag in tags)
    return unique((code for code in codes if len(code) == 2), 4)


def _kind(error: dict[str, Any]) -> str:
    return " ".join(part for part in (text(error.get("type"), 60), text(error.get("code"), 60)) if part) or "unknown"


class OpenAILink(ContinuingLink):
    name = "openai"
    vendor = "OpenAI"

    # `conversation.item.truncate` is not sent on interruption: the page does not say how much it played,
    # so the model believes that all of its answer was heard.

    def __init__(self, setup: Setup, connect: Connector = websocket) -> None:
        super().__init__(setup, connect)
        self._hint = True
        self._hinted: Callable[[], dict[str, Any]] = self._session
        self._lost = Recent(64)                 # calls of a session that is gone: nobody waits for their results
        self._fresh()

    def _fresh(self) -> None:
        super()._fresh()
        for call_id in self._calls:
            self._lost.add(call_id)
        self._calls.clear()
        self._wish = self._played = False
        self._upsampler = Upsampler()
        self._seen = Recent(512)
        self._cut = Recent(64)
        self._called = Recent(512)
        self._captions: OrderedDict[str, str] = OrderedDict()
        self._captioned = Recent(512)

    def _url(self) -> str:
        return URL + quote(MODEL, safe="")

    def _codes(self, tag: str) -> list[str]:
        return language_codes((tag, *self.setup.also_spoken)) if self._hint else []

    def _transcription(self, tag: str) -> dict[str, Any]:
        codes = self._codes(tag)
        return {"model": "gpt-live-transcribe"} | ({"languages": codes} if codes else {})

    def _session(self) -> dict[str, Any]:
        return {"type": "session.update", "session": {
            "type": "realtime",
            "output_modalities": ["audio"],
            "instructions": self.setup.instructions(self.language),
            "tools": function_tools(self.setup.tools),
            "tool_choice": "auto",
            "reasoning": {"effort": "minimal"},
            "audio": {
                "input": {
                    "format": PCM_24K,
                    "transcription": self._transcription(self.language),
                    "turn_detection": {"type": "server_vad", "create_response": True, "interrupt_response": True},
                },
                "output": {"format": PCM_24K, "voice": self.setup.voice or "marin"},
            },
        }}

    def _speech(self, tag: str) -> dict[str, Any]:
        return {"type": "session.update", "session": {
            "type": "realtime",
            "instructions": self.setup.instructions(tag),
            "audio": {"input": {"transcription": self._transcription(tag)}},
        }}

    async def _begin(self, socket: Socket) -> None:
        self._hinted = self._session
        await self._put(socket, self._session())

    async def hear(self, pcm: bytes) -> None:
        if self._socket is None:
            return
        if sound := self._upsampler.feed(pcm):
            await self._send_now({"type": "input_audio_buffer.append", "audio": base64.b64encode(sound).decode()})

    async def answer(self, call_id: str, name: str, result: Any, *, when_idle: bool = False) -> None:
        await self._settled.wait()
        if call_id not in self._lost:
            await super().answer(call_id, name, result, when_idle=when_idle)

    async def speak(self, tag: str) -> str:
        await self._send(self._speech(tag))
        self.language = tag
        self._hinted = lambda: self._speech(self.language)
        return "hint+instructions" if self._codes(tag) else "instructions"

    async def _read(self, message: dict[str, Any]) -> list[Event]:
        if event_id := text(message.get("event_id")):
            if event_id in self._seen:
                return []
            self._seen.add(event_id)
        item = text(message.get("item_id"), ID_CHARS)
        match message.get("type"):
            case "response.created":
                self._response_opened(text(obj(message.get("response")).get("id")))
            case "input_audio_buffer.speech_started":
                self._speech_started()
                if self._response:
                    self._cut.add(self._response)
                return [Cut()]
            case "input_audio_buffer.speech_stopped":
                self._speech_stopped()
            case "response.output_audio.delta":
                return self._sound(message)
            case "response.output_audio_transcript.delta":
                said = text(message.get("delta"))
                if said and text(message.get("response_id")) not in self._cut:
                    return [Words("assistant", said, item=item)]
            case "conversation.item.input_audio_transcription.delta":
                return self._caption(item, text(message.get("delta")))
            case "conversation.item.input_audio_transcription.completed":
                self._captions.pop(item, None)
                self._captioned.add(item)
                if said := text(message.get("transcript")):
                    return [Words("user", said, final=True, whole=True, item=item)]
            case "conversation.item.input_audio_transcription.failed":
                error = obj(message.get("error"))
                if error.get("code") != "audio_unintelligible":
                    return [Fault(self._clean(f"transcription failed: {_kind(error)}"))]
            case "response.function_call_arguments.done":
                return self._call(message)
            case "response.done":
                return await self._done(obj(message.get("response")))
            case "error":
                return await self._error(obj(message.get("error")))
        return []

    def _sound(self, message: dict[str, Any]) -> list[Event]:
        if text(message.get("response_id")) in self._cut:
            return []
        try:
            pcm = base64.b64decode(message.get("delta"), validate=True)
        except (TypeError, ValueError):
            return []
        self._sounded()
        return [Sound(pcm)]

    def _caption(self, item: str, more: str) -> list[Event]:
        if not more or item in self._captioned:
            return []
        self._captions[item] = whole = self._captions.get(item, "") + more
        if len(self._captions) > OPEN_CAPTIONS:
            self._captions.popitem(last=False)
        return [Words("user", whole, whole=True, item=item)]

    def _call(self, message: dict[str, Any]) -> list[Event]:
        call_id = text(message.get("call_id"))
        args = arguments(message.get("arguments"))
        # An interrupted response can end in the middle of the arguments.
        if not call_id or call_id in self._called or args is None:
            return []
        self._called.add(call_id)
        self._calls.add(call_id)
        return [Call(call_id, text(message.get("name")), args)]

    async def _done(self, response: dict[str, Any]) -> list[Event]:
        await self._response_ended(text(response.get("id")))
        events: list[Event] = []
        if usage := obj(response.get("usage")):
            events.append(Used(usage))
        if response.get("status") == "failed":
            error = obj(obj(response.get("status_details")).get("error"))
            events.append(Fault(self._clean(f"response failed: {_kind(error)}")))
        return [*events, TurnDone()]

    async def _error(self, error: dict[str, Any]) -> list[Event]:
        # Any error may be the refusal of the last `response.create`. If it was not, asking twice at worst brings
        # the error below, which heals itself.
        self._asked = False
        if error.get("code") == "conversation_already_has_active_response":
            self._wish = self._played = True
            self._response = self._response or UNNAMED
            return []
        param = text(error.get("param"))
        if ("transcription" in param or "language" in param) and self._codes(self.language):
            self._hint = False
            # All of the refused update again: its other fields may have been refused with it.
            await self._send_now(self._hinted())
            return []
        # The key is taken out before the text is cut: afterwards a part of it could remain.
        return [Fault(f"{self._clean(_kind(error))}: {self._clean(text(error.get('message')))[:150]}")]
