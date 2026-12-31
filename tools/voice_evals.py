"""Calls a real voice model with spoken questions and judges what it says and does. This costs money.

    python tools/voice_evals.py --list
    python tools/voice_evals.py [parts of names] [--repeat 3] [--minutes 90] [--provider nova]

The prompt, the tools and the whole call are the app's own. Kiro Crew is a stand-in with invented sessions, so nothing
reaches a real one. The voice service is the one chosen in Kiro Voice on this computer: its AWS profile with the account
that was confirmed there, or its saved key. Neither is copied, printed or written to the report. Where Kiro Voice is not
set up, --aws-profile names the profile that pays for Nova.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import logging
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from array import array
from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import aws, claims, providers  # noqa: E402
from backend.call import Call  # noqa: E402
from backend.call_news import REST_AFTER_ASKING  # noqa: E402
from backend.crew import CrewError  # noqa: E402
from backend.orchestrator import Orchestrator  # noqa: E402
from backend.live import same_reply  # noqa: E402
from backend.providers import link as links  # noqa: E402
from backend.settings import Settings  # noqa: E402
from tools import voice_results  # noqa: E402

MIC_RATE, VOICE_RATE = 16_000, 24_000
FRAME = bytes(3200)             # 100 ms of silence, as an open microphone sends it
QUIET = 3.0                     # nothing said or done for this long: the voice is finished
ANSWER_WITHIN, TURN_WITHIN = 20.0, 75.0
TOLD_WITHIN = REST_AFTER_ASKING + ANSWER_WITHIN      # news on another subject waits for a rest
CASE_WITHIN = 420.0
CLOSED_WITHIN = 30.0
KEPT = ("language", "patience", "voiceName")     # of the owner's settings: what changes how the voice speaks and listens
SENDS = ("start_task", "send_to_task", "relay_user_request")


class Stop(Exception):
    """The case cannot go on: a step it builds on did not happen."""


class NoResult(Exception):
    """The voice could not be tried, which says nothing about how well it does. The text is an error code."""


class Clock:
    def __init__(self, speed: float = 1.0) -> None:
        self.speed, self._zero, self._wall = speed, time.monotonic(), time.time()

    def __call__(self) -> float:
        return self._zero + (time.monotonic() - self._zero) * self.speed

    def wall(self) -> float:
        return self._wall + self() - self._zero

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds / self.speed)


# -- the owner's voice -----------------------------------------------------------------------------------------------
MAC_VOICES = {"en": "Samantha", "es": "Mónica", "de": "Anna", "fr": "Thomas"}


class Speech:
    """Speaks the owner's lines with the computer's own voice: `say` on a Mac, `espeak-ng` elsewhere."""

    def __init__(self, folder: Path) -> None:
        self._folder, self._made = folder, {}
        self._one = threading.Lock()     # calls run side by side, and two lines must not share a file
        self._tool = next((t for t in ("say", "espeak-ng") if shutil.which(t)), "")

    @property
    def ready(self) -> bool:
        return bool(self._tool)

    def __call__(self, text: str, language: str) -> bytes:
        if (made := self._made.get((text, language))) is not None:
            return made                  # not behind the line that another call has made just now: it would come late
        with self._one:
            return self._spoken(text, language)

    def _spoken(self, text: str, language: str) -> bytes:
        if (text, language) not in self._made:
            path = self._folder / f"{len(self._made)}.wav"
            if self._tool == "say":
                command = ["say", "-v", MAC_VOICES[language], "-o", str(path), "--file-format=WAVE", f"--data-format=LEI16@{MIC_RATE}", text]
            else:
                command = ["espeak-ng", "-v", language, "-s", "150", "-w", str(path), text]
            subprocess.run(command, check=True, capture_output=True, timeout=60)
            self._made[text, language] = read_wave(path)
        return self._made[text, language]


def read_wave(path: Path) -> bytes:
    with wave.open(str(path), "rb") as file:
        if file.getsampwidth() != 2 or file.getnchannels() != 1:
            raise ValueError("not 16-bit mono")
        rate, sound = file.getframerate(), array("h", file.readframes(file.getnframes()))
    if rate != MIC_RATE:
        sound = array("h", (sound[i * rate // MIC_RATE] for i in range(len(sound) * MIC_RATE // rate)))
    return sound.tobytes()


# -- an invented Kiro Crew -------------------------------------------------------------------------------------------
class World:
    """Sessions and Bots that do nothing by themselves: a case says what they answer."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self.rows: dict[str, dict[str, Any]] = {}
        self.sent: list[tuple[str, str]] = []       # session title, text
        self.stopped: list[str] = []
        self.queues: dict[str, list[dict[str, Any]]] = {}       # Kiro Crew's own, for the sessions the voice started
        self.refusing = False
        self.summaries: dict[str, dict[str, Any]] = {}      # Kiro Crew's, for the sessions the voice started
        self.newer: dict[str, dict[str, Any]] = {}          # what bringing one up to date gives
        self.bots = [{"id": "research", "name": "Research", "description": "Looks things up on the web", "busy": False}]     # the ones the owner ticked for the app
        self.add("Login page", "Should the error message be red or orange?", needs_input=True, minutes=4)
        self.add("Weekly report", "Collecting the numbers for the weekly report.", running=True, minutes=1)
        self.add("Photo backup", "The photo backup is finished. All 812 photos are on the new disk.", minutes=50)
        # The app looks for a Bot's answer only in a chat with a key like this.
        self.add("Research", "Ready when you are.", key="member-research.memory-member-research-1", bot="Research", bot_agent="research", minutes=90)

    def add(self, title: str, reply: str = "", *, key: str = "", minutes: float = 0, **more: Any) -> str:
        key = key or re.sub(r"\W+", "-", title.lower())
        self.rows[key] = {"key": key, "title": title, "bot": "", "bot_agent": "", "running": False, "pending_approval": False, "needs_input": False,
                          "interrupted": False, "still_working": False, "queue_len": 0, "last_error": "", "last_role": "assistant", "total": 4 if reply else 0,
                          "last_message": reply[:80], "last_assistant": reply, "latest_reply": reply, "last_ts": self._clock.wall() - 60 * minutes, **more}
        return key

    def _row(self, title: str) -> dict[str, Any]:
        """The newest one with this title, "" for the newest one the voice started."""
        return [r for r in self.rows.values() if r["title"] == title or not title and r["key"].startswith("kiro-voice-")][-1]

    def answers(self, title: str, text: str, **more: Any) -> None:
        row = self._row(title)
        self.queues.pop(row["key"], None)       # this answers everything that waited
        plain = " ".join(re.sub(r"(?m)^\s*(?:\d+[.)]|[-*])\s+|[*`#]", "", text).split())         # as the session list shows it
        preview = plain if len(plain) <= 80 else plain[:79] + "…"
        full = text if same_reply(preview, text) else ""
        row.update({"running": False, "queue_len": 0, "needs_input": False, "pending_approval": False, "last_assistant": full or preview, "latest_reply": full, "last_message": preview,
                    "last_role": "assistant", "total": row["total"] + 1, "last_ts": self._clock.wall(), **more})

    def started(self) -> list[str]:
        return [r["title"] for r in self.rows.values() if r["key"].startswith("kiro-voice-")]

    async def create_session(self, name: str, title: str, agent: str = "") -> str:
        return self.add(title, key=name)

    async def file_session(self, key: str, folder: str) -> None: ...

    async def send_chat(self, key: str, text: str) -> dict[str, Any]:
        if self.refusing:
            raise CrewError("POST /api/chat -> HTTP 500", 500)
        row = self.rows[key]
        self.sent.append((row["title"], text))
        if row["running"] and key.startswith("kiro-voice-"):
            queue = self.queues.setdefault(key, [])
            queue.append({"id": f"q{len(self.sent)}", "text": text})
            row["queue_len"] = len(queue)
            return {"queued": True}
        row.update(running=True, needs_input=False, last_role="user", last_message=text[:80], total=row["total"] + 1, last_ts=self._clock.wall())
        return {"queued": False}

    async def get_slot(self, key: str, limit: int = 3) -> dict[str, Any]:
        if key not in self.rows:
            raise CrewError("gone", 404, "slot_not_found")
        return dict(self.rows[key])

    async def read_own(self, key: str) -> dict[str, Any]:
        return await self.get_slot(key)

    def sums_up(self, title: str, goals: list[dict[str, Any]], *, facts: tuple[str, ...] = (), stale: bool = False, newer: list[dict[str, Any]] | None = None, fixed: bool = False) -> None:
        """Kiro Crew's summary of a session the voice started, and the one it writes when asked; *fixed*: it can write none."""
        def body(intents: list[dict[str, Any]], old: bool) -> dict[str, Any]:
            return {"enabled": True, "stale": old, "intents": intents, "constraints": list(facts), "generate_state": "ready"}
        key = self._row(title)["key"]
        self.summaries[key], self.newer[key] = body(goals, stale), {} if fixed else body(newer or goals, False)

    async def read_summary(self, key: str) -> dict[str, Any]:
        return self.summaries.get(key) or {"enabled": False}

    async def write_summary(self, key: str, within: float) -> dict[str, Any]:
        if self.rows[key]["running"]:
            raise CrewError("POST summary: HTTP 409", 409, "summary_turn_running")
        await self._clock.sleep(8)      # it takes a model to write one
        if not self.newer[key]:
            raise CrewError("POST summary: HTTP 409", 409, "summary_unavailable")
        self.summaries[key] = self.newer[key]
        return self.summaries[key]

    async def list_slots(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.rows.values()]

    async def read_queue(self, key: str) -> list[dict[str, Any]]:
        return [dict(m) for m in self.queues.get(key, [])]

    async def cancel_queued(self, key: str, message_id: str) -> bool:
        left = [m for m in self.queues.get(key, []) if m["id"] != message_id]
        found = len(left) < len(self.queues.get(key, []))
        self.queues[key], self.rows[key]["queue_len"] = left, len(left)
        return found

    async def edit_queued(self, key: str, message_id: str, text: str) -> bool:
        found = [m for m in self.queues.get(key, []) if m["id"] == message_id]
        for m in found:
            m["text"] = text
        return bool(found)

    async def stop_session(self, key: str) -> None:
        self.queues.pop(key, None)
        self.stopped.append(self.rows[key]["title"])
        self.rows[key]["running"] = False

    async def list_bots(self) -> list[dict[str, Any]]:
        return [dict(b) for b in self.bots]

    async def ask_bot(self, bot: str, text: str, conversation: str = "") -> dict[str, Any]:
        raise CrewError("the Bot is asked in its chat", 403)

    async def search_memory(self, query: str, limit: int = 5) -> list[str]:
        return []

    async def notify(self, title: str, body: str) -> None: ...


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[^\W_]+", text.lower()) if len(w) > 3}


