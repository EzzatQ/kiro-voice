"""Grok voice over WebSocket, with raw binary sound both ways."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from .continuing import ContinuingLink, arguments, function_tools
from .link import Call, Cut, Event, Fault, Setup, Sound, TurnDone, Used, Words
from .socket_link import Connector, Socket, obj, text, websocket

MODEL = "grok-voice-3.0"
URL = "wss://api.x.ai/v1/realtime?model="
ID_CHARS = 80
HINTS = frozenset(("en", "ar-EG", "ar-SA", "ar-AE", "bn", "zh", "fr", "de", "hi", "id", "it", "ja", "ko",
                   "pt-BR", "pt-PT", "ru", "es-MX", "es-ES", "tr", "vi"))


def language_hint(tag: str) -> str:
    return next((code for code in (tag, tag.split("-")[0]) if code in HINTS), "")


class GrokLink(ContinuingLink):
    name = "grok"
    vendor = "Grok"

    def __init__(self, setup: Setup, connect: Connector = websocket) -> None:
        super().__init__(setup, connect)
        self._conversation = ""

    @property
    def can_rest(self) -> bool:
        return bool(self._conversation)

    def _resumes(self) -> bool:
        return bool(self._conversation)

    def _swap(self, found_by: str) -> str:
        was, self._conversation = self._conversation, found_by
        return was

    def _url(self) -> str:
        url = URL + quote(MODEL, safe="")
        return f"{url}&conversation_id={quote(self._conversation, safe='')}" if self._conversation else url

    @staticmethod
    def _audio(tag: str) -> dict[str, Any]:
        hint = language_hint(tag)
        return {
            "input": {"format": {"type": "audio/pcm", "rate": 16000}, "transport": "binary",
                      "transcription": {"model": "grok-transcribe"} | ({"language_hint": hint} if hint else {})},
            "output": {"format": {"type": "audio/pcm", "rate": 24000}, "transport": "binary"},
        }

    async def _begin(self, socket: Socket) -> None:
        await self._put(socket, {"type": "session.update", "session": {
            "instructions": self.setup.instructions(self.language),
            "voice": self.setup.voice or "eve",
            "turn_detection": {"type": "server_vad"},
            "tools": function_tools(self.setup.tools),
            "reasoning": {"effort": "none"},
            "resumption": {"enabled": True},
            "audio": self._audio(self.language),
        }})

    async def renew(self) -> None:
        await super().renew()
        await self._ask()                       # the conversation goes on, and so does a wish that was waiting

    async def hear(self, pcm: bytes) -> None:
        await self._send_now(bytes(pcm))

    async def speak(self, tag: str) -> str:
        session: dict[str, Any] = {"instructions": self.setup.instructions(tag)}
        hinted = bool(language_hint(tag))
        if hinted:
            session["audio"] = self._audio(tag)
        await self._send({"type": "session.update", "session": session})
        self.language = tag
        return "hint+instructions" if hinted else "instructions"

    async def _receive(self, raw: str | bytes) -> list[Event]:
        if isinstance(raw, str):
            return await super()._receive(raw)
        if not raw:
            return []
        self._sounded()
        return [Sound(bytes(raw))]

    async def _read(self, message: dict[str, Any]) -> list[Event]:
        item = text(message.get("item_id"), ID_CHARS)
        response = obj(message.get("response"))
        match message.get("type"):
            case "conversation.created":
                self._conversation = text(obj(message.get("conversation")).get("id")) or self._conversation
            case "response.created":
                self._response_opened(text(response.get("id")))
            case "input_audio_buffer.speech_started":
                self._speech_started()
                return [Cut()]
            case "input_audio_buffer.speech_stopped":
                self._speech_stopped()
            case "response.output_audio_transcript.delta" | "response.audio_transcript.delta":
                if said := text(message.get("delta")):
                    return [Words("assistant", said)]     # a piece; with an id it would replace the line
            case ("conversation.item.input_audio_transcription.updated"
                  | "conversation.item.input_audio_transcription.completed") as kind:
                if said := text(message.get("transcript")):
                    return [Words("user", said, final=kind.endswith("completed"), whole=True, item=item)]
            case "response.function_call_arguments.done":
                return self._call(message)
            case "response.done":
                await self._response_ended(text(response.get("id")))
                usage = obj(response.get("usage"))
                return [Used(usage), TurnDone()] if usage else [TurnDone()]
            case "error":
                self._asked = False             # it may be the refusal of the last `response.create`
                said = text(obj(message.get("error")).get("message")) or text(message.get("message"))
                return [Fault(self._clean(said)[:200] or "Grok reported an error")]
        return []

    def _call(self, message: dict[str, Any]) -> list[Event]:
        call_id = text(message.get("call_id"))
        if not call_id:
            return []
        self._calls.add(call_id)
        return [Call(call_id, text(message.get("name")), arguments(message.get("arguments")) or {})]
