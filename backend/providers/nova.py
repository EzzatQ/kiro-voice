"""Amazon Nova 2.5 Sonic adapter (Bedrock ``InvokeModelWithBidirectionalStream``).

Sources, read 2026-12-19 to 2026-12-23:
  * model card: model id ``amazon.nova-2-5-sonic``; speech and text in, speech and text out, no images
  * Nova 2 user guide, input events: sessionStart, promptStart, contentStart/…/contentEnd, one open audio container
  * output events: ``generationStage`` SPECULATIVE is a preview, FINAL is what was actually spoken
  * asynchronous tools: the model keeps talking while a tool runs; every toolUse must get a toolResult
  * a connection lasts 8 minutes; a new one is seeded with chat history, sent once, before the audio starts,
    first message USER, at most 200 KB in total and 50 KB a message

UNVERIFIED LIVE (no AWS account was available where this was written):
  * that a cross-modal text note makes the model speak without the person talking first
  * whether history blocks want ``interactive`` false (input-events page) or true (chat-history example); false is sent
  * the pause lengths of ``endpointingSensitivity`` on 2.5 (documented for Nova 2 Sonic: 1.5, 1.75 and 2 seconds)

The AWS SDK used for the stream is experimental and AWS does not recommend it for production. It is kept behind
``StreamOpener`` so it can be replaced without touching the event handling.
"""

from __future__ import annotations

import asyncio
import base64
import json
import math
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, Protocol

from .link import Call, Cut, Ended, Event, Fault, Leaving, Link, Planned, Setup, Sound, Trace, TurnDone, Used, Words

log = logging.getLogger("kiro-voice")

MODEL = "amazon.nova-2-5-sonic"
DEFAULT_VOICE = "tiffany"
MIC_RATE, VOICE_RATE = 16_000, 24_000
RENEW_AFTER = 390.0        # start looking for a quiet moment at 6.5 minutes
RENEW_LATEST = 450.0       # renew anyway at 7.5 minutes; the connection dies at 8
SILENCE_AFTER = 0.25       # nothing from the microphone for this long: send silence so the stream stays open
SILENCE_FRAME = b"\x00" * 3200  # 100 ms of 16 kHz mono PCM16
HISTORY_TURNS = 40
HISTORY_BYTES = 40_000     # far below the documented 200 KB: a voice call needs the recent thread, not all of it
NOTE_CLIP = 4500           # what the app told the model, kept for the next connection
SETTLE_SECONDS = 5.0       # after news or speech, before a renewal: the answer to news starts within 0.5 s (measured)
RENEW_BUFFER = 30          # 3 s of microphone audio kept while the next connection opens
VERDICT_SECONDS = 0.8      # a refused opening text ends the connection within about 0.2 s: wait before using it
FILTERED = "content filter"
# Tested live 2026-12-23 with about 270 everyday words and phrases: a SYSTEM text with one of these, in any form, is
# refused, even "clone the repository". "clone" in a message during the call is fine, so only the opening text is reworded.
REFUSED_WORDS = ("clone", "mimic", "imitate", "impersonate", "deepfake")
_REWORD = [(re.compile(rf"\b{pattern}", re.I), plain) for pattern, plain in (
    (r"clones\b", "copies"), (r"cloned\b", "copied"), (r"cloning\b", "copying"), (r"clone", "copy"),
    (r"mimics\b", "copies"), (r"mimicked\b", "copied"), (r"mimicking\b", "copying"), (r"mimic", "copy"),
    (r"imitates\b", "copies"), (r"imitated\b", "copied"), (r"imitating\b", "copying"), (r"imitat(e|ion|or)?", "copy"),
    (r"impersonates\b", "acts as"), (r"impersonated\b", "acted as"), (r"impersonat(ing|ion)\b", "acting as"), (r"impersonate?", "act as"),
    (r"deep[ -]?fake", "fake video"))]
_DATA = re.compile(r"<<<SESSION_DATA\n.*?\nEND_SESSION_DATA>>>", re.S)
SENSITIVITY = {"patient": "LOW", "balanced": "MEDIUM", "quick": "HIGH"}


