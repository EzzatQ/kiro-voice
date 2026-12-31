"""A fake clock, page, vendor link, desk and Kiro Crew for the tests of a call, and a call wired to them."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from array import array
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from backend import call_reminders
from backend.call import Call
from backend.providers import link as links
from backend.settings import Settings

LOUD = array("h", [3000, -3000] * 800).tobytes()      # 100 ms
SILENCE = bytes(3200)
KEY = "k" * 20
PCM = b"\x01\x00" * 100


async def settle(rounds: int = 40) -> None:
    for _ in range(rounds):
        await asyncio.sleep(0)


class Time:
    """Moves only when a test says so; sleepers wake in order."""

    def __init__(self) -> None:
        self.now = 1000.0
        self._sleepers: list[tuple[float, asyncio.Future[None]]] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        future = asyncio.get_running_loop().create_future()
        self._sleepers.append((self.now + seconds, future))
        await future

    async def advance(self, seconds: float) -> None:
        end = self.now + seconds
        await settle()
        while True:
            self._sleepers = [s for s in self._sleepers if not s[1].done()]
            due = min((s for s in self._sleepers if s[0] <= end), key=lambda s: s[0], default=None)
            if due is None:
                break
            self.now = max(self.now, due[0])
            due[1].set_result(None)
            await settle(12)
        self.now = end


class Page:
    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.sound: list[bytes] = []

    async def send_json(self, message: dict) -> None:
        self.sent.append(message)

    async def send_bytes(self, data: bytes) -> None:
        self.sound.append(data)

    def of(self, kind: str) -> list[dict]:
        return [m for m in self.sent if m["t"] == kind]


class FakeLink(links.Link):
    can_rest = True

    def __init__(self, setup: links.Setup) -> None:
        self.setup = setup
        self.did: list[tuple] = []
        self.heard: list[bytes] = []
        self.opening: asyncio.Event | None = None      # set by a test: `open` waits for it
        self.renewing: asyncio.Event | None = None
        self.failing: dict[str, Exception] = {}
        self.events: asyncio.Queue = asyncio.Queue()
        self.closed = 0

    async def _do(self, *what: object) -> None:
        self.did.append(what)
        if what[0] in self.failing:
            raise self.failing[what[0]]

    async def open(self) -> None:
        await self._do("open")
        if self.opening is not None:
            await self.opening.wait()

    async def close(self) -> None:
        self.closed += 1

    async def renew(self) -> None:
        await self._do("renew")
        if self.renewing is not None:
            await self.renewing.wait()

    async def change(self, to: str) -> None:
        await self._do("change", to)
        if self.renewing is not None:
            await self.renewing.wait()

    def forget(self, words: str) -> None:
        self.did.append(("forget", words))

    async def rest(self) -> None:
        await self._do("rest")

    async def hear(self, pcm: bytes) -> None:
        if "hear" in self.failing:
            raise self.failing["hear"]
        self.heard.append(pcm)

    async def note(self, text: str) -> None:
        await self._do("note", text)

    async def typed(self, text: str) -> None:
        await self._do("typed", text)

    async def answer(self, call_id, name, result, *, when_idle=False) -> None:
        await self._do("answer", call_id, name, result, when_idle)

    async def speak(self, tag: str) -> str:
        await self._do("speak", tag)
        return "hint"

    async def quiet(self) -> None:
        await self._do("quiet")

    async def stream(self):
        while True:
            event = await self.events.get()
            if isinstance(event, Exception):
                raise event
            yield event
            if isinstance(event, links.Ended):
                return

    def all(self, what: str) -> list:
        return [d[1] if len(d) == 2 else d[1:] for d in self.did if d[0] == what]


class FakeCrew:
    def __init__(self) -> None:
        self.row = {"key": "s1", "title": "Build", "running": False, "pending_approval": False, "queue_len": 0,
                    "total": 4, "last_assistant": "old reply", "last_error": ""}
        self.chats: list[tuple[str, str]] = []
        self.failing: Exception | None = None

    async def get_slot(self, key: str, limit: int = 3) -> dict:
        return dict(self.row)

    async def list_slots(self) -> list[dict]:
        return [dict(self.row)]

    async def send_chat(self, key: str, text: str) -> dict:
        if self.failing is not None:
            raise self.failing
        self.chats.append((key, text))
        return {"queued": False}


SPOKEN = b"\x01\x00" * 50_000      # 2.1 s of the voice: long enough to have told something


def task(id_: str = "t1", status: str = "done", news: int = 1, told: bool = False) -> SimpleNamespace:
    return SimpleNamespace(id=id_, status=status, news=news, told=told, dismissed=False)


def news(key: str = "t1", kind: str = "done", id_: str = "") -> SimpleNamespace:
    return SimpleNamespace(id=id_ or f"u-{key}", key=key, title=key.upper(), kind=kind, task=key, text="")


class FakeDesk:
    keep_lines = 6

    def __init__(self) -> None:
        self.tools = [{"name": "start_task", "description": "", "parameters": {}, "async": False},
                      {"name": "search", "description": "", "parameters": {}, "async": True}]
        self.tasks: dict[str, SimpleNamespace] = {}
        self.waiting: list[SimpleNamespace] = []
        self.given: list[tuple[str, bool, int]] = []     # subject, does it change the subject, how many others wait
        self.gives: dict[str, int] = {}
        self.unsure: list[str] = []
        self.on: tuple[str, str] | None = None
        self.sent_at = self.acted_at = 0.0
        self.last_words = "left over"
        self.listener = self.changed = None
        self.left: list[tuple] = []
        self.kept: list[tuple] = []
        self.told: list[tuple] = []
        self.executed: list[tuple] = []
        self.attachments: list[tuple] = []
        self.connected: list[str] = []
        self.direct = ""
        self.pending = None
        self.pressed: list[tuple] = []
        self.press: dict = {"ok": True}
        self.problem = ""
        self.result: object = {"ok": True}
        self.gate: asyncio.Event | None = None
        self.past_at = 5
        self.on_going = False

    def instructions(self, tag: str) -> str:
        return f"desk in {tag}"

    def going_on(self) -> bool:
        return self.on_going

    def untold(self, key=None) -> list:
        return [u for u in self.waiting if key in (None, u.key)]

    def rank(self, key: str) -> int:
        return min({"approval": 0, "question": 1}.get(u.kind, 3) for u in self.untold(key))

    def updates_view(self) -> dict:
        return {"waiting": [u.id for u in self.waiting], "approval": None}

    def titles(self) -> list[str]:
        return [u.title for u in self.waiting]

    def still_open(self) -> dict:
        return {"say": "Say that nothing new came."}

    def waits_about(self, name: str):
        return next((u.key for u in self.waiting if u.title == name.upper()), None)

    def questions(self, ids) -> list[tuple[str, int]]:
        return [(u.task, self.tasks[u.task].news) for u in self.waiting if u.id in ids and u.kind == "question" and u.task in self.tasks]

    def about(self):
        return self.on

    def line_topic(self):
        return self.on

    def task(self, id_: str):
        return self.tasks.get(id_)

    def view(self) -> dict:
        return {"tasks": sorted(self.tasks), "past": {"at": self.past_at, "lines": []}}

    def broke_off(self):
        return None

    async def attach(self, listener, changed, *, goes_on=False) -> None:
        self.listener, self.changed = listener, changed

    def leave(self, listener, spoken, seconds, stood=None, *, broken=False) -> None:
        assert listener == self.listener
        self.broken = broken
        self.left.append((spoken, seconds))

    def keep(self, listener, spoken, seconds, stood=None) -> None:
        assert listener == self.listener
        self.kept.append((spoken, seconds))

    async def confirm(self, pending_id, nonce) -> dict:
        self.pressed.append(("confirm", pending_id, nonce))
        return self.press

    async def reject(self, pending_id) -> dict:
        self.pressed.append(("reject", pending_id))
        return self.press

    async def execute(self, name: str, args: dict):
        self.executed.append((name, args))
        if self.gate is not None:
            await self.gate.wait()
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    def tool_target(self, name, args, result) -> str:
        return "Build"

    def add_attachment(self, kind, name, body):
        self.attachments.append((kind, name, body))
        return SimpleNamespace(id="a1", name=name)

    async def connect(self, key: str) -> str:
        self.connected.append(key)
        if not self.problem:
            self.direct = key
        return self.problem

    def voice(self, provider, key) -> str:
        return f"{provider}-{key}" if key else ""

    def line_key(self) -> str:
        return self.direct

    def line_name(self) -> str:
        return self.direct.upper()

    async def line_opens(self, talk) -> None:
        self.talk_before = talk

    def connected_note(self, words="", left="", talk=None) -> str:
        return f"[SESSION EVENT] connected: {self.direct or 'back'}"

    def news_text(self, key: str, *, moves: bool, others: int) -> tuple[str, list[str]]:
        found = self.untold(key)
        self.given.append((key, moves, others))
        for u in found:
            self.gives[u.id] = self.gives.get(u.id, 0) + 1
        return f"[SESSION EVENT] news of {key} {' '.join(u.kind for u in found)}", [u.id for u in found]

    async def heard(self, ids) -> None:
        self.told += ids
        self._gone(ids)
        await self.changed()

    def doubted(self, ids) -> bool:
        lost = [i for i in ids if self.gives[i] >= 2]
        self.unsure += lost
        self._gone(lost)
        return len(lost) < len(ids)

    def spared(self, ids) -> None:
        for i in ids:
            self.gives[i] -= 1

    def _gone(self, ids) -> None:
        self.waiting = [u for u in self.waiting if u.id not in ids]


class CallCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = Settings(Path(folder.name))
        self.settings.update_config({"provider": "gemini", "greeting": False, "improvePrompts": False})
        for name in ("gemini", "grok", "openai"):
            self.settings.set_key(name, KEY)
        self.time, self.page, self.crew, self.desk = Time(), Page(), FakeCrew(), FakeDesk()
        self.link: FakeLink = None      # type: ignore[assignment]
        self.prepare = lambda link: None
        self.providers: list[str] = []
        patcher = mock.patch.object(call_reminders, "_now", self.time)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _make_link(self, name: str, setup: links.Setup) -> FakeLink:
        self.providers.append(name)
        self.link = FakeLink(setup)
        self.prepare(self.link)
        return self.link

    def new(self, *, desk: bool = False, **more) -> Call:
        self.call = Call(page=self.page, settings=self.settings, crew=self.crew, make_link=self._make_link,
                         desk=self.desk if desk else None, clock=self.time, sleep=self.time.sleep, **more)
        self.addAsyncCleanup(self.call.close)
        return self.call

    async def begin(self, *, desk: bool = False, **message) -> Call:
        self.new(desk=desk)
        if not desk:
            message.setdefault("sessionKey", "dashboard:s1")
        await self.say("start", **message)
        return self.call

    async def say(self, kind: str, /, **more) -> None:
        await self.call.message({"t": kind, **more})
        await settle()

    async def happen(self, *events) -> None:
        for event in events:
            self.link.events.put_nowait(event)
        await settle()

    async def speak(self, seconds: float = 0.1) -> None:
        for _ in range(round(seconds * 10)):
            await self.call.audio(LOUD)
            self.time.now += 0.1
        await settle()

    async def answer(self, text: str = "", *, end: bool = True) -> None:
        """One answer of the voice that the page plays to its end."""
        await self.happen(links.Sound(SPOKEN), *([links.Words("assistant", text)] if text else []))
        if end:
            await self.happen(links.TurnDone())
            await self.say("playback", idle=True)

    @property
    def errors(self) -> list[str]:
        return [m.get("code", "") for m in self.page.of("error")]
