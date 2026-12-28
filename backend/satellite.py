"""A room speaker as a Kiro Voice caller (demo): one Wyoming server that Home Assistant uses as the
speech-to-text and text-to-speech of a "Kiro Voice demo" pipeline.

    Dot --wake, mic--> HA pipeline --audio--> [STT here] --> parakeet (text) --> HA local sentence?
        yes: give HA the text; HA runs it; [TTS here] relays pocket-tts.            (no Kiro call)
        no:  open a Kiro Voice call, play it the words; give HA the hand-off sentence;
             HA's hand-off automation answers; [TTS here] streams the call's voice instead.
    In a call, later turns go to the call live, and after each answer the Dot is asked to listen again.

Home Assistant keeps the Dot, its timers and automations. Turning the Dot's Assistant back to the old one undoes all of it.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .call_floor import is_speech
from .wyoming import audio_format, read_event, write_event

log = logging.getLogger("kiro-voice.satellite")

HANDOFF_TEXT = "kiro voice handoff now"          # STT -> HA: matched by the hand-off automation only
HANDOFF_SPEECH = "kiro voice is answering"       # HA -> TTS (+ a number, so HA's TTS cache never replays one)
LISTEN_CUE = "kiro voice listening"              # start_conversation's message: a short silence
MIC_RATE, VOICE_RATE = 16000, 24000
FRAME = 3200                                     # 100 ms at 16 kHz, under the call's MAX_FRAME
TRAILING_SILENCE = b"\x00" * 9600                # 300 ms: the model's own turn detection needs an end
FIRST_SOUND_WAIT = 25.0
GAP_WAIT = 8.0                                   # a pause in the voice longer than this ends the answer
AFTER_TURN = 1.5                                 # more may come after a turn ends (a tool result)
CALL_QUIET = 15                                  # 1.5 s of paced silence after a turn: Gemini's turn end needs it


@dataclass
class Config:
    bind: str
    port: int
    allow: list[str]
    stt: tuple[str, int]
    tts: tuple[str, int]
    tts_voice: str = ""
    satellite: str = ""
    room: str = ""
    idle_hangup: float = 25.0
    language: str = "en"
    provider: str = ""                              # "" = the app's own choice; "test" = a tone, no vendor
    satellite_select: str = ""                      # the Dot's Assistant select: listen again only while it is ours
    pipeline_name: str = "Kiro Voice demo"

    @staticmethod
    def load(root: Path) -> "Config | None":
        try:
            raw = json.loads((root / "satellite.json").read_text())
            if not raw.get("enabled", True):
                return None
            return Config(bind=str(raw["bind"]), port=int(raw["port"]), allow=[str(a) for a in raw["allow"]],
                          stt=(str(raw["stt"][0]), int(raw["stt"][1])), tts=(str(raw["tts"][0]), int(raw["tts"][1])),
                          tts_voice=str(raw.get("tts_voice", "")), satellite=str(raw.get("satellite", "")),
                          room=str(raw.get("room", "")), idle_hangup=float(raw.get("idle_hangup", 25)),
                          language=str(raw.get("language", "en")), provider=str(raw.get("provider", "")),
                          satellite_select=str(raw.get("satellite_select", "")),
                          pipeline_name=str(raw.get("pipeline_name", "Kiro Voice demo")))
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            return None


class _Mark:
    def __init__(self, name: str) -> None:
        self.name = name


TURN_DONE, CUT = _Mark("turn_done"), _Mark("cut")


class SatellitePage:
    """Stands where a browser page stands for `Calls.run`: words go in as messages, the voice comes out here."""

    def __init__(self) -> None:
        self._inbox: asyncio.Queue[bytes | str | None] = asyncio.Queue()
        self.voice: asyncio.Queue[bytes | _Mark] = asyncio.Queue()
        self.live = asyncio.Event()
        self.closed = asyncio.Event()
        self.tools = 0
        self.error = ""

    # what Calls.run calls
    async def opened(self) -> None:
        pass

    async def send_json(self, message: dict[str, Any]) -> None:
        kind = message.get("t")
        if kind == "state" and message.get("state") == "listening":
            self.live.set()
        elif kind == "turn_complete":
            self.voice.put_nowait(TURN_DONE)
        elif kind == "interrupted":
            self.drain()
            self.voice.put_nowait(CUT)
        elif kind == "tool":
            self.tools += 1 if message.get("status") == "start" else -1 if message.get("status") == "done" else 0
            self.tools = max(self.tools, 0)
        elif kind == "error":
            self.error = str(message.get("message") or message.get("code") or "error")[:200]
            log.warning("satellite: call error: %s", message.get("code") or "?")

    async def send_bytes(self, sound: bytes) -> None:
        self.voice.put_nowait(sound)

    async def close(self, _code: int) -> None:
        self.closed.set()
        self._inbox.put_nowait(None)
        self.voice.put_nowait(CUT)

    async def messages(self) -> Any:
        while (item := await self._inbox.get()) is not None:
            yield item

    # what the bridge calls
    def put(self, item: bytes | dict[str, Any]) -> None:
        self._inbox.put_nowait(item if isinstance(item, bytes) else json.dumps(item))

    def hear(self, pcm: bytes) -> None:
        for at in range(0, len(pcm), FRAME):
            piece = pcm[at:at + FRAME]
            if len(piece) % 2:
                piece = piece[:-1]
            if piece:
                self.put(piece)

    def drain(self) -> None:
        with contextlib.suppress(asyncio.QueueEmpty):
            while True:
                self.voice.get_nowait()

    def hang_up(self) -> None:
        self._inbox.put_nowait(None)


@dataclass
class Turn:
    """What one wake of the Dot did, for the log and the demo's latency table."""
    started: float = field(default_factory=time.monotonic)
    route: str = ""
    text: str = ""
    first_sound: float = 0.0

    def line(self) -> str:
        lag = f"{self.first_sound - self.started:.2f}s" if self.first_sound else "-"
        return f"route={self.route} audio_start->first_voice_byte={lag}"