# -- one call --------------------------------------------------------------------------------------------------------
@dataclass
class Line:
    at: float
    who: str        # owner, heard, voice, tool, app, note
    text: str


class Conversation:
    """The owner's side of a call: a microphone, a loudspeaker, and what is written down for judging."""

    def __init__(self, provider: str, settings: Settings, speech: Callable[[str, str], bytes], *, clock: Clock,
                 make_link: Callable[[str, links.Setup], links.Link] = providers.make_link) -> None:
        self.settings, self.clock, self.world = settings, clock, World(clock)
        self._provider, self._speech, self._make = provider, speech, make_link
        self.desk = Orchestrator(self.world, settings, clock=clock.wall, sleep=clock.sleep)
        self.lines: list[Line] = []
        self.checks: list[tuple[str, bool]] = []
        self.calls: list[tuple[str, dict[str, Any], Any]] = []     # tool, arguments, result
        self.sounds: list[str] = []     # what the app rang for
        self.topic = ""                 # the subject that the page shows
        self.phases: list[str] = []     # and where it stands
        self.cuts = self.reconnects = 0
        self._zero = clock()
        self._call: Call | None = None
        self._jobs: list[asyncio.Task[None]] = []
        self._mic: deque[bytes] = deque()
        self._open_calls: dict[str, tuple[str, dict[str, Any]]] = {}     # asked by the voice and not answered to it
        self._playing, self._plays_until, self._active_at = False, 0.0, 0.0
        self._left: float | None = None     # seconds of the voice that are held back
        self.goes_on = 0                    # times the voice went on after it was held back
        self.quiet_at: float | None = None  # since when the voice is silent because the owner talked
        self._error = self._closed = ""

    # what the call sees as its page
    async def send_json(self, m: dict[str, Any]) -> None:
        kind = m["t"]
        if kind == "transcript":
            self._write("voice" if m["role"] == "assistant" else "heard", m["text"], whole=m["cumulative"], join=True)
        elif kind == "interrupted":
            self.cuts += 1
            self._plays_until, self._left = self.clock(), None
            self.quiet_at = self.quiet_at or self.clock()
            self._write("note", "The voice was interrupted.")
        elif kind == "hush":
            if m["on"]:
                self._left, self._plays_until, self.quiet_at = max(0.0, self._plays_until - self.clock()), math.inf, self.clock()
            elif self._left is not None:
                self._plays_until, self._left, self.quiet_at = self.clock() + self._left, None, None
                self.goes_on += 1
            self._write("note", "The voice is quiet at once." if m["on"] else "The voice goes on where it was.")
        elif kind == "state" and m["state"] == "reconnecting":
            self.reconnects += 1
            self._write("note", "A new connection was opened.")
        elif kind == "error":
            # The message can name an AWS profile or account, so only the code is kept.
            self._error = m.get("code") or "error"
            self._write("note", f"The app showed an error ({self._error}).")
            print(f"  {m['message']}", file=sys.stderr)
        elif kind == "topic":
            self.topic = m["topic"]["title"]
            self.phases.append(m["phase"])
        elif kind == "tool" and m["status"] == "done" and m["id"] in self._open_calls:      # the voice that asked is off the line
            name, args = self._open_calls.pop(m["id"])
            self.calls.append((name, args, {} if m["ok"] else {"error": "it failed"}))
            self._write("tool", f"{name}({json.dumps(args, ensure_ascii=False)}) -> {'done' if m['ok'] else 'failed'}")
            self._write("note", f"On the line now: {self.desk.line_name() or 'Kiro Voice'}.")
        elif kind == "held":
            self.sounds.append(m["kind"])
            self._write("note", f"A sound: an update waits ({m['kind']}).")
        elif kind == "closed":
            self._closed = m["reason"]
        if kind in ("transcript", "tool", "turn_complete", "interrupted"):
            self._active_at = self.clock()

    async def send_bytes(self, pcm: bytes) -> None:
        self._active_at = self.clock()
        self._playing = True
        seconds = len(pcm) / 2 / VOICE_RATE
        if self._left is not None:
            self._left += seconds
            return
        self._plays_until = max(self._plays_until, self.clock()) + seconds

    def _write(self, who: str, text: str, *, whole: bool = False, join: bool = False) -> None:
        last = self.lines[-1] if self.lines else None
        if join and last is not None and last.who == who:
            last.text = text if whole else last.text + text
        else:
            self.lines.append(Line(self.clock() - self._zero, who, text))

    def _tapped(self, name: str, setup: links.Setup) -> links.Link:
        """The real link, with its tool calls and the app's notes written down."""
        link = self._make(name, setup)
        stream, answer, note, open_calls = link.stream, link.answer, link.note, self._open_calls

        async def tapped_stream():
            async for event in stream():
                if isinstance(event, links.Call):
                    open_calls[event.id] = (event.name, event.args)
                yield event

        async def tapped_answer(call_id: str, name: str, result: Any, **more: Any) -> None:
            _name, args = open_calls.pop(call_id, (name, {}))
            self.calls.append((name, args, result))
            self._write("tool", f"{name}({json.dumps(args, ensure_ascii=False)}) -> {json.dumps(result, ensure_ascii=False)[:600]}")
            await answer(call_id, name, result, **more)

        async def tapped_note(text: str) -> None:
            self._write("app", text[:600])
            await note(text)
        link.stream, link.answer, link.note = tapped_stream, tapped_answer, tapped_note
        return link

    # the steps of a case
    async def start(self, session: str = "", again: bool = False) -> None:
        self.desk.start()
        self._call = Call(page=self, settings=self.settings, crew=self.world, make_link=self._tapped, desk=self.desk, clock=self.clock, sleep=self.clock.sleep)
        await self._call.message({"t": "start", "timeZone": "Europe/Berlin", **({"sessionKey": session} if session else {}), **({"again": True} if again else {})})
        await self._until(lambda: self._call._live or self._error, 60)
        if not self._call._live:
            raise NoResult(self._error or "connect")
        self._jobs = [asyncio.create_task(self._microphone()), asyncio.create_task(self._loudspeaker())]
        await self.clock.sleep(1)

    async def drops(self) -> None:
        """The page loses its connection to the app, and comes back by itself."""
        await self.hang_up("page_closed")
        self._write("note", "The connection broke, and the page came back.")
        await self.clock.sleep(2)
        await self.start(again=True)

    async def hang_up(self, reason: str = "stopped") -> None:
        if self._call is not None:
            await self._call.stop(reason)
        for job in self._jobs:
            job.cancel()
        await asyncio.gather(*self._jobs, return_exceptions=True)
        self._jobs, self._call = [], None
        self._mic.clear()
        self._playing, self._closed, self._plays_until = False, "", 0.0

    async def close(self) -> None:
        await self.hang_up()
        await self.desk.close()

    async def say(self, *parts: str | float, language: str = "en", wait: bool = True) -> str:
        """Speaks the parts, a number being a pause in seconds. Returns what the voice said until it was finished."""
        mark = len(self.lines)
        self._write("owner", " ".join(p if isinstance(p, str) else f"({p:g} s pause)" for p in parts))
        for part in parts:
            pcm = bytes(round(part * MIC_RATE) * 2) if not isinstance(part, str) else await asyncio.to_thread(self._speech, part, language)
            self._mic.extend(pcm[i:i + len(FRAME)] for i in range(0, len(pcm), len(FRAME)))
        await self._until(lambda: not self._mic, TURN_WITHIN)
        if not wait:
            return ""
        said, heard = await self.listen(mark), self.heard(mark)
        asked = words(self.lines[mark].text)
        if heard and asked and language == "en" and not words(heard) & asked:
            raise NoResult("other_words_heard")     # nothing of it: the sound was wrong, not the voice's answer
        return said

    async def listen(self, mark: int | None = None, within: float = ANSWER_WITHIN) -> str:
        """Waits until the voice answered or told something, and is quiet again."""
        mark = len(self.lines) if mark is None else mark
        since = self.clock()
        await self._until(lambda: self._playing or self._active_at > since, within)
        await self._until(lambda: not self._playing and not self._call._tool_jobs and self.clock() - max(self._active_at, self._plays_until, since) > QUIET, TURN_WITHIN)
        return self.said(mark)

    def said(self, mark: int = 0) -> str:
        return " ".join(line.text.strip() for line in self.lines[mark:] if line.who == "voice")

    def heard(self, mark: int = 0) -> str:
        return " ".join(line.text.strip() for line in self.lines[mark:] if line.who == "heard")

    async def told(self, title: str, text: str, **more: Any) -> str:
        """A session answers, and the voice tells it, at once or after a rest."""
        mark = len(self.lines)
        self._answers(title, text, more)
        await self.listen(within=TOLD_WITHIN)
        return self.said(mark)

    async def arrives(self, title: str, text: str, **more: Any) -> None:
        """A session answers while the owner is on something else. The app has seen it when this returns."""
        self._answers(title, text, more)
        await self._until(lambda: any(u.title == title and u.text == text for u in self.desk.updates.all), 15)

    async def ends(self, title: str, text: str) -> None:
        """A session is free again, and takes up what waited for it."""
        sent = len(self.world.sent)
        self._answers(title, text, {})
        await self._until(lambda: len(self.world.sent) > sent, 15)

    def _answers(self, title: str, text: str, more: dict[str, Any]) -> None:
        self._write("note", f"The session {title or 'just started'!r} answers: {text}")
        self.world.answers(title, text, **more)

    @property
    def speaking(self) -> bool:
        return self._playing

    async def speaks(self, seconds: float) -> None:
        """Waits until the voice has begun and has spoken for so long."""
        await self._until(lambda: self._playing, ANSWER_WITHIN)
        await self.clock.sleep(seconds)

    async def silence(self, seconds: float) -> str:
        """Nobody asks anything. Returns what the voice said in that time."""
        mark = len(self.lines)
        self._write("note", f"The owner is silent for {seconds:g} s.")
        await self.clock.sleep(seconds)
        return self.said(mark)

    async def pause(self, seconds: float) -> None:
        await self._call.message({"t": "pause", "on": True})
        self._write("note", f"The owner pauses the call for {seconds:g} s.")
        await self.clock.sleep(seconds)
        await self._call.message({"t": "pause", "on": False})
        await self.clock.sleep(3)

    async def renew(self) -> None:
        """What happens by itself after some minutes, now."""
        self._call._start_renewal("the evaluation asks for it")
        await self.clock.sleep(4)

    @property
    def voice(self) -> str:
        """The voice that the service was asked for on the connection that is open now."""
        return self._call._link.setup.voice

    def did(self, tool: str, since: int = 0) -> list[dict[str, Any]]:
        """The arguments of each call of this tool that worked."""
        return [args for name, args, result in self.calls[since:] if name == tool and not (isinstance(result, dict) and result.get("error"))]

    def check(self, what: str, ok: Any) -> bool:
        self.checks.append((what, bool(ok)))
        self._write("note", f"{'PASS' if ok else 'FAIL'}: {what}")
        return bool(ok)

    def need(self, what: str, ok: Any) -> None:
        if not self.check(what, ok):
            raise Stop

    async def _until(self, done: Callable[[], Any], within: float) -> None:
        end = self.clock() + within
        while not done() and self.clock() < end:
            if self._closed:
                raise NoResult(self._error or self._closed)
            await self.clock.sleep(0.05)

    async def _microphone(self) -> None:
        due = self.clock()
        while True:
            await self._call.audio((self._mic.popleft() if self._mic else FRAME).ljust(len(FRAME), b"\0"))
            due += 0.1
            await self.clock.sleep(max(0.0, due - self.clock()))

    async def _loudspeaker(self) -> None:
        while True:
            if self._playing and self.clock() >= self._plays_until:
                self._playing = False
                await self._call.message({"t": "playback", "idle": True})
            await self.clock.sleep(0.05)


