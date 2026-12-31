"""One voice conversation between the owner's page and a voice vendor."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
from array import array
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any

from . import aws, call_chip, prompts
from .call_floor import Floor, is_speech
from .call_lines import Lines, Turn
from .call_news import VOICE_BYTES, Item, NewsQueue
from .call_reminders import Reminders
from .call_stall import Traffic
from .call_usage import Usage
from .claims import is_asking
from .privacy import outbound
from .providers import link as links
from .providers import model_key
from .providers.socket_link import why
from .session_watch import News, SessionWatch
from .settings import Settings
from .slots import bot_slug, slot_key
from .speech import Utterances
from .talk_tools import TOOLS, TalkTools
from .textclean import clean
from .tidy import tidy
from .updates import Stood

log = logging.getLogger("kiro-voice")

PROVIDERS = ("nova", "gemini", "grok", "openai", "test")
TIDIERS = {"gemini": "gemini", "grok": "grok", "openai": "anthropic"}    # voice provider -> whose key tidies
MAX_FRAME = 16000
MAX_TYPED = 2000
MAX_CONNECT = 300
ERROR_SHOWN = 120.0
PLAYED_WITHIN = 5.0
PAUSED_IDLE_MINUTES = 30
REST_AFTER, REST_ANYWAY = 5.0, 60.0     # seconds of a pause until the connection closes: once all is quiet, and at the latest
HELD_SOUND = 320_000                    # 10 s of the owner's words while a new connection opens
END_WITHIN = 2.0
LONG_WORDS = 5.0                        # speech over the voice that no service answers to for so much longer is noise
ECHO_EVERY = 10
MOST_LOOKS = 40                         # comparisons of the voice filter in one line of the debug log
CARD_WAIT = 1.0
CARD_WAIT_TALKING = 4.0                 # while the voice still speaks, the wait is not heard
ANSWER_DUE = 10.0                       # seconds in which the voice begins to answer, if it answers at all
SAID_BEFORE = 400                       # characters of what the voice said before a tool answered
EVENT = "[SESSION EVENT]"

DEVICE = ("browser", "page", "window", "touch", "installed", "language", "network", "microphone", "speakers")
_SESSION_KEY = re.compile(r"[A-Za-z0-9:_.\-]{1,200}")
_ZONE = re.compile(r"[A-Za-z0-9_+\-]{1,40}(/[A-Za-z0-9_+\-]{1,40}){0,2}")
_CODE = re.compile(r"[A-Za-z0-9_:.\-]{1,60}")
# These act on the call itself, so the call runs them also when the desk offers them.
_OWN_TOOLS = {"set_language", "stop_listening"}
_CALL_TOOLS = {*_OWN_TOOLS, "next_update", "stay_on_this"}
_READS = {"read_result", "read_session"}
_SHOWS = {"show_card", "hide_card"}
_NO_SUBJECT = {"list_open", "put_through"}      # all of them at once, or back to the voice itself
_ALREADY = ("You said this aloud before this answer came, and the owner heard it. Go on from there: say only what is new in the answer, and none of this again, "
            "not in other words either. If the answer shows that it was wrong, put it right in one sentence. If nothing is new, end your turn.")
_GUESSED = ("You said this aloud before the list came, so it was a guess. Only the list shows how things stand now. If it says something else, first correct yourself in one sentence. "
            "Then tell what the list has and you have not said, and repeat nothing that was right.")
_STAYS = {"status": "you stay on this; what is new waits", "say": "Say in at most five words that you stay on it. Then wait for the owner."}


class _Refused(Exception):
    def __init__(self, message: str, code: str = "") -> None:
        super().__init__(message)
        self.code = code


def _number(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _device(value: Any) -> dict[str, str]:
    """What the page says of its browser and the microphone, for the debug log. Only the fields named here get in."""
    value = value if isinstance(value, dict) else {}
    return {name: _one_line(value[name], 300) for name in DEVICE if isinstance(value.get(name), str) and value[name]}


def _one_line(value: Any, limit: int) -> str:
    return " ".join(outbound(str(value)).split())[:limit]


def _tone_piece() -> bytes:
    """100 ms of a quiet 1 kHz tone at 24 kHz: a whole number of periods, so pieces fit together."""
    return array("h", (round(2000 * math.sin(math.tau * n / 24)) for n in range(2400))).tobytes()


def _cap_message(minutes: int) -> str:
    return (f"Today's limit of {minutes} minutes is used up. Raise 'Daily cap' in Settings to go on, or wait: "
            "the count starts again tomorrow.")


class Call:
    def __init__(self, *, page: Any, settings: Settings, crew: Any,
                 make_link: Callable[[str, links.Setup], links.Link], desk: Any = None,
                 aws_account: Callable[[str, str], str] | None = None, tidy_http: Any = None,
                 record: Callable[..., links.Trace] | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep, tick: float = 10.0) -> None:
        self._page, self._settings, self._crew, self._make_link = page, settings, crew, make_link
        self._all_desk = desk
        self._aws_account = aws_account or aws.account_of
        self._tidy_http = tidy_http
        self._record = record or (lambda **_header: links.Trace())
        self._trace = links.Trace()
        self._logged: dict[str, int] = {}       # updates that are in the debug log, with their events
        self._on_line: tuple[str, str] | None = None        # who the owner is connected to: key and name
        self._as, self._as_name, self._as_since = "", "", 0  # whom the voice speaks as, "" for itself, and the line of the conversation since
        self._changing = asyncio.Lock()
        self._opened = 0                # conversations with the vendor: a tool answers only the one that called it
        self._clock, self._sleep, self._tick_every = clock, sleep, tick

        self.focus = ""
        self.talk: TalkTools | None = None
        self._phase = "new"             # new, connecting, live, ended
        self._provider = ""
        self._model = ""
        self._config: dict[str, Any] = {}
        self._link: links.Link | None = None
        self._desk: Any = None          # set in a desk call
        self._attached = False
        self._own_tools: TalkTools | None = None
        self._background_tools: set[str] = set()
        self._away = False
        self._hushed_at: float | None = None    # the page holds the voice: the owner talks over it
        self._began_at = 0.0
        self._last_error = ""
        self._failed_at = -math.inf
        self._broken = False
        self._stopping: asyncio.Task[None] | None = None
        self._tasks: set[asyncio.Task[Any]] = set()        # end with the call
        self._finishing: set[asyncio.Task[Any]] = set()    # may outlive it
        self._tool_jobs: dict[str, asyncio.Task[Any]] = {}
        self._renewing = self._resting = False
        self._pauses = 0
        self._held_sound = bytearray()
        self._ready = asyncio.Event()
        self._ready.set()
        self._held: list[tuple[str, bool, int]] = []
        self._played = 0
        self._hearing_watch = False
        self._echo_bytes = 0
        self._past_sent: Any = None
        self._shown = "idle"
        self._topic_shown: tuple[Any, float] = (None, 0.0)

        self._floor = Floor(clock)
        self._traffic = Traffic(clock)
        self._utterances = Utterances(clock)
        self._lines = Lines(2)
        self._turn, self._planned_shown = Turn(), ""
        self._usage = Usage(settings, "", "", clock)
        self._watch = SessionWatch(crew, tell=self._session_news, sleep=sleep, clock=clock)
        self._news = self._new_queue()
        self._reminders: Reminders | None = None

    def _new_queue(self) -> NewsQueue:
        return NewsQueue(self._floor, give=self._give, blocked=lambda: self._between, spawn=self._spawn,
                         clock=self._clock, sleep=self._sleep, busy=lambda: bool(self._tool_jobs) or self._owes_answer(), asked=self._voice_asked,
                         cue=self._held_back, changed=self._show_topic, on_line=lambda: self._desk.line_key() if self._desk else "")

    def _voice_asked(self) -> bool:
        """Did the last thing said come from the voice, and is it the owner's turn now?"""
        line = self._lines.latest       # its caption can come later than the sound, so what the voice planned to say counts first
        said = self._turn.text or (line.said.text if line is not None and line.who == "voice" else "")
        return is_asking(said) or said.rstrip(" \"'").endswith(("...", "…"))

    def _owes_answer(self) -> bool:
        """The owner has just said something, and the voice has not finished its answer. Its sound can come a while after its plan."""
        line = self._lines.latest
        return line is not None and line.who == "owner" and not self._turn.over and self._floor.since_words < ANSWER_DUE

    @property
    def active(self) -> bool:
        return self._phase in ("connecting", "live")

    @property
    def _live(self) -> bool:
        return self._phase == "live"

    @property
    def _between(self) -> bool:
        """No connection right now: what the voice should hear has to wait."""
        return self._renewing or self._resting

    # Tasks

    def _spawn(self, work: Coroutine[Any, Any, Any], *, outlives: bool = False) -> asyncio.Task[Any]:
        task = asyncio.create_task(self._guarded(work))
        kept = self._finishing if outlives else self._tasks
        kept.add(task)
        task.add_done_callback(kept.discard)
        task.add_done_callback(lambda _task: work.close())      # a task that ends before it began never ran it
        return task

    async def _guarded(self, work: Awaitable[Any]) -> None:
        try:
            await work
        except Exception as exc:  # its text could repeat what was said
            log.error("call: %s in %s", type(exc).__name__, getattr(work, "__qualname__", "a task"))

    async def _to_link(self, work: Awaitable[Any]) -> bool:
        """Anything that goes wrong with the vendor ends the call, and never reaches the page's socket loop."""
        try:
            await work
            return True
        except Exception as exc:
            await self._fail(exc)
            return False

    # The page

    async def _send(self, message: dict[str, Any]) -> None:
        await self._page.send_json(message)

    async def _error(self, message: str, code: str = "") -> None:
        self._trace.add("error", text=message, code=code)
        await self._send({"t": "error", "message": message, **({"code": code} if code else {})})

    async def _tools_say(self, event: dict[str, Any]) -> None:
        if kind := {"pending": "draft", "pending_cleared": "draft_gone", "relayed": "relayed"}.get(event.get("t", "")):
            self._trace.add(kind, **{name: event[name] for name in ("title", "text", "reason", "queued", "asSpoken")
                                     if event.get(name)})
        await self._send(event)
        await self._refresh()

    async def message(self, obj: Any) -> None:
        if not isinstance(obj, dict):
            return
        handler = self._PAGE.get(_text(obj.get("t")))
        if handler is not None:
            await self._guarded(handler(self, obj))

    async def _on_stop(self, _obj: dict) -> None:
        await self.stop("stopped")

    async def _on_wake(self, _obj: dict) -> None:
        await self._send({"t": "awake"})

    async def _on_diag(self, obj: dict) -> None:
        refreshes = obj.get("refreshes")
        log.info("chip refresh: qc=%s host=%s refreshes=%d err=%s", obj.get("qc") is True, obj.get("host") is True,
                 refreshes if type(refreshes) is int else 0, _one_line(clean(_text(obj.get("err"))), 120) or "-")

    async def _on_confirm(self, obj: dict) -> None:
        self._floor.touch()
        # Sending can take a while, and the owner's sound must go on meanwhile.
        self._spawn(self._click("confirm", obj), outlives=True)

    async def _on_reject(self, obj: dict) -> None:
        self._floor.touch()
        await self._click("reject", obj)

    async def _click(self, what: str, obj: dict) -> None:
        tools = self._presses
        if tools is None:
            result = {"ok": False, "error": "no_pending"}
        elif what == "confirm":
            result = await tools.confirm(obj.get("pendingId"), obj.get("nonce"))
        else:
            result = await tools.reject(obj.get("pendingId"))
        if not result.get("ok"):
            error = result.get("error") or "no_pending"
            if error != "gateway_error":    # the tools have already told the page about that one
                await self._error({
                    "no_pending": "No message is waiting any more.",
                    "bad_nonce": "That confirmation does not belong to the waiting message.",
                    "expired": "The message waited too long and was not sent.",
                    "rate_limited": "Too soon after the last message. Try again in a few seconds.",
                }.get(error, "The message was not sent."), error)
        elif what == "confirm" and self._desk is not None and self._live and (about := self._desk.about()) is not None:
            self._news.move(*about)
            await self._show_topic()
        await self._refresh()

    @property
    def _presses(self) -> Any:
        """Where a message waits for the owner's press."""
        return self.talk if self.talk is not None else self._desk if self._attached else None

    async def _on_pause(self, obj: dict) -> None:
        paused = obj.get("on") is True
        if paused != self._floor.paused:
            self._trace.add("pause", on=paused)
        if paused and not self._floor.paused:
            self._pauses += 1
            self._spawn(self._rest_later(self._pauses))
        self._floor.paused = paused
        self._floor.touch()
        if paused:
            await self._unhush()
        if self._resting and not paused:
            self._resting = False
            self._start_renewal("the pause is over")

    async def _on_away(self, obj: dict) -> None:
        self._away = obj.get("on") is True

    async def _on_ptt(self, _obj: dict) -> None:
        self._floor.touch()

    async def _on_over(self, obj: dict) -> None:
        """With speakers: the page took this for the owner's voice. If it was the echo, the log shows it."""
        self._trace.add("over", **{name: obj[name] for name in ("level", "sound", "echo") if type(obj.get(name)) in (int, float)})

    async def _on_near(self, obj: dict) -> None:
        """The voice filter of the page: somebody speaks, and it is not known yet who. `like`: it could be the owner."""
        if not self._live or obj.get("on") is not True:
            return
        self._floor.somebody_speaks()
        if obj.get("like") is True and self._floor.audible and not self._floor.paused:
            await self._hush()
        await self._refresh()

    async def _on_judged(self, obj: dict) -> None:
        """What the voice filter decided, for the debug log."""
        verdict = obj.get("verdict")
        if verdict not in ("you", "part", "other", "pressed"):
            return
        more: dict[str, Any] = {name: round(obj[name], 2) for name in ("score", "seconds", "limit") if _number(obj.get(name))}
        if (rule := obj.get("rule")) in ("sentence", "short", "after"):
            more["rule"] = rule
        if isinstance(looks := obj.get("looks"), list):
            more["looks"] = [[round(x, 2) for x in one] for one in looks[:MOST_LOOKS]
                             if isinstance(one, list) and len(one) == 2 and all(map(_number, one))]
        if obj.get("learned") is True:
            more["learned"] = True
        self._trace.add("judged", verdict=verdict, **more)

    async def _on_playback(self, obj: dict) -> None:
        if obj.get("idle") is not True or not self.active:
            return
        self._played += 1
        self._hushed_at = None
        self._floor.audible = False     # not a sign of life: nobody may be listening
        self._news.played()
        if self._turn.over and self._planned_shown:     # its last caption never came
            self._planned_shown = ""
            await self._send({"t": "planned", "text": ""})
        await self._refresh()
        await self._quiet()

    async def _on_tone(self, _obj: dict) -> None:
        if self._live and self._provider == "test":
            piece = _tone_piece()
            for _ in range(15):
                await self._page.send_bytes(piece)

    # Start

    def _failed(self, reason: str) -> None:
        """The chip shows it for a while once the call is over."""
        self._last_error, self._failed_at = _one_line(reason, 200), self._clock()

    async def _on_start(self, obj: dict) -> None:
        try:
            self._accept(obj)
        except _Refused as refusal:
            if not self.active:
                self._failed(str(refusal))
            await self._error(str(refusal), refusal.code)
            await self._refresh()
            return
        await self._refresh()
        self._spawn(self._connect(obj))

    def _accept(self, obj: dict) -> None:
        if self._phase != "new":
            raise _Refused("This call was already started.")
        given = obj.get("sessionKey")
        if given in (None, ""):
            focus = ""
        else:
            focus = slot_key(given) if isinstance(given, str) and _SESSION_KEY.fullmatch(given) else ""
            if not focus:
                raise _Refused("invalid session key")
        config = self._settings.get_config()
        provider = obj.get("provider") or config["provider"]
        if provider not in PROVIDERS:
            raise _Refused("unknown provider")
        if provider != "test" and self._settings.minutes_today() >= config["dailyCapMinutes"]:
            raise _Refused(_cap_message(config["dailyCapMinutes"]), "daily_cap")
        if provider == "nova":
            if not (config["awsProfile"] and config["awsAccount"]):
                raise _Refused("Choose an AWS profile and confirm its account in Settings first.", "aws_setup")
        elif provider != "test" and not self._settings.get_key(provider):
            raise _Refused(f"No key is saved for {provider}. Add one in Settings.", "no_key")
        if config["onlyMyVoice"] and obj.get("filter") is not True:
            raise _Refused("\"Answer only my voice\" was turned on somewhere else. Try again. If that does not help, reload the page.", "reload")
        self.focus, self._provider, self._config = focus, provider, config
        self._phase = "connecting"
        self._last_error, self._failed_at, self._broken = "", -math.inf, False

    async def _connect(self, obj: dict) -> None:
        provider, config, again = self._provider, self._config, obj.get("again") is True
        self._trace = self._record(**self._header(again), device=_device(obj.get("device")))
        try:
            if provider != "test":
                if provider == "nova":
                    await self._check_account()
                self._link = await self._open_link(obj)
        except _Refused as refusal:
            if self._phase == "connecting":
                self._phase = "new"
                if self._failed_at == -math.inf:
                    self._failed(str(refusal))
                await self._error(str(refusal), refusal.code)
                await self._refresh()
                self._trace.end()
            return
        if self._phase != "connecting":     # stopped meanwhile
            if self._link is not None:
                await self._link.close()
            self._trace.end()
            return
        self._phase = "live"
        self._began_at = self._clock()
        self._floor.touch()
        self._traffic = Traffic(self._clock)
        self._usage = Usage(self._settings, provider, self._model, self._clock)
        self._usage.session()
        log.info("call: started, provider=%s kind=%s again=%s", provider, "desk" if self._desk else "talk", again)
        if self._link is not None:
            self._spawn(self._listen(self._link))
        self._spawn(self._timer())
        await self._send({"t": "state", "state": "listening", "provider": provider,
                          **({"debug": self._trace.id} if self._trace.id else {})})
        await self._refresh()
        if self._link is None or not self._live:
            return
        if self.focus:
            self._watch.follow(self.focus)
        if config["greeting"] and not again:
            self._news.put(Item(self._greeting, wanted=lambda: not self._floor.owner_came, retry=False))
        if self._desk is not None:
            self._attached = True
            stood = self._desk.broke_off() if again else None
            await self._desk.attach(self._desk_news, self._desk_changed, goes_on=stood is not None)
            if stood is not None:
                if stood.key and self._news.topic is None:
                    self._news.move(stood.key, stood.title)
                    self._news.staying = stood.staying
                if stood.line and not await self._desk.connect(stood.line):
                    await self._change_line("", greet=False)
                if stood.cut:
                    self._news.put(Item(lambda: prompts.picking_up(stood.unsaid), wanted=lambda: not self._desk.last_words))
            await self._send_tasks()
            for update in self._desk.untold():
                self._put_update(update)
            await self._show_topic()

    def _header(self, again: bool) -> dict[str, Any]:
        """The first line of the debug log."""
        desk = self._all_desk
        key = self.focus
        target = ("bot" if bot_slug(key) else "session") if key else ""
        name = ""
        if key and desk is not None:
            view = desk.view()
            name = next((row.get("title") or "" for row in view.get("sessions") or () if row.get("key") == key), "") or \
                next((row.get("name") or "" for row in view.get("bots") or () if row.get("thread") == key), "")
        return {"type": "orchestrator" if desk is not None and not key else "direct", "target": target,
                "key": key, "name": name, "provider": self._provider, "model": model_key(self._provider),
                "language": self._config["language"], "again": again, **({"as": True} if key else {})}

    async def _check_account(self) -> None:
        """Nova is billed to an AWS account: go on only with the one the owner said yes to."""
        profile, region = self._config["awsProfile"], self._config["awsRegion"]
        try:
            account = await asyncio.to_thread(self._aws_account, profile, region)
        except aws.AwsError as exc:
            raise _Refused(str(exc), exc.code) from None
        except Exception as exc:
            raise _Refused(f"The AWS account of '{profile}' could not be checked ({type(exc).__name__}).",
                           aws.trouble(str(exc)) or "aws") from None
        if account != self._config["awsAccount"]:
            raise _Refused(f"AWS profile '{profile}' now belongs to account {account}, not to the one you confirmed. "
                           "Confirm it in Settings.", "aws_account")

    async def _open_link(self, obj: dict) -> links.Link:
        """The link is kept in `_link` while it opens, so that a stop can close it."""
        try:
            self._model = model_key(self._provider)
            self._link = link = self._make_link(self._provider, self._setup(obj))
            await link.open()
            return link
        except Exception as exc:
            reason = outbound(why(exc))
            code = getattr(exc, "code", "")
            if not (isinstance(code, str) and code):
                code = aws.trouble(reason) or "connect"
        link, self._link = self._link, None
        if link is not None:
            await self._guarded(link.close())
        if self._phase == "connecting":
            self._failed(reason)
            log.warning("call: could not connect to %s (%s)", self._provider, code)
        raise _Refused(f"could not connect to {self._provider}: {reason}", code)

    def _setup(self, obj: dict) -> links.Setup:
        config, provider = self._config, self._provider
        others = tuple(tag for tag in config["transcriptionLanguages"] if tag != config["language"])
        follow = config["followSpokenLanguage"]
        self._own_tools = TalkTools(
            self._crew, emit=self._tools_say, on_language=self._change_language, on_stop=self._voice_stops,
            focus=self.focus, allow_others=config["allowOtherSessions"], utterances=self._utterances,
            confirm_first=config["confirmBeforeSending"], on_sent=self._request_sent,
            on_send_failed=self._request_failed,
            tidy=self._tidy if config["improvePrompts"] and provider in TIDIERS else None,
            sleep=self._sleep, clock=self._clock)
        desk = self._all_desk if not self.focus else None
        if desk is not None:
            zone = obj.get("timeZone")
            self._desk = desk
            desk.tell_voice, desk.page_says = self._tell_voice, self._tools_say
            desk.follow_language, desk.other_languages = follow, others
            desk.zone = zone if isinstance(zone, str) and _ZONE.fullmatch(zone) else ""
            desk.last_words = ""
            instructions, tools = desk.instructions, desk.tools
            self._lines = Lines(desk.keep_lines)
            self._reminders = Reminders(desk, note=self._correct, busy=lambda: bool(self._tool_jobs), spawn=self._spawn,
                                        clock=self._clock, sleep=self._sleep)
        else:
            self.talk = own = self._own_tools

            def instructions(tag: str) -> str:
                return prompts.talk_instructions(tag, attached=bool(self.focus), locked=own.locked, follow=follow,
                                                 others=others)
            tools = TOOLS
        self._background_tools = {tool["name"] for tool in tools if tool.get("async")}
        setup = links.Setup(instructions=instructions, tools=tools, language=config["language"],
                            voice=self._voice_of(self.focus, config, provider), also_spoken=others, trace=self._trace)
        if provider == "nova":
            setup.aws_profile, setup.aws_region = config["awsProfile"], config["awsRegion"]
            setup.patience = config["patience"]
        else:
            setup.key = self._settings.get_key(provider) or ""
        return setup

    def _greeting(self) -> str:
        return prompts.greeting(self._config["language"], bool(self._desk and self._desk.going_on()))

    # Sound up

    async def audio(self, pcm: bytes) -> None:
        if not self._live or not pcm or len(pcm) > MAX_FRAME or len(pcm) % 2:
            return
        await self._guarded(self._audio(pcm))

    async def _audio(self, pcm: bytes) -> None:
        traffic, floor = self._traffic, self._floor
        traffic.frame()
        speech = is_speech(pcm)
        if floor.frame(speech) and not floor.paused:
            await self._hush()
        if speech:
            floor.owner_spoke(active=not self._away)     # street noise must not keep a locked phone's call open
            traffic.speech(pcm)
            if self._reminders is not None:
                self._reminders.owner_spoke()
            self._watch_hearing()
        await self._refresh()
        if self._link is not None:
            if self._renewing:
                self._held_sound += pcm
                del self._held_sound[:-HELD_SOUND]
            elif not self._resting:
                await self._to_link(self._link.hear(pcm))
            return
        self._echo_bytes += len(pcm)
        if traffic.frames % ECHO_EVERY == 0:
            await self._send({"t": "echo", "bytes": self._echo_bytes, "frames": traffic.frames})

    def _watch_hearing(self) -> None:
        """A muted microphone sends nothing more, so the chip needs a look of its own when the speech is over."""
        async def watch() -> None:
            try:
                while self._floor.hearing:
                    await self._sleep(0.25)
            finally:
                self._hearing_watch = False
            await self._refresh()

        if not self._hearing_watch:
            self._hearing_watch = True
            self._spawn(watch())

    async def _hush(self) -> None:
        """The voice is quiet at once. A service can take seconds to notice that somebody talks over it; if it never
        does, that was a noise, and the voice goes on where it was."""
        async def wait(link: links.Link | None) -> None:
            patience = link.cut_within if link else 0
            while self._hushed_at is not None and self._floor.quiet_for < patience:
                if self._clock() - self._hushed_at >= patience + LONG_WORDS:
                    self._floor.din = True      # a street, not the owner: it must not silence the voice for good
                    break
                await self._sleep(0.25)
            await self._unhush()

        if self._hushed_at is None:
            self._hushed_at = self._clock()
            self._trace.add("hush", on=True)
            await self._send({"t": "hush", "on": True})
            self._spawn(wait(self._link))

    async def _unhush(self) -> None:
        if self._hushed_at is not None:
            self._hushed_at = None
            self._trace.add("hush", on=False)
            await self._send({"t": "hush", "on": False})
            await self._refresh()

    # Events of the link

    async def _listen(self, link: links.Link) -> None:
        try:
            async for event in link.stream():
                if not self._live or isinstance(event, links.Ended):
                    break
                await self._guarded(self._event(event))
        except Exception as exc:
            await self._fail(exc)
            return
        await self.stop("provider_closed")

    async def _event(self, event: links.Event) -> None:
        if isinstance(event, links.Used):
            self._usage.report(event.report)
            return
        self._traffic.event()
        match event:
            case links.Sound(pcm):
                await self._make_way()
                self._floor.voice_sounds()
                self._voice_began()
                self._trace.heard(pcm)
                self._news.voice_sound(len(pcm))
                self._new_turn().sound(len(pcm) / VOICE_BYTES, self._clock())
                await self._page.send_bytes(pcm)
            case links.Words():
                await self._words(event)
            case links.Planned(text):
                await self._make_way()
                turn = self._new_turn()
                turn.planned = f"{turn.planned} {text}"
                await self._show_planned()
            case links.Cut():
                await self._cut()
            case links.TurnDone():
                await self._turn_done()
            case links.Call():
                self._voice_began()
                self._floor.touch()
                self._start_tool(event)
            case links.Dropped(ids):
                self._trace.add("tools_dropped", ids=ids)
                for call_id in ids:
                    if (job := self._tool_jobs.pop(call_id, None)) is not None:
                        job.cancel()
            case links.Leaving():
                self._usage.turn_over()
                self._start_renewal("the vendor closes the connection soon")
            case links.Fault(message):
                self._trace.add("fault", text=message)
                self._failed(message)
                log.warning("call: the vendor reported a fault")
                await self._error(outbound(message), aws.trouble(message) if "connection ended" in message else "")
        await self._refresh()

    async def _make_way(self) -> None:
        """For an answer to what the owner said over the rest of the last one."""
        if self._floor.talked_over:
            await self._cut(by="app")

    @property
    def _played_to(self) -> float:
        return self._clock() if self._hushed_at is None else self._hushed_at

    def _new_turn(self) -> Turn:
        """The one that goes on, or the next one if that is over."""
        if self._turn.over:
            self._turn = Turn()
        return self._turn

    def _voice_began(self) -> None:
        self._news.voice_began()
        if self._reminders is not None:
            self._reminders.voice_began()

    async def _words(self, words: links.Words) -> None:
        self._floor.touch()
        self._trace.words(words)
        owner = words.role == "user"
        line = self._lines.add("owner" if owner else "voice", words.text, whole=words.whole, final=words.final,
                               item=words.item)
        if owner:
            if words.text.strip():
                self._turn = Turn()
                self._floor.owner_words()
                self._news.owner_words()
                if self._floor.talked_over:     # the service has finished, and says nothing of what still plays
                    await self._cut(by="app")
            if self._desk is None:
                self._utterances.heard(words.text, whole=words.whole, done=words.final, item=words.item)
            else:
                self._desk.last_words = line
        else:
            if self._turn.over and not self._turn.planned:
                self._turn = Turn()
            self._turn.said.add(words.text, whole=words.whole, final=words.final, item=words.item)
            self._news.voice_words(words.text, whole=words.whole, final=words.final, item=words.item)
        if self._reminders is not None:
            if owner:
                self._reminders.owner_words(words.item)
            else:
                self._reminders.voice_words(words.text, whole=words.whole, final=words.final, item=words.item)
        await self._send({"t": "transcript", "role": words.role, "text": words.text, "final": words.final,
                          "cumulative": words.whole, "itemId": words.item})
        await self._show_planned()

    async def _show_planned(self) -> None:
        """What the voice is about to say in this answer and has not been confirmed as spoken, for services that tell it before."""
        text = self._turn.left
        if text != self._planned_shown:
            self._planned_shown = text
            await self._send({"t": "planned", "text": text})

    async def _cut(self, by: str = "service") -> None:
        self._trace.add("cut", by=by)
        self._traffic.cuts += 1
        self._turn = Turn()
        self._floor.answering = self._floor.audible = False
        self._utterances.cut()
        self._news.cut(self._hushed_at)
        self._hushed_at = None      # the page drops what it held
        if self._reminders is not None:
            self._reminders.cut()
        self._planned_shown = ""
        await self._send({"t": "interrupted"})

    async def _turn_done(self) -> None:
        self._traffic.turns += 1
        self._trace.turn()
        self._turn.over = True
        self._floor.answering = False
        self._utterances.cut()
        self._usage.turn_over()
        told = self._news.turn_done()
        if self._reminders is not None:
            self._reminders.turn_done(told_news=told)
        await self._send({"t": "turn_complete"})

    # Tools

    def _start_tool(self, call: links.Call) -> None:
        job = self._spawn(self._tool(call))
        self._tool_jobs[call.id] = job

        def over(_task: object) -> None:
            if self._tool_jobs.get(call.id) is job:
                del self._tool_jobs[call.id]
            self._floor.busy()
        job.add_done_callback(over)

    async def _tool(self, call: links.Call) -> None:
        known = {"t": "tool", "name": call.name, "id": call.id}
        asked = self._trace.add("tool", name=call.name, id=call.id, args=call.args)
        try:
            with self._trace.because(asked):
                await self._run_tool(call, known)
        except asyncio.CancelledError:
            if self._live:      # withdrawn by the vendor: the page must not show it as running for ever
                await self._send({**known, "status": "done", "ok": False, "target": ""})
            raise

    async def _run_tool(self, call: links.Call, known: dict[str, Any]) -> None:
        target, result, began, conversation = "", None, self._clock(), self._opened
        await self._send({**known, "status": "start"})
        try:
            result = await self._result_of(call)
            if self._desk is not None:
                target = str(self._desk.tool_target(call.name, call.args, result) or "")
                if call.name not in _CALL_TOOLS and (about := self._desk.about()) is not None:
                    self._news.move(*about)
                    if call.name in _READS and result.get("status" if call.name == "read_result" else "state"):
                        self._tells_news(about[0], call.args, result)
                    await self._show_topic()
                elif call.name in _NO_SUBJECT and not result.get("error") and self._desk.line_topic() is None:
                    self._news.leave()
                    await self._show_topic()
        except Exception as exc:
            result = result if result is not None else {"error": "tool_failed"}
            log.error("call: tool failed with %s", type(exc).__name__)
        error = result.get("error") if isinstance(result, dict) else None
        self._trace.add("tool_done", name=call.name, id=call.id, ok=not error, target=target,
                        seconds=round(self._clock() - began, 1), **({"error": error} if error else {}))
        name = call.name if _CODE.fullmatch(call.name) else "?"
        log.info("call: tool %s: %s", name, "ok" if not error else
                 error if isinstance(error, str) and _CODE.fullmatch(error) else "error")
        link = self._link
        if self._desk is not None and not error and self._desk.line_key() != self._as:
            await self._change_line(self._desk.last_words)
        await self._ready.wait()
        if link is None or not self._live:
            return
        if conversation != self._opened:        # the voice that asked has handed over
            if call.name != "put_through":
                await self._note(f"{EVENT} Before the owner was handed over, {call.name} was called. Its result:\n{prompts.fence(json.dumps(result, ensure_ascii=False), 2000)}\n"
                                 "Say in one short sentence what of it the owner does not know yet.")
            await self._send({**known, "status": "done", "ok": not error, "target": target})
            return
        if call.name in _SHOWS and self._desk is not None:
            asked = self._clock()       # "it is on your screen" is often on its way, and its words come after the call
            while "screen" not in self._turn.text and self._live and self._clock() - asked < (CARD_WAIT_TALKING if self._floor.audible else CARD_WAIT):
                await self._sleep(0.1)
        if self._desk is not None and isinstance(result, dict) and not self._turn.over and (said := self._turn.text):
            result = {**result, "already_said": said[-SAID_BEFORE:], "go_on": _GUESSED if call.name == "list_open" else _ALREADY}
        if not await self._to_link(link.answer(call.id, call.name, result,
                                               when_idle=call.name in self._background_tools)):
            return
        await self._send({**known, "status": "done", "ok": not error, "target": target})
        if self._floor.audible:
            self._spawn(self._quiet_later(self._played))
        else:
            await self._quiet()

    async def _result_of(self, call: links.Call) -> Any:
        if self._desk is not None and call.name in ("next_update", "stay_on_this"):
            return self._stays() if call.name == "stay_on_this" else self._next_update(call.args)
        if self._desk is not None and call.name not in _CALL_TOOLS:
            return await self._desk.execute(call.name, call.args)
        assert self._own_tools is not None
        return await self._own_tools.run(call.name, call.args)

    async def _quiet_later(self, played: int) -> None:
        await self._sleep(PLAYED_WITHIN)
        if self._played == played and not self._between and self._live and self._link is not None:
            await self._to_link(self._link.quiet())

    async def _change_language(self, tag: str) -> str:
        await self._ready.wait()
        if self._link is None:
            return "none"
        try:
            method = await self._link.speak(tag)
        except Exception as exc:
            await self._fail(exc)
            return "failed"
        self._trace.add("language", tag=tag, method=method)
        log.info("call: language changed (%s)", method)
        return method

    async def _voice_stops(self) -> None:
        self._spawn(self.stop("model_requested"), outlives=True)

    async def _tidy(self, words: str) -> tuple[str, bool, str]:
        provider = self._provider
        more = {"http": self._tidy_http} if self._tidy_http is not None else {}
        done = await tidy(provider, self._settings.get_key(TIDIERS[provider]) or "", words, self._config["language"],
                          **more)
        if done.usage_key and done.counts:
            self._usage.tokens(done.usage_key, done.counts)
        self._trace.add("tidied", before=words, after=done.text, rewritten=done.rewritten, reason=done.reason)
        log.info("tidy: provider=%s rewritten=%s latency=%dms reason=%s", provider, done.rewritten, done.latency_ms,
                 done.reason or "-")
        return done.text, done.rewritten, done.reason

    # Telling the voice something

    async def _note(self, text: str, *, typed: bool = False) -> None:
        if not self._live or self._link is None:
            return
        if self._between:
            self._held.append((text, typed, self._trace.cause()))
            return
        if self._reminders is not None and not typed:
            self._reminders.noted()
        if await self._to_link(self._link.typed(text) if typed else self._link.note(text)):
            await self._quiet()

    async def _quiet(self) -> None:
        """Lets the vendor speak about what was added, when the page plays nothing."""
        if self._link is not None and self._live and not self._floor.audible and not self._between:
            await self._to_link(self._link.quiet())

    async def _tell_voice(self, text: str) -> None:
        await self._note(text)

    async def _correct(self, text: str) -> None:
        with self._trace.because(self._trace.add("reminder", text=text)):
            await self._note(text)

    async def _give(self, item: Item, text: str, first: bool) -> None:
        if first and item.announce is not None:
            await self._send({"t": "announce", **item.announce})
        with self._trace.because(item.because()):
            await self._note(text)

    async def _session_news(self, news: News) -> None:
        if not self._live:
            return
        if news.kind == "done":
            latest, more = self._own_tools.reading.give(self.focus, news.text)
            text = (f"{EVENT} You have finished a step. Tell the owner in one or two short sentences what you did, "
                    f"in the first person and in your own words. Your latest message:\n{latest}"
                    + (f"\n{more} The tool for that is read_latest." if more else ""))
        elif news.kind == "approval":
            text = (f"{EVENT} You need an approval. Tell the owner in one short sentence, in the first person, that they must "
                    "approve or deny it in the session window. You cannot do that for them.")
        else:
            self._last_error = _one_line(news.text, 200)
            text = (f"{EVENT} Something went wrong with your work. Tell the owner in one short sentence, in the first person. "
                    f"Detail:\n{prompts.fence(news.text, 300)}")
        because = self._trace.add("update", source="session", key=self.focus, status=news.kind, text=news.text)
        self._news.put(Item(lambda: text, announce={"kind": news.kind}, because=lambda: because))
        await self._refresh()

    async def _request_sent(self, _text: str, _queued: bool, total: int | None, _turn: int) -> None:
        if self._live:
            self._watch.expect(self.focus, total)
            await self._refresh()

    async def _request_failed(self, reason: str) -> None:
        await self._note(f"{EVENT} The owner's request did not reach your work. Say so in one short sentence, and do "
                         f"not try again unless the owner asks. Reason:\n{prompts.fence(reason, 200)}")

    # The desk

    # Both return a task: the desk may await them or just call them.
    def _desk_news(self, update: Any) -> Awaitable[Any]:
        async def put() -> None:
            self._put_update(update)
        return self._spawn(put())

    def _desk_changed(self) -> Awaitable[Any]:
        return self._spawn(self._send_tasks())

    def _put_update(self, update: Any) -> None:
        """One item stands for all that is new in that session or Bot chat, also for what comes while it waits."""
        if not self._live:
            return
        desk, key, ids = self._desk, update.key, []

        def first() -> Any:
            return next(iter(desk.untold(key)), None)

        def note() -> str:
            text, ids[:] = desk.news_text(key, moves=item.moves, others=item.others)
            return text

        def told() -> None:
            if self._reminders is not None:
                for task, news in desk.questions(ids):
                    self._reminders.question_told(task, news)
            self._spawn(desk.heard(list(ids)), outlives=True)

        if update.id not in self._logged:
            self._logged[update.id] = self._trace.add("update", source="bot" if bot_slug(key) else "session", key=key,
                                                      task=update.task, name=update.title, status=update.kind, text=update.text)
        item = Item(note, announce={"kind": update.kind, "task": update.task}, wanted=lambda: first() is not None, told=told,
                    doubted=lambda: desk.doubted(ids), spared=lambda: desk.spared(ids), topic=key, title=update.title,
                    rank=lambda: desk.rank(key), approval=lambda: any(u.kind == "approval" for u in desk.untold(key)),
                    because=lambda: self._logged.get(ids[-1], 0) if ids else 0)
        self._news.put(item)

    def _next_update(self, args: Any) -> dict[str, Any]:
        """The voice asks for it, because the owner did."""
        for update in self._desk.untold():
            self._put_update(update)        # also one that the voice passed over before
        about = _text(args.get("about")).strip() if isinstance(args, dict) else ""
        key = self._desk.waits_about(about) if about else None
        if about and key is None:
            return {"status": "nothing new waits about that", "waiting": self._desk.titles(),
                    "next": "To tell how it stands, call read_session or read_result."}
        text = self._news.take(key)
        if text:
            return {"update": text}
        return {"status": "nothing new waits", **self._desk.still_open()}

    def _tells_news(self, key: str, args: Any, result: dict[str, Any]) -> None:
        """The voice reads an answer that is news as well: it is told with this turn, and not once more."""
        onward = isinstance(args, dict) and (args.get("next") or args.get("part") not in (None, "", 1, 1.0, "1"))
        waiting = self._desk.untold(key)
        if onward or not waiting:
            return
        self._put_update(waiting[-1])
        if self._news.take(key):
            result["not_told_yet"] = "The owner has not heard this answer yet. Tell its outcome too, in one or two sentences."

    def _stays(self) -> dict[str, Any]:
        self._news.stay()
        return dict(_STAYS)

    async def _on_next(self, _obj: dict) -> None:
        if self._live and self._desk is not None:
            for update in self._desk.untold():
                self._put_update(update)
            self._news.go_on()

    async def _on_stay(self, _obj: dict) -> None:
        if self._live and self._desk is not None:
            self._news.stay()
            await self._show_topic()

    async def _held_back(self, items: list[Item], again: bool) -> None:
        announce = items[0].announce or {}
        kind = announce.get("kind", "") if self._desk.line_key() else "approval" if items[0].approval() else announce.get("kind", "")
        await self._send({"t": "held", "kind": kind, "title": items[0].title, "count": len(items), "again": again})

    async def _show_topic(self) -> None:
        """What the call is about, what waits, and how long until the next subject may begin."""
        if not self._live or self._desk is None:
            return
        news = self._news
        left = news.rest_left()
        ends = 0.0 if math.isinf(left) else self._clock() + left
        view = {"topic": {"key": news.topic or "", "title": news.title}, "line": self._desk.line_key(), "phase": news.phase, **self._desk.updates_view()}
        if self._topic_shown[0] != view or abs(self._topic_shown[1] - ends) > 1:
            self._topic_shown = (view, ends)
            await self._send({"t": "topic", **view, "left": None if math.isinf(left) else math.ceil(left)})

    async def _send_tasks(self) -> None:
        if not self._live:
            return
        view = dict(self._desk.view())
        line = (str(view.get("directKey") or ""), str(view.get("direct") or ""))
        if line != (self._on_line or ("", "")):
            self._trace.add("line", key=line[0], name=line[1], **({"as": True} if line[0] else {}))
        self._on_line = line
        past = view.get("past")
        at = past.get("at") if isinstance(past, dict) else None
        if at is not None and at == self._past_sent:
            del view["past"]
        elif at is not None:
            self._past_sent = at
        await self._send({"t": "tasks", **view})
        await self._show_topic()

    async def _on_text(self, obj: dict) -> None:
        text = clean(prompts.without_app_marks(clean(_text(obj.get("text")))))
        if not text or not self._live or self._desk is None:
            return
        self._floor.touch()
        if len(text) > MAX_TYPED:
            await self._attach("text", " ".join(text[:40].split()), text)
            return
        self._floor.owner_words()
        self._news.owner_words()
        assert self._reminders is not None
        self._reminders.owner_typed()
        self._desk.last_words = self._lines.add("owner", text, final=True)
        await self._send({"t": "typed", "text": text})
        with self._trace.because(self._trace.add("typed", text=text)):
            await self._note(text, typed=True)

    async def _on_attach(self, obj: dict) -> None:
        kind, name, body = _text(obj.get("kind")), _text(obj.get("name")), obj.get("body")
        if not self._live or self._desk is None or kind not in ("file", "text") or not isinstance(body, str):
            return
        self._floor.touch()
        await self._attach(kind, name, body)

    async def _attach(self, kind: str, name: str, body: str) -> None:
        self._floor.owner_came = True
        try:
            made = self._desk.add_attachment(kind, name, body)
        except Exception as exc:
            log.warning("call: attachment refused (%s)", type(exc).__name__)
            await self._error("That could not be attached.")
            return
        await self._send({"t": "attached", "id": made.id, "kind": kind, "name": made.name, "chars": len(body)})
        what = (f"shared the file \"{prompts.clean_title(made.name)}\"" if kind == "file"
                else f"pasted {len(body)} characters of text")
        note = (
            f"{EVENT} The owner {what}. Its id is {made.id}. You cannot see what is in it. Pass the id in 'attach' to "
            "the task that should read it. If it is not clear what to do with it, ask in one short sentence.")
        with self._trace.because(self._trace.add("attached", source=kind, name=made.name, id=made.id, chars=len(body))):
            await self._note(note)

    async def _on_connect(self, obj: dict) -> None:
        to = obj.get("to")
        if isinstance(to, str) and self._live and self._desk is not None:     # empty: back to the voice itself
            self._floor.touch()
            with self._trace.because(self._trace.add("chosen", key=to.strip()[:MAX_CONNECT])):
                self._spawn(self._connect_to(to.strip()[:MAX_CONNECT]))

    async def _connect_to(self, to: str) -> None:
        problem = await self._desk.connect(to)
        if problem:
            await self._error(str(problem), "connect_to")
            return
        if (line := self._desk.line_topic()) is not None:
            self._news.move(*line)
        else:
            self._news.leave()
        await self._show_topic()
        await self._change_line("")

    def _voice_of(self, key: str, config: dict[str, Any], provider: str) -> str:
        return self._all_desk.voice(provider, key) if self._all_desk is not None else config["voiceName"].get(provider, "")

    async def _change_line(self, words: str, *, greet: bool = True) -> None:
        """The voice becomes the one the owner is put through to, or itself again, in a conversation of its own."""
        async with self._changing:
            await self._ready.wait()
            desk, link, key = self._desk, self._link, self._desk.line_key()
            if key == self._as or link is None or not self._live:
                return
            spoken = self._spoken()
            left, talk = self._as_name, spoken[self._as_since:] if self._as else []
            await desk.line_opens(spoken)
            self._as, self._as_name, self._as_since = key, desk.line_name(), len(spoken)
            self._opened += 1
            self._turn = Turn()
            self._news.cut()            # what the voice before was telling is told once more
            if self._reminders is not None:
                self._reminders.cut()
            link.setup.tools = desk.tools
            link.setup.voice = self._voice_of(key, self._config, self._provider)
            self._background_tools = {tool["name"] for tool in desk.tools if tool.get("async")}
            if left and words:
                link.forget(words)      # else the voice there goes back at once when the owner comes again
            self._start_renewal("the owner is put through" if key else "the owner is back", to=key)
            if greet:
                await self._note(desk.connected_note(words, left, talk))
                if not key:
                    for update in desk.untold():
                        self._put_update(update)
                    self._news.came_back()

    # Trouble

    async def _rest_later(self, pause: int) -> None:
        """A paused call keeps no connection: it would cost money and use up the day's minutes."""
        since = self._clock()
        while self._live and self._floor.paused and pause == self._pauses:
            await self._sleep(1.0)
            waited = self._clock() - since
            busy = self._floor.answering or self._tool_jobs
            if self._link is None or not self._floor.paused or pause != self._pauses:
                return
            if waited < REST_AFTER or self._renewing or (busy and waited < REST_ANYWAY) or not self._link.can_rest:
                continue
            self._resting = True
            self._ready.clear()
            self._floor.answering = False
            self._usage.rest()
            self._trace.add("rest")
            log.info("call: paused, the voice connection is closed until it goes on")
            await self._guarded(self._link.rest())
            return

    def _start_renewal(self, reason: str, to: str | None = None) -> None:
        if self._between or not self._live or self._link is None:
            return
        self._renewing = True
        self._ready.clear()
        self._traffic.recovering()
        log.info("call: new connection, because %s", reason)
        with self._trace.because(self._trace.add("renew", reason=reason)):
            self._spawn(self._renew(self._link, to))    # not here: the link's own reader may be waiting for us

    async def _renew(self, link: links.Link, to: str | None) -> None:
        if to is None:
            await self._send({"t": "state", "state": "reconnecting", "provider": self._provider})
        if not await self._to_link(link.renew() if to is None else link.change(to)) or not self._live:
            return
        self._usage.go_on()
        while self._held_sound:     # more can come in while this is sent, and it must stay in order
            piece = bytes(self._held_sound[:MAX_FRAME])
            del self._held_sound[:MAX_FRAME]
            if not await self._to_link(link.hear(piece)):
                return
        self._renewing = self._floor.answering = False
        self._ready.set()
        await self._send({"t": "state", "state": "listening", "provider": self._provider})
        held, self._held = self._held, []
        for text, typed, because in held:
            with self._trace.because(because):
                await self._note(text, typed=typed)
        await self._quiet()

    async def _fail(self, exc: Exception) -> None:
        if not self._live or self._broken:
            return
        self._broken = True
        name = type(exc).__name__
        self._trace.add("fault", text=why(exc))
        self._failed(name)
        log.warning("call: the voice connection failed (%s)", name)
        await self._error(f"voice connection failed: {name}", aws.trouble(why(exc)) or "dropped")
        await self.stop("provider_closed")

    # Timer

    async def _timer(self) -> None:
        while self._live:
            await self._sleep(self._tick_every)
            await self._guarded(self.tick())

    async def tick(self) -> None:
        if not self._live:
            return
        self._usage.minutes()
        config = self._settings.get_config()
        used, cap = self._settings.minutes_today(), config["dailyCapMinutes"]
        await self._send({"t": "meter", "minutesToday": round(used, 2), "capMinutes": cap})
        self._save_talk()
        idle_minutes = config["idleMinutes"]
        if self._floor.paused:
            idle_minutes = max(PAUSED_IDLE_MINUTES, idle_minutes)
        if self._link is not None and used >= cap:     # the test mode costs nothing
            self._failed(_cap_message(cap))
            await self._error(_cap_message(cap), "daily_cap")
            await self.stop("daily_cap")
        elif self._clock() - self._floor.active_at >= idle_minutes * 60:
            await self.stop("idle")
        else:
            self._traffic.log_stats(self._news.count)
            if self._traffic.stalled():
                self._start_renewal("the owner speaks and nothing comes back")
            await self._refresh()

    def _stands(self) -> Stood:
        line = self._lines.latest
        speaking = self._floor.answering or self._floor.audible
        return Stood(self._news.topic or "", self._news.title, self._news.staying, unsaid=self._turn.unsaid(self._played_to) if speaking else "",
                     cut=speaking or (line is not None and line.who == "owner"), line=self._as)

    def _spoken(self) -> list[tuple[str, str]]:
        """The conversation, with what the owner has just heard of an answer that has no caption yet."""
        lines = self._lines.spoken()
        if (self._floor.answering or self._floor.audible) and (more := self._turn.heard_since(self._played_to)):
            before = lines.pop()[1] + " " if lines and lines[-1][0] == "voice" else ""
            lines.append(("voice", f"{before}{more} ..."))
        return lines

    def _save_talk(self) -> None:
        if not self._attached:
            return
        try:
            self._desk.keep(self._desk_news, self._spoken(), self._clock() - self._began_at, self._stands())
        except Exception as exc:  # a full disk must not end the call, nor its limits
            log.warning("call: the conversation was not saved (%s)", type(exc).__name__)

    # Stop

    async def close(self) -> None:
        await self.stop("page_closed")

    async def stop(self, reason: str) -> None:
        if self._stopping is None:
            if not self.active:
                if reason != "stopped":     # the page is gone, so nothing may start here any more
                    self._phase = "ended"
                return
            was_live, self._phase = self._live, "ended"
            # In a task of its own: the caller may be one of the tasks that end here, or may be cancelled itself.
            self._stopping = asyncio.create_task(self._finish(reason, was_live, asyncio.current_task()))
        if asyncio.current_task() is not self._stopping:
            await asyncio.shield(self._stopping)

    async def _finish(self, reason: str, was_live: bool, caller: asyncio.Task[Any] | None) -> None:
        log.info("call: stopped, reason=%s", reason)
        self._trace.add("stop", reason=reason)
        if reason == "provider_closed":
            self._failed(self._last_error or "the provider ended the connection")
        if was_live:
            self._usage.minutes()
            self._usage.turn_over()
        self._watch.stop()
        self._news.drop()
        ending = [task for task in self._tasks if task is not caller]
        for task in ending:
            task.cancel()
        if ending:
            await asyncio.wait(ending, timeout=END_WITHIN)
        if self._link is not None:
            await self._guarded(self._link.close())
        if self._own_tools is not None:
            await self._guarded(self._take_back(self._own_tools))
            self._own_tools.close()     # hanging up also stops a request that is not sent yet
        if self._attached:
            try:
                self._desk.leave(self._desk_news, self._spoken(), self._clock() - self._began_at, self._stands(),
                                 broken=reason in ("page_closed", "provider_closed"))
            except Exception as exc:
                log.error("call: leaving the desk failed (%s)", type(exc).__name__)
        self._trace.end()
        await self._guarded(self._send({"t": "closed", "reason": reason}))
        await self._guarded(self._refresh())

    async def _take_back(self, tools: TalkTools) -> None:
        if tools.pending is not None:
            await tools.reject(tools.pending.id)

    # Chip

    def _state(self) -> str:
        if self._phase == "connecting":
            return "connecting"
        if self._phase != "live":
            return "error" if self._clock() - self._failed_at < ERROR_SHOWN else "idle"
        if self._presses is not None and self._presses.pending is not None:
            return "confirm"
        if self._floor.audible and self._hushed_at is None:
            return "speaking"
        if self._floor.hearing:
            return "hearing"
        return "working" if self._watch.working else "listening"

    def chip(self) -> dict[str, str]:
        return call_chip.view(self._state(), last_error=self._last_error, line=self._lines.latest)

    async def _refresh(self) -> None:
        now = self._state()
        if now != self._shown:
            self._shown = now
            await self._send({"t": "chip", "state": now})

    _PAGE: dict[str, Callable[[Call, dict], Coroutine[Any, Any, None]]] = {
        "start": _on_start, "stop": _on_stop, "confirm": _on_confirm, "reject": _on_reject, "pause": _on_pause,
        "ptt": _on_ptt, "over": _on_over, "near": _on_near, "judged": _on_judged, "playback": _on_playback, "text": _on_text, "connect": _on_connect, "next": _on_next, "stay": _on_stay, "attach": _on_attach,
        "wake": _on_wake, "away": _on_away, "diag": _on_diag, "tone": _on_tone,
    }