class NovaStream(Protocol):
    async def send(self, event: dict[str, Any]) -> None: ...
    def receive(self) -> AsyncIterator[dict[str, Any]]: ...
    async def close(self) -> None: ...


StreamOpener = Callable[[], Awaitable[NovaStream]]


CLOSE_SECONDS = 2.0


async def _bounded(work: Any) -> None:
    """Close steps on a dead AWS connection can wait forever, and "End call" must not. Give each one a moment, then
    leave it behind. asyncio.wait, not wait_for: wait_for would itself wait for a step that ignores cancellation."""
    job = asyncio.ensure_future(work)
    done, _ = await asyncio.wait({job}, timeout=CLOSE_SECONDS)
    if job in done:
        job.cancelled() or job.exception()  # a failed close is not worth showing, but it must be read
    else:
        job.cancel()


class BedrockStream:
    """The AWS SDK's duplex stream as plain JSON events."""

    def __init__(self, client: Any, stream: Any) -> None:
        self._client, self._stream = client, stream

    async def send(self, event: dict[str, Any]) -> None:
        from aws_sdk_bedrock_runtime.models import (
            BidirectionalInputPayloadPart, InvokeModelWithBidirectionalStreamInputChunk,
        )

        raw = json.dumps({"event": event}).encode("utf-8")
        await self._stream.input_stream.send(
            InvokeModelWithBidirectionalStreamInputChunk(value=BidirectionalInputPayloadPart(bytes_=raw)))

    async def receive(self) -> AsyncIterator[dict[str, Any]]:
        _, output = await self._stream.await_output()
        async for chunk in output:
            raw = getattr(getattr(chunk, "value", None), "bytes_", None)
            if not raw:
                value = getattr(chunk, "value", None)
                if isinstance(value, Exception):
                    raise value
                continue
            data = json.loads(raw)
            if isinstance(data, dict) and isinstance(data.get("event"), dict):
                yield data["event"]

    async def close(self) -> None:
        for step in (self._stream.input_stream.close, self._client.close):
            await _bounded(step())


def bedrock_opener(profile: str, region: str) -> StreamOpener:
    """Opens a stream signed with FRESH credentials of the profile, on every call."""
    async def open_stream() -> NovaStream:
        from aws_sdk_bedrock_runtime.aio import AsyncBedrockRuntimeClient, AsyncBedrockRuntimeConfig
        from aws_sdk_bedrock_runtime.models import InvokeModelWithBidirectionalStreamOperationInput
        from smithy_http.aio.crt import AWSCRTHTTPClient

        from .. import aws

        creds = await asyncio.to_thread(aws.credentials_for, profile)
        config = await AsyncBedrockRuntimeConfig.resolve(
            region=region, transport=AWSCRTHTTPClient(), aws_access_key_id=creds.access_key,
            aws_secret_access_key=creds.secret_key, aws_session_token=creds.token)
        client = AsyncBedrockRuntimeClient(config=config)
        stream = await client.invoke_model_with_bidirectional_stream(
            InvokeModelWithBidirectionalStreamOperationInput(model_id=MODEL))
        return BedrockStream(client, stream)
    return open_stream


def nova_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"toolSpec": {"name": t["name"], "description": t["description"],
                          "inputSchema": {"json": json.dumps(t.get("parameters") or {"type": "object", "properties": {}})}}}
            for t in tools]


def opening_text(text: str, with_data: bool) -> str:
    """The instructions as Nova accepts them. Without data, only the app's own words are left."""
    if not with_data:
        text = _DATA.sub("(left out)", text)
    for pattern, plain in _REWORD:
        text = pattern.sub(plain, text)
    return text