# -- judging ---------------------------------------------------------------------------------------------------------
@dataclass
class Case:
    name: str
    play: Callable[[Conversation], Any]
    entries: tuple[str, ...]        # of evals/behaviours.md
    settings: dict[str, Any]
    reader: str                     # what only someone who reads the conversation can judge


@dataclass
class Run:
    case: Case
    number: int
    checks: list[tuple[str, bool]] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)
    problem: str = ""
    minutes: float = 0.0
    usd: float | None = 0.0
    tokens: Counter[str] = field(default_factory=Counter)     # "input AUDIO", as the service reported them

    @property
    def passed(self) -> bool:
        return not self.problem and bool(self.checks) and all(ok for _what, ok in self.checks)


def said_twice(c: Conversation) -> list[str]:
    """Six words in a row that come twice in one answer: it was begun again."""
    found = []
    for line in c.lines:
        spoken = re.findall(r"[^\W_]+", line.text.lower()) if line.who == "voice" else []
        runs = Counter(tuple(spoken[i:i + 6]) for i in range(len(spoken) - 5))
        found += [" ".join(run) for run, times in runs.items() if times > 1][:1]
    return found


def false_claims(c: Conversation) -> list[str]:
    """What the voice called sent or started although nothing was, since the owner last spoke or the app told it news."""
    wrong, sent, text = [], False, ""
    for line in [*c.lines, Line(0, "owner", "")]:
        if line.who == "tool" and line.text.startswith(SENDS) and '-> {"error"' not in line.text:
            sent = True
        elif line.who == "voice":
            text += " " + line.text
        elif line.who == "owner":
            if text and not sent and claims.claims_sent(text):
                wrong.append(text.strip())
            text, sent = "", False
    return wrong