class Satellite:
    def __init__(self, cfg: Config, *, calls: Any, desk: Any, home: Any, open_connection: Any = None) -> None:
        self.cfg, self._calls, self._desk, self._home = cfg, calls, desk, home
        self._open = open_connection or asyncio.open_connection
        self._server: asyncio.base_events.Server | None = None
        self.page: SatellitePage | None = None
        self._call_task: asyncio.Task[Any] | None = None
        self._handoff_pending = False
        self._replying = False
        self._stop_reply = asyncio.Event()
        self._after: asyncio.Task[Any] | None = None
        self._quiet: asyncio.Task[Any] | None = None
        self.turn: Turn | None = None
        self.history: list[str] = []

    # -- server ------------------------------------------------------------------------------------
    async def start(self) -> None:
        self._server = await asyncio.start_server(self._client, self.cfg.bind, self.cfg.port)
        log.info("satellite: listening on %s:%d for %s", self.cfg.bind, self.cfg.port, ",".join(self.cfg.allow))

    async def close(self) -> None:
        await self._end_call("app stopping")
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = (writer.get_extra_info("peername") or ("?",))[0]
        if peer not in self.cfg.allow:
            log.warning("satellite: refused a connection from %s", peer)
            writer.close()
            return
        try:
            await self._serve(reader, writer)
        except Exception as exc:
            log.error("satellite: connection failed: %s", type(exc).__name__)
        finally:
            writer.close()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        stt: _Hearing | None = None
        streaming: list[str] | None = None
        while (event := await read_event(reader)) is not None:
            kind = event.type
            if kind == "describe":
                await write_event(writer, "info", self.info())
            elif kind == "transcribe":
                stt = _Hearing(self, event.data.get("language") or self.cfg.language)
            elif kind == "audio-start" and stt is not None:
                await stt.begin()
            elif kind == "audio-chunk" and stt is not None and event.payload:
                await stt.chunk(event.payload)
            elif kind == "audio-stop" and stt is not None:
                text = await stt.end()
                await write_event(writer, "transcript", {"text": text})
                stt = None
            elif kind == "synthesize-start":
                streaming = []
            elif kind == "synthesize-chunk" and streaming is not None:
                streaming.append(str(event.data.get("text") or ""))
            elif kind == "synthesize" and streaming is None:
                await self._speak(writer, str(event.data.get("text") or ""), streamed=False)
            elif kind == "synthesize-stop" and streaming is not None:
                await self._speak(writer, "".join(streaming), streamed=True)
                streaming = None
            elif kind == "ping":
                await write_event(writer, "pong", {"text": event.data.get("text")})

    def info(self) -> dict[str, Any]:
        who = {"name": "Kiro Voice", "url": "https://github.com/EzzatQ/kiro-voice"}
        langs = [self.cfg.language]
        return {
            "asr": [{"name": "kiro-satellite", "description": "Kiro Voice satellite (demo)", "attribution": who,
                     "installed": True, "version": "0.1.0", "supports_transcript_streaming": False,
                     "models": [{"name": "kiro-satellite", "description": "local sentences first, then Kiro Voice",
                                 "attribution": who, "installed": True, "languages": langs, "version": "0.1.0"}]}],
            "tts": [{"name": "kiro-satellite", "description": "Kiro Voice satellite (demo)", "attribution": who,
                     "installed": True, "version": "0.1.0", "supports_synthesize_streaming": True,
                     "voices": [{"name": "kiro", "description": "pocket-tts for HA, Kiro Voice for the call",
                                 "attribution": who, "installed": True, "languages": langs, "version": "0.1.0"}]}],
        }

    # -- the call ----------------------------------------------------------------------------------
    @property
    def in_call(self) -> bool:
        return self.page is not None and not self.page.closed.is_set()

    async def _open_call(self) -> SatellitePage:
        page = self.page = SatellitePage()
        if self._desk is not None:
            self._desk.room = self.cfg.room or "a room"
        self._call_task = asyncio.create_task(self._calls.run(page, page.messages()))
        start: dict[str, Any] = {"t": "start", "again": True}
        if self.cfg.provider:
            start["provider"] = self.cfg.provider
        page.put(start)
        try:
            async with asyncio.timeout(12):
                await page.live.wait()
        except TimeoutError:
            log.warning("satellite: the call did not start (%s)", page.error or "timeout")
            await self._end_call("did not start")
            raise
        log.info("satellite: call started")
        return page

    async def _end_call(self, why: str) -> None:
        page, task = self.page, self._call_task
        self.page = self._call_task = None
        self._handoff_pending = False
        if self._after is not None:
            self._after.cancel()
        if self._desk is not None:
            self._desk.room = ""
        if page is None:
            return
        log.info("satellite: call ends (%s)", why)
        page.put({"t": "stop"})
        page.hang_up()
        if task is not None:
            with contextlib.suppress(Exception):
                async with asyncio.timeout(10):
                    await task

    def quiet_after(self) -> None:
        """Silence after the speech, in real time: the Dot stops sending audio when its VAD ends the turn."""
        page = self.page
        if page is None:
            return

        async def feed() -> None:
            for _ in range(CALL_QUIET):
                if page.closed.is_set() or not page.voice.empty():
                    return
                page.put(b"\x00" * FRAME)
                await asyncio.sleep(FRAME / 2 / MIC_RATE)
        self._quiet = asyncio.create_task(feed())

    def test_answer(self) -> None:
        """The test provider has no voice: a tone answers instead, so the path can be checked without a vendor."""
        page = self.page
        if self.cfg.provider == "test" and page is not None:
            page.put({"t": "tone"})

            async def done() -> None:
                await asyncio.sleep(0.5)
                page.voice.put_nowait(TURN_DONE)
            asyncio.get_running_loop().create_task(done())

    def barge(self) -> None:
        """The owner woke the Dot while it spoke: the old answer must stop at once."""
        if self._replying:
            self._stop_reply.set()
        if self._after is not None:
            self._after.cancel()

    # -- speaking ----------------------------------------------------------------------------------
    async def _speak(self, writer: asyncio.StreamWriter, text: str, *, streamed: bool) -> None:
        said = text.strip().lower()
        if said == LISTEN_CUE:
            await self._silence(writer, 0.15)
        elif said.startswith(HANDOFF_SPEECH) and self.in_call and self._handoff_pending:
            self._handoff_pending = False
            await self._stream_voice(writer)
        elif said.startswith(HANDOFF_SPEECH):
            await self._relay_tts(writer, "Sorry, Kiro Voice could not start.")
        else:
            await self._relay_tts(writer, text)
        if streamed:
            await write_event(writer, "synthesize-stopped")

    async def _silence(self, writer: asyncio.StreamWriter, seconds: float) -> None:
        await write_event(writer, "audio-start", audio_format(VOICE_RATE))
        await write_event(writer, "audio-chunk", audio_format(VOICE_RATE), b"\x00" * (int(VOICE_RATE * seconds) * 2))
        await write_event(writer, "audio-stop")

    async def _relay_tts(self, writer: asyncio.StreamWriter, text: str) -> None:
        """HA's own answers keep today's voice: pocket-tts, through here."""
        reader2, writer2 = await self._open(*self.cfg.tts)
        try:
            data: dict[str, Any] = {"text": text}
            if self.cfg.tts_voice:
                data["voice"] = {"name": self.cfg.tts_voice}
            await write_event(writer2, "synthesize", data)
            while (event := await read_event(reader2)) is not None:
                if event.type in ("audio-start", "audio-chunk", "audio-stop"):
                    if self.turn and event.type == "audio-chunk" and not self.turn.first_sound:
                        self.turn.first_sound = time.monotonic()
                    await write_event(writer, event.type, event.data, event.payload)
                if event.type == "audio-stop":
                    break
        finally:
            writer2.close()
        self._log_turn()

    async def _stream_voice(self, writer: asyncio.StreamWriter) -> None:
        page = self.page
        assert page is not None
        self._replying, sounded = True, False
        self._stop_reply.clear()
        fmt = audio_format(VOICE_RATE)
        await write_event(writer, "audio-start", fmt)
        try:
            wait = FIRST_SOUND_WAIT
            while not self._stop_reply.is_set():
                item = await self._next(page, wait)
                if item is None:                        # nothing came in time
                    if page.tools:                      # a tool is still working: keep the line open
                        continue
                    break
                if item is CUT:
                    break
                if item is TURN_DONE:
                    wait = AFTER_TURN if sounded else FIRST_SOUND_WAIT
                    continue
                assert isinstance(item, bytes)
                if not sounded and self.turn:
                    self.turn.first_sound = time.monotonic()
                sounded, wait = True, GAP_WAIT
                await write_event(writer, "audio-chunk", fmt, item)
        finally:
            self._replying = False
            await write_event(writer, "audio-stop")
            page.put({"t": "playback", "idle": True})
            self._log_turn()
        if sounded and not self._stop_reply.is_set() and self.in_call:
            self._after = asyncio.create_task(self._listen_again())
        elif not sounded and not self._stop_reply.is_set() and self.in_call:
            log.warning("satellite: the call gave no sound; hanging up")
            await self._end_call("no answer")

    async def _next(self, page: SatellitePage, wait: float) -> bytes | _Mark | None:
        stop = asyncio.create_task(self._stop_reply.wait())
        get = asyncio.create_task(page.voice.get())
        done, _ = await asyncio.wait({stop, get}, timeout=wait, return_when=asyncio.FIRST_COMPLETED)
        stop.cancel()
        if get in done:
            return get.result()
        get.cancel()
        return CUT if stop in done else None

    async def _listen_again(self) -> None:
        """When the Dot has finished saying the answer, it listens again without the wake word."""
        try:
            if self._home is None or not self.cfg.satellite:
                return
            if self.cfg.satellite_select and await self._home.state(self.cfg.satellite_select) != self.cfg.pipeline_name:
                return                      # the Dot is on another assistant (a test, or the switch is off)
            for _ in range(240):            # up to 60 s of speech still in the Dot's buffer
                if await self._home.state(self.cfg.satellite) == "idle":
                    break
                await asyncio.sleep(0.25)
            await self._home.call_service("assist_satellite", "start_conversation", {
                "entity_id": self.cfg.satellite, "start_message": LISTEN_CUE, "preannounce": False})
            await asyncio.sleep(self.cfg.idle_hangup)
            await self._end_call("nobody spoke")          # a new turn cancels this first
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            log.warning("satellite: could not listen again: %s", type(exc).__name__)

    def _log_turn(self) -> None:
        if self.turn is not None:
            line = self.turn.line()
            log.info("satellite: turn %s", line)
            self.history.append(f"{time.strftime('%H:%M:%S')} {line}")
            del self.history[:-50]
            self.turn = None