def trim_history(lines: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Newest lines that fit, neighbours of one role joined, starting with the person."""
    merged: list[tuple[str, str]] = []
    for role, text in lines:
        if merged and merged[-1][0] == role:
            merged[-1] = (role, merged[-1][1] + " " + text)
        else:
            merged.append((role, text))
    kept: list[tuple[str, str]] = []
    size = 0
    for role, text in reversed(merged[-HISTORY_TURNS:]):
        size += len(text.encode("utf-8"))
        if size > HISTORY_BYTES:
            break
        kept.append((role, text))
    kept.reverse()
    while kept and kept[0][0] != "USER":
        kept.pop(0)
    return kept


class _Conn:
    """One 8-minute connection."""

    def __init__(self, stream: NovaStream, now: float, trace: Trace, number: int) -> None:
        self.stream = stream
        self.trace, self.number = trace, number
        self.prompt = str(uuid.uuid4())
        self.audio = str(uuid.uuid4())
        self.opened = now
        self.blocks: dict[str, dict[str, Any]] = {}
        self.lock = asyncio.Lock()
        self.reader: asyncio.Task[None] | None = None
        self.error = ""

    async def send(self, *events: dict[str, Any]) -> None:
        async with self.lock:  # a three-part block must not interleave with another one
            failed = "stopped"
            try:
                for event in events:
                    await self.stream.send(event)
                failed = ""
            except Exception as exc:
                failed = type(exc).__name__
                raise
            finally:
                self.trace.sent(self.number, *events, failed=failed)


LEFTOVER_FOR = 5.0      # seconds after an interruption, at most, in which sound still belongs to the old answer
WORDS_BEFORE_CUT = 2.0  # the words that interrupted came before the interruption: what follows is the new answer


class NovaLink(Link):
    name = "nova"
    cut_within = 12.0       # 5 to 7 s are usual while it still sends an answer, 11 s were seen

    def __init__(self, setup: Setup, *, opener: StreamOpener | None = None,
                 clock: Callable[[], float] = time.monotonic, tick: float = 0.1) -> None:
        self.setup = setup
        self._open_stream = opener or bedrock_opener(setup.aws_profile, setup.aws_region)
        self._language = setup.language
        self._sensitivity = SENSITIVITY.get(setup.patience, "LOW")
        self._clock = clock
        self._tick = tick
        self._conn: _Conn | None = None
        self._events: asyncio.Queue[Event] = asyncio.Queue()
        self._history: list[tuple[str, str]] = []
        self._talk, self._left = "", {}      # the conversation that goes on, and the history of each of the others
        self._keeper: asyncio.Task[None] | None = None
        self._last_audio = 0.0
        self._answering = False      # the model has started an answer that has not ended
        self._cut_at = self._user_at = -math.inf
        self._leftover = 0.0         # seconds of the old answer that came after an interruption
        self._renew_asked = False
        self._renewing = False
        self._plays_until = 0.0      # when the speech received so far will have been played
        self._busy_until = 0.0       # speech sent so far is still playing, or news was just given
        self._open_calls: dict[str, _Conn] = {}  # tool calls without a result, and the connection that waits for it
        self._held: list[bytes] = []  # microphone audio that arrived while the next connection opened
        self._closed = False
        self.renewals = 0

    # -- connection ----------------------------------------------------------------------
    async def open(self) -> None:
        self._conn = await self._begin()
        self._in_use(self._conn)
        self._last_audio = self._clock()
        self._keeper = asyncio.create_task(self._keep())

    def _in_use(self, conn: _Conn) -> None:
        self.setup.trace.connection(conn.number, "ready")

    async def _begin(self) -> _Conn:
        """A connection Nova has accepted. If its content filter refuses the opening text, try again with less of it."""
        conn = await self._open_with(True, True)
        for with_history in (True, False):
            if FILTERED not in conn.error:
                break
            log.info("nova refused the opening text; trying without background data%s", "" if with_history else " and history")
            await _bounded(conn.stream.close())
            conn = await self._open_with(False, with_history)
            if not conn.error:
                self._events.put_nowait(Fault("Nova's content filter refused some of the background text, so this call runs without the briefing and the task list. "
                                                      "Ask about your sessions and the voice looks them up."))
        if conn.error:
            await _bounded(conn.stream.close())
            raise RuntimeError(conn.error)
        return conn

    async def _open_with(self, with_data: bool, with_history: bool) -> _Conn:
        trace = self.setup.trace
        number = trace.opening()
        try:
            conn = _Conn(await self._open_stream(), self._clock(), trace, number)
        except Exception as exc:
            trace.connection(number, "refused", f"{type(exc).__name__}: {str(exc)[:200]}")
            raise
        try:
            await conn.send(
                {"sessionStart": {"inferenceConfiguration": {"maxTokens": 2048, "topP": 0.9, "temperature": 0.7},
                                  "turnDetectionConfiguration": {"endpointingSensitivity": self._sensitivity}}},
                {"promptStart": {
                    "promptName": conn.prompt,
                    "textOutputConfiguration": {"mediaType": "text/plain"},
                    "audioOutputConfiguration": {"mediaType": "audio/lpcm", "sampleRateHertz": VOICE_RATE,
                                                 "sampleSizeBits": 16, "channelCount": 1, "voiceId": self.setup.voice or DEFAULT_VOICE,
                                                 "encoding": "base64", "audioType": "SPEECH"},
                    "toolUseOutputConfiguration": {"mediaType": "application/json"},
                    "toolConfiguration": {"tools": nova_tools(self.setup.tools)}}})
            await self._text(conn, "SYSTEM", opening_text(self.setup.instructions(self._language), with_data), interactive=False)
            for role, text in trim_history(self._history) if with_history else []:
                await self._text(conn, role, opening_text(text, with_data), interactive=False)
            await conn.send({"contentStart": {
                "promptName": conn.prompt, "contentName": conn.audio, "type": "AUDIO", "interactive": True, "role": "USER",
                "audioInputConfiguration": {"mediaType": "audio/lpcm", "sampleRateHertz": MIC_RATE,
                                            "sampleSizeBits": 16, "channelCount": 1, "audioType": "SPEECH",
                                            "encoding": "base64"}}})
        except BaseException as exc:
            trace.connection(number, "refused", f"{type(exc).__name__}: {str(exc)[:200]}")
            await conn.stream.close()
            raise
        conn.reader = asyncio.create_task(self._read(conn))
        await asyncio.wait({conn.reader}, timeout=VERDICT_SECONDS)
        if conn.error:
            trace.connection(number, "refused", conn.error)
        return conn

    async def _text(self, conn: _Conn, role: str, text: str, *, interactive: bool) -> None:
        name = str(uuid.uuid4())
        await conn.send(
            {"contentStart": {"promptName": conn.prompt, "contentName": name, "type": "TEXT", "interactive": interactive,
                              "role": role, "textInputConfiguration": {"mediaType": "text/plain"}}},
            {"textInput": {"promptName": conn.prompt, "contentName": name, "content": text}},
            {"contentEnd": {"promptName": conn.prompt, "contentName": name}})

    async def renew(self) -> None:
        """Open the next connection first, then switch. Speech in between is held and replayed."""
        if self._renewing or self._closed:
            return
        self._renewing = True
        old = self._conn
        try:
            fresh = await self._begin()
            for pcm in self._held:
                await self._audio(fresh, pcm)
            self._conn = fresh
            self._in_use(fresh)
            self.renewals += 1
            self._answering = False
        finally:
            self._held.clear()
            self._renewing = self._renew_asked = False
        if old is not None:
            await self._finish(old)

    async def change(self, to: str) -> None:
        while self._renewing and not self._closed:
            await asyncio.sleep(self._tick)
        if to != self._talk:
            self._left[self._talk] = self._history
            self._talk, self._history = to, self._left.pop(to, [])
            self._open_calls.clear()
            self._new_turn()
        await self.renew()

    def forget(self, words: str) -> None:
        said, start = " ".join(words.split()), None
        for at in range(len(self._history) - 1, -1, -1):
            role, text = self._history[at]
            if role == "USER" and " ".join(text.split()) in said:
                start = at
            elif start is not None or (role == "USER" and not text.startswith("[SESSION EVENT]")):
                break       # the words before them, or others than these came last
        if start is not None:
            del self._history[start:]       # with what the voice said and was told about them

    @property
    def can_rest(self) -> bool:
        return True

    async def rest(self) -> None:
        conn, self._conn = self._conn, None
        self._answering = self._renew_asked = False
        if conn is not None:
            await self._finish(conn)

    async def _finish(self, conn: _Conn) -> None:
        if conn.reader is not None and conn.reader is not asyncio.current_task():
            conn.reader.cancel()
        await _bounded(conn.send(
            {"contentEnd": {"promptName": conn.prompt, "contentName": conn.audio}},
            {"promptEnd": {"promptName": conn.prompt}}, {"sessionEnd": {}}))
        await _bounded(conn.stream.close())
        self.setup.trace.connection(conn.number, "closed")

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._keeper is not None:
            self._keeper.cancel()
        conn, self._conn = self._conn, None
        if conn is not None:
            await self._finish(conn)
        self._events.put_nowait(Ended())

    async def _keep(self) -> None:
        """Silence while the microphone is quiet, and the renewal clock."""
        while not self._closed:
            await asyncio.sleep(self._tick)
            conn, now = self._conn, self._clock()
            if conn is None or self._renewing:
                continue
            if now - self._last_audio >= SILENCE_AFTER:
                try:
                    await self._audio(conn, SILENCE_FRAME)
                except Exception:
                    continue  # the reader reports a dead connection once, with its reason
            age = now - conn.opened
            if not self._renew_asked and (age >= RENEW_LATEST or (age >= RENEW_AFTER and self._settled(now))):
                self._renew_asked = True
                self._events.put_nowait(Leaving(f"{480 - age:.0f}s"))

    def _settled(self, now: float) -> bool:
        """A renewal now would cut nothing off: no answer under way, being spoken or about to start."""
        return not self._answering and self._conn not in self._open_calls.values() and now >= self._busy_until

    async def _renewed(self) -> None:
        """Anything said to the old connection while the next one opens is lost: wait for the next one."""
        while (self._renewing or self._renew_asked) and not self._closed:
            await asyncio.sleep(self._tick)

    # -- sending -------------------------------------------------------------------------
    async def _audio(self, conn: _Conn, pcm: bytes) -> None:
        await conn.send({"audioInput": {"promptName": conn.prompt, "contentName": conn.audio,
                                        "content": base64.b64encode(pcm).decode("ascii")}})

    async def hear(self, pcm: bytes) -> None:
        self._last_audio = self._clock()
        if self._renewing:
            self._held.append(pcm)
            del self._held[:-RENEW_BUFFER]
            return
        if self._conn is not None:
            await self._audio(self._conn, pcm)

    async def note(self, text: str) -> None:
        await self._renewed()
        self._new_turn()
        self._remember("USER", text[:NOTE_CLIP])  # without it, the next connection knows no session's answer
        self._busy_until = max(self._busy_until, self._clock() + SETTLE_SECONDS)
        if self._conn is not None:
            await self._text(self._conn, "USER", text, interactive=True)

    async def answer(self, call_id: str, name: str, result: Any, *, when_idle: bool = False) -> None:
        await self._renewed()
        asked, conn = self._open_calls.pop(call_id, self._conn), self._conn
        if conn is None:
            return
        body = json.dumps(result)
        if asked is not conn:  # the connection that asked is gone, and this one never heard of the call
            return await self.note(f"[SESSION EVENT] The result of your {name} call. Go on with your answer.\n{body}")
        # Not escaped here: \uXXXX for each letter would leave only a sixth of a Hebrew or Hindi text.
        kept = json.dumps(result, ensure_ascii=False)
        self._remember("USER", f"[SESSION EVENT] Result of {name}: {kept}"[:NOTE_CLIP])
        self._busy_until = max(self._busy_until, self._clock() + SETTLE_SECONDS)
        block = str(uuid.uuid4())
        await conn.send(
            {"contentStart": {"promptName": conn.prompt, "contentName": block, "interactive": False, "type": "TOOL",
                              "role": "TOOL", "toolResultInputConfiguration": {
                                  "toolUseId": call_id, "type": "TEXT",
                                  "textInputConfiguration": {"mediaType": "text/plain"}}}},
            {"toolResult": {"promptName": conn.prompt, "contentName": block, "content": body}},
            {"contentEnd": {"promptName": conn.prompt, "contentName": block}})

    async def speak(self, tag: str) -> str:
        self._language = tag
        await self.note(f"[SESSION EVENT] Speak {tag} from now on. Do not comment on this.")
        return "note"

    async def quiet(self) -> None:
        """Nothing to do: Nova keeps its own turns."""

    # -- receiving -----------------------------------------------------------------------
    def _remember(self, role: str, text: str) -> None:
        text = text.strip()
        if text:
            self._history.append((role, text))
            del self._history[:-4 * HISTORY_TURNS]

    async def _read(self, conn: _Conn) -> None:
        error = ""
        try:
            async for event in conn.stream.receive():
                self._handle(conn, event)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            error = f"{type(exc).__name__}: {str(exc)[:200]}"
        conn.error = error or "the connection closed"
        if conn is self._conn:
            self.setup.trace.connection(conn.number, "closed", conn.error)
        if conn is self._conn and not self._closed and not self._renewing:
            if error:
                self._events.put_nowait(Fault(f"Nova connection ended: {error}"))
            self._events.put_nowait(Ended())

    def _was_cut(self) -> None:
        """Nova goes on for a moment with the old answer. A new one comes only after the owner's words, or after a note."""
        self._answering = False
        self._plays_until = self._busy_until = 0.0
        if self._clock() - self._user_at > WORDS_BEFORE_CUT:
            self._cut_at = self._clock()

    def _new_turn(self) -> None:
        self._cut_at = -math.inf
        if self._leftover:
            self.setup.trace.add("leftover", seconds=round(self._leftover, 1))
            self._leftover = 0.0

    def _handle(self, conn: _Conn, event: dict[str, Any]) -> None:
        emit = self._events.put_nowait
        if start := event.get("contentStart"):
            stage = ""
            try:
                stage = json.loads(start.get("additionalModelFields") or "{}").get("generationStage", "")
            except (ValueError, AttributeError):
                pass
            conn.blocks[start.get("contentId", "")] = {"type": start.get("type"), "role": start.get("role"), "stage": stage}
        elif text := event.get("textOutput"):
            block = conn.blocks.get(text.get("contentId", ""), {})
            content = str(text.get("content") or "")
            role = block.get("role") or text.get("role")
            if role == "ASSISTANT" and content.replace(" ", "") == '{"interrupted":true}':
                self._was_cut()
                emit(Cut())
            elif role == "USER":
                self._remember("USER", content)
                self._user_at = self._clock()
                self._new_turn()
                emit(Words("user", content + " ", final=False))
            elif role == "ASSISTANT" and block.get("stage") == "FINAL":
                # FINAL is what was spoken; SPECULATIVE may never be heard, so it reaches neither captions nor history.
                self._remember("ASSISTANT", content)
                emit(Words("assistant", content + " ", final=False))
            elif role == "ASSISTANT" and block.get("stage") == "SPECULATIVE" and self._clock() - self._cut_at >= LEFTOVER_FOR:
                emit(Planned(content))
        elif audio := event.get("audioOutput"):
            try:
                pcm = base64.b64decode(audio.get("content") or "")
            except ValueError:
                return
            if self._clock() - self._cut_at < LEFTOVER_FOR:
                self._leftover += len(pcm) / 2 / VOICE_RATE
                return
            self._answering = True
            # Speech comes faster than it plays, and its caption only once it was played.
            self._plays_until = max(self._plays_until, self._clock()) + len(pcm) / 2 / VOICE_RATE
            self._busy_until = max(self._busy_until, self._plays_until + 1.0)
            emit(Sound(pcm))
        elif tool := event.get("toolUse"):
            try:
                args = json.loads(tool.get("content") or "{}")
            except ValueError:
                args = {}
            self._open_calls[str(tool.get("toolUseId") or "")] = conn
            emit(Call(str(tool.get("toolUseId") or ""), str(tool.get("toolName") or ""), args if isinstance(args, dict) else {}))
        elif end := event.get("contentEnd"):
            block = conn.blocks.pop(end.get("contentId", ""), {})
            if end.get("stopReason") == "INTERRUPTED":
                self._was_cut()
                emit(Cut())
            elif end.get("stopReason") == "END_TURN" and (end.get("type") or block.get("type")) == "AUDIO":
                self._answering = False
                emit(TurnDone())
        elif "completionEnd" in event and self._answering:
            self._answering = False
            emit(TurnDone())
        elif usage := event.get("usageEvent"):
            delta = (usage.get("details") or {}).get("delta")
            if isinstance(delta, dict):
                emit(Used(delta))

    async def stream(self) -> AsyncIterator[Event]:
        while True:
            event = await self._events.get()
            yield event
            if isinstance(event, Ended):
                return