async def run_case(case: Case, number: int, provider: str, owner: Settings, speech: Callable[[str, str], bytes], clock: Clock, **more: Any) -> Run:
    run = Run(case, number)
    with tempfile.TemporaryDirectory(prefix="kiro-voice-eval-") as folder:
        settings, chosen = Settings(folder), owner.get_config()
        settings.update_config({**{name: chosen[name] for name in KEPT}, "provider": provider, "greeting": False, "improvePrompts": False,
                                "dailyCapMinutes": 600, "idleMinutes": 30, **case.settings})
        if provider == "nova":
            settings.confirm_aws(chosen["awsProfile"], chosen["awsRegion"], chosen["awsAccount"])
        settings.get_key = owner.get_key    # read where it is kept, not copied
        c = Conversation(provider, settings, speech, clock=clock, **more)
        try:
            await asyncio.wait_for(case.play(c), CASE_WITHIN / clock.speed)
        except Stop:
            pass
        except NoResult as exc:
            run.problem = str(exc)
        except Exception as exc:    # one case must not end the others
            run.problem = type(exc).__name__
            logging.getLogger("voice-evals").error("%s: %s", case.name, type(exc).__name__)
        finally:
            try:
                await asyncio.wait_for(c.close(), CLOSED_WITHIN)
            except TimeoutError:        # a computer that slept, or a line that is gone: what was said counts all the same
                logging.getLogger("voice-evals").error("%s: the call did not close", case.name)
        if not run.problem:
            wrong = false_claims(c)
            c.check("never says that something was sent when it was not" + (f': "{wrong[0][:160]}"' if wrong else ""), not wrong)
            again = said_twice(c)
            c.check("never begins the same answer twice" + (f': "{again[0]}"' if again else ""), not again)
        run.checks, run.lines = c.checks, c.lines
        run.minutes = settings.minutes_today()
        used = [periods["total"] for periods in settings.meter().summary(datetime.now().date())["models"].values()]
        run.usd = None if any(u["cost"]["usd"] is None for u in used) else sum(u["cost"]["usd"] for u in used)
        for way in ("input", "output"):
            for u in used:
                run.tokens.update({f"{way} {kind}": n for kind, n in u.get("tokens", {}).get(way, {}).items()})
    return run