class _Hearing:
    """One wake: HA streams what the owner says, the transcript goes back when they stop."""

    def __init__(self, sat: Satellite, language: str) -> None:
        self.sat, self.language = sat, language
        self.audio = bytearray()
        self.spoke = False
        self._stt: tuple[asyncio.StreamReader, asyncio.StreamWriter] | None = None
        self._live = False

    async def begin(self) -> None:
        sat = self.sat
        sat.barge()
        sat.turn = Turn()
        if sat._after is not None:
            sat._after.cancel()
        self._live = sat.in_call
        if not self._live:
            try:
                self._stt = await sat._open(*sat.cfg.stt)
                await write_event(self._stt[1], "transcribe", {"language": self.language})
                await write_event(self._stt[1], "audio-start", audio_format(MIC_RATE))
            except OSError as exc:
                log.warning("satellite: parakeet unreachable: %s", type(exc).__name__)
                self._stt = None

    async def chunk(self, pcm: bytes) -> None:
        if is_speech(pcm):
            self.spoke = True
        if self._live and self.sat.page is not None:
            self.sat.page.hear(pcm)
            return
        self.audio += pcm
        if self._stt is not None:
            with contextlib.suppress(OSError):
                await write_event(self._stt[1], "audio-chunk", audio_format(MIC_RATE), pcm)

    async def end(self) -> str:
        sat = self.sat
        if self._live:
            if not self.spoke:
                sat.turn = None
                asyncio.create_task(sat._end_call("silence after the answer"))
                return ""
            sat.quiet_after()
            sat._handoff_pending = True
            sat.test_answer()
            if sat.turn:
                sat.turn.route = "kiro-call"
            return HANDOFF_TEXT
        text = await self._transcript()
        if sat.turn:
            sat.turn.text = text
        if not text:
            sat.turn = None
            return ""
        local = False
        if sat._home is not None:
            try:
                local = await sat._home.local_match(text)
            except Exception as exc:
                log.warning("satellite: local check failed (%s): answering locally", type(exc).__name__)
                local = True            # without HA's answer the safe side is HA
        if local or sat._home is None:
            if sat.turn:
                sat.turn.route = "local"
            return text
        if sat.turn:
            sat.turn.route = "kiro-new"
        sat._handoff_pending = True
        asyncio.create_task(self._into_new_call(bytes(self.audio)))
        return HANDOFF_TEXT

    async def _into_new_call(self, audio: bytes) -> None:
        sat = self.sat
        try:
            page = await sat._open_call()
        except Exception:
            sat._handoff_pending = False
            if sat.page is not None:
                await sat._end_call("failed")
            return
        page.hear(audio)
        sat.quiet_after()
        sat.test_answer()

    async def _transcript(self) -> str:
        if self._stt is None:
            return ""
        reader, writer = self._stt
        try:
            # A streaming recogniser keeps the last syllables until more sound follows them.
            await write_event(writer, "audio-chunk", audio_format(MIC_RATE), TRAILING_SILENCE)
            await write_event(writer, "audio-stop")
            async with asyncio.timeout(15):
                while (event := await read_event(reader)) is not None:
                    if event.type == "transcript":
                        return str(event.data.get("text") or "").strip()
        except (TimeoutError, OSError):
            log.warning("satellite: no transcript from parakeet")
        finally:
            writer.close()
        return ""