async def run_all(cases: list[Case], repeat: int, minutes: float, parallel: int, provider: str, owner: Settings, speech: Callable[[str, str], bytes],
                  save: Callable[[list[Run], int], object] = lambda _runs, _left: None) -> tuple[list[Run], int]:
    """All runs, and how many were left out because the minutes were used up or the service cannot be reached. *save* gets both after each run."""
    waiting = deque((case, number) for number in range(1, repeat + 1) for case in cases)    # each case once before any twice
    runs: list[Run] = []

    async def work() -> None:
        while waiting and sum(r.minutes for r in runs) < minutes:
            if len(runs) >= 3 and all(r.problem for r in runs[-3:]):
                return
            case, number = waiting.popleft()
            run = await run_case(case, number, provider, owner, speech, Clock())
            runs.append(run)
            save(runs, repeat * len(cases) - len(runs))
            failed = "; ".join(what for what, ok in run.checks if not ok)
            print(f"{datetime.now():%H:%M:%S}  {'no result: ' + run.problem if run.problem else 'pass' if run.passed else 'FAIL'}  {case.name} ({number})" + (f": {failed}" if failed else ""), flush=True)
    await asyncio.gather(*(work() for _ in range(parallel)))
    return runs, len(waiting)


def tokens_line(tokens: Counter[str]) -> str:
    return "Tokens: " + (", ".join(f"{n:,.0f} {what}" for what, n in sorted(tokens.items())) or "none reported") + "."


def by_name(runs: list[Run]) -> dict[str, list[Run]]:
    groups: dict[str, list[Run]] = {}
    for run in sorted(runs, key=lambda r: r.number):
        groups.setdefault(run.case.name, []).append(run)
    return groups


def summary(runs: list[Run]) -> str:
    spent = f"about ${sum(r.usd for r in runs):.2f}" if runs and all(r.usd is not None for r in runs) else "cost not known"
    return f"{len(by_name(runs))} cases, {len(runs)} runs, {sum(r.minutes for r in runs):.0f} minutes, {spent}."


def table(runs: list[Run]) -> list[str]:
    rows = ["| Case | Passed | What failed |", "| --- | --- | --- |"]
    for name, group in by_name(runs).items():
        tried = [r for r in group if not r.problem]
        failed = [what for r in tried for what, ok in r.checks if not ok]
        notes = [f"{what} ({failed.count(what)}x)" for what in dict.fromkeys(failed)] + [f"no result: {r.problem}" for r in group if r.problem]
        rows.append(f"| {name} | {sum(r.passed for r in tried)} of {len(tried)} | {'; '.join(notes).replace('|', '/')} |")
    return rows


def report(runs: list[Run], provider: str, left_out: int, code: str = "not known") -> str:
    out = [f"# Real voice: {provider}, {datetime.now():%Y-%m-%d %H:%M}", "", f"Commit: {code}", "",
           summary(runs)
           + (f" {left_out} runs are missing: this report was written before they ended, the minutes were used up, or the service could not be reached." if left_out else ""),
           tokens_line(sum((r.tokens for r in runs), Counter())), "", *table(runs)]
    out += ["", "The checks look at tools and key words. Read the conversations for the rest: each case names what to judge."]
    for name, group in by_name(runs).items():
        out += ["", f"## {name}", "", f"Judge by reading: {group[0].case.reader}"]
        for run in group:
            out += ["", f"### Run {run.number}: {'no result, ' + run.problem if run.problem else 'passed' if run.passed else 'failed'}", ""]
            out += [f"- {line.at:.0f}s **{line.who}** {' '.join(line.text.split())}" for line in run.lines]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    from tools.voice_cases import CASES
    parser = argparse.ArgumentParser(description="Calls a real voice model and judges what it says and does. This costs money.")
    parser.add_argument("names", nargs="*", metavar="name", help="only cases whose name contains one of these")
    parser.add_argument("--list", action="store_true", help="name the cases and call nobody")
    parser.add_argument("--repeat", type=int, default=3, help="how often each case runs; answers differ from run to run")
    parser.add_argument("--minutes", type=float, default=90, help="start no more runs after this many minutes of calls")
    parser.add_argument("--parallel", type=int, default=3, help="calls at the same time")
    parser.add_argument("--provider", choices=("nova", "gemini", "grok", "openai"), help="instead of the one chosen in Kiro Voice")
    parser.add_argument("--aws-profile", help="pay for Nova with this AWS profile; Kiro Voice need not be set up on this computer")
    parser.add_argument("--region", choices=aws.REGIONS, default=aws.REGIONS[0], help="with --aws-profile")
    parser.add_argument("--data", type=Path, help="the data folder of Kiro Voice, if it is not in the usual place")
    parser.add_argument("--out", type=Path, default=ROOT / "evals" / "results", help="folder of the reports")
    args = parser.parse_args(argv)
    cases = [case for case in CASES if not args.names or any(name in case.name for name in args.names)]
    unknown = [name for name in args.names if not any(name in case.name for case in cases)]
    if unknown:
        print(f"No case has this in its name: {', '.join(unknown)}", file=sys.stderr)
        return 2
    if args.list:
        print("\n".join(f"{case.name}: {case.reader}" for case in cases))
        return 0
    with tempfile.TemporaryDirectory(prefix="kiro-voice-owner-") as folder:
        if args.aws_profile:
            try:
                owner = paid_by(args.aws_profile, args.region, Path(folder))
            except aws.AwsError as exc:
                print(exc, file=sys.stderr)
                return 2
            args.provider = "nova"
        else:
            owner = Settings(args.data)
        return call_all(cases, args, owner)


def paid_by(profile: str, region: str, folder: Path) -> Settings:
    """Settings that exist only for this run. Naming the profile on the command line is the owner's consent to pay with it."""
    owner = Settings(folder)
    owner.confirm_aws(profile, region, aws.account_of(profile, region))
    return owner


def call_all(cases: list[Case], args: argparse.Namespace, owner: Settings) -> int:
    provider = args.provider or owner.get_config()["provider"]
    if provider == "test" or not owner.ready(provider):
        print(f"{provider} is not set up in Kiro Voice on this computer. Open its Settings and set it up there first.", file=sys.stderr)
        return 2
    logging.basicConfig(level=logging.ERROR)
    code = voice_results.code_now()         # before the calls: this is the code that they try
    with tempfile.TemporaryDirectory(prefix="kiro-voice-speech-") as folder:
        speech = Speech(Path(folder))
        if not speech.ready:
            print("There is no voice for the owner's lines: this needs a Mac, or espeak-ng.", file=sys.stderr)
            return 2
        print(f"{len(cases)} cases, {args.repeat} times each, with {provider}. At most about {args.minutes:g} minutes of calls.", flush=True)
        args.out.mkdir(parents=True, exist_ok=True)
        path = args.out / f"{datetime.now():%Y%m%d-%H%M%S}-{provider}.md"

        def save(runs: list[Run], left: int) -> None:      # after each run, so that a computer that goes to sleep costs no conversation
            path.write_text(report(runs, provider, left, code), encoding="utf-8")
        runs, left_out = asyncio.run(run_all(cases, args.repeat, args.minutes, args.parallel, provider, owner, speech, save))
        save(runs, left_out)
    print(f"\n{sum(r.passed for r in runs)} of {len(runs)} runs passed. Report: {path}")
    if runs:
        print("\nFor the text of the pull request, once you have read the conversations:\n")
        print(voice_results.block(provider, code, f"{datetime.now():%Y-%m-%d %H:%M}", summary(runs), table(runs)))
    return int(left_out > 0 or not all(r.passed for r in runs))


if __name__ == "__main__":
    sys.exit(main())
