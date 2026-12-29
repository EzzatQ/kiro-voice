"""The web server: every route, who may use it, and the one voice call at a time.

A route is added with `@route(method, path, check)` and in no other way. `guard` runs before every handler and refuses
a route it has no check for, so one that slips past the decorator is closed, not open.
"""

from __future__ import annotations

import asyncio
import contextlib
import enum
import hmac
import importlib.util
import inspect
import json
import logging
import math
import os
from collections import OrderedDict
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from functools import partial
from datetime import date
from typing import Any
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

from . import aws, personal, support
from .approvals import Approvals
from .crew import Crew, CrewError
from .gate import SUBPROTOCOL, Claim, Gate
from .live import MAX_FRAME, LiveReplies
from .pipe import ID_LENGTH, Pipe, read_frames
from .privacy import Scrubber, outbound, saved_secrets
from .settings import APP_NAME, Settings, SettingsError
from .slots import slot_key
from .trace import Recorder
from .voiceprint import VoicePrints

log = logging.getLogger("kiro-voice")

MAX_BODY = 64 * 1024
MAX_CALL_BODY = 512 * 1024
MAX_REPLY = 8000
MAX_SEARCH = 200
PIPE_BEAT = 5.0
EXPIRE_EVERY = 3600             # seconds between two looks for old debug logs
REPLACE_WAIT = 2.0
CHECK_TIMEOUT = 20.0
TLS_TIMEOUT = 8.0
HTTP_TIMEOUT = 20.0

NORMAL, GOING_AWAY, FAILED, REPLACED = 1000, 1001, 1011, 4001

VENDOR_HOSTS = {"gemini": "generativelanguage.googleapis.com", "grok": "api.x.ai", "openai": "api.openai.com"}
ENVIRONMENT = ("PORT", "KIROCREW_APP_NAME", "KIROCREW_HOME", "KIROCREW_GATEWAY_ORIGIN",
               "KIROCREW_GATEWAY_ORIGIN_PROOF", "KIROCREW_PROXY_SECRET")


# What the routes need

class Services:
    """Everything is made from the environment unless it is given."""

    def __init__(self, *, settings: Any = None, secret: str | None = None, gateway_origin: str | None = None,
                 port: int | None = None, gate: Gate | None = None, crew: Any = None, desk: Any = None,
                 live: Any = None, scrubber: Scrubber | None = None, make_link: Callable[..., Any] | None = None,
                 make_call: Callable[..., Any] | None = None, aws_account: Callable[[str, str], str] | None = None,
                 aws_profiles: Callable[[], list[str]] | None = None, transport: Any = None) -> None:
        env = os.environ
        self.secret = env.get("KIROCREW_PROXY_SECRET", "") if secret is None else secret
        self.gateway_origin = env.get("KIROCREW_GATEWAY_ORIGIN", "") if gateway_origin is None else gateway_origin
        self.port = read_port(env.get("PORT", "")) if port is None else port
        self.settings = settings or Settings()
        self.transport = transport or http_transport
        self.gate = gate or Gate(self.secret, self.gateway_origin)
        self.crew = crew or Crew(base=self.gateway_origin, app_name=APP_NAME, secret=self.secret,
                                 transport=self.transport)
        self.scrubber = scrubber or Scrubber(saved_secrets(self.settings.all_keys))
        self.recorder = Recorder(self.settings, self.scrubber)
        self.make_link = make_link or _make_link
        self.make_call = make_call or _make_call
        self.aws_account = aws_account or aws.account_of
        self.aws_profiles = aws_profiles or aws.list_profiles
        self.desk = desk or _make_desk(self.crew, self.settings)
        self.approvals = Approvals(self.crew)
        self.finder = personal.Finder(self.crew)
        self.crew.on_sent = self._sent
        self.live = live
        if live is None and self.gateway_origin and self.secret and self.transport is http_transport:
            self.live = LiveReplies(self.gateway_origin, self.crew.app_token, live_frames,
                                    on_reply=self.desk.briefing.offer)
            self.crew.live = self.live
        self.calls = Calls(self)
        self.page_lines = support.Quota()
        self.chips = ChipLog()
        self.stop_reason = "shutdown"
        self.expiring: asyncio.Task[None] | None = None


    def _sent(self, to: str, text: str) -> None:
        if to != self.finder.key:       # an old log on its way to be checked is not part of the call that runs now
            self.recorder.to_session(to, text)


def read_port(text: str) -> int:
    """0 when it is not a usable port."""
    port = int(text) if text.isascii() and text.isdigit() and len(text) <= 5 else 0
    return port if port <= 65535 else 0


def _make_link(name: str, setup: Any) -> Any:
    from .providers import make_link
    return make_link(name, setup)


def _make_call(**options: Any) -> Any:
    from .call import Call
    return Call(**options)


def _make_desk(crew: Any, settings: Any) -> Any:
    from .orchestrator import Orchestrator
    return Orchestrator(crew, settings)


async def _done(value: Any) -> Any:
    """The desk answers some calls at once and some later."""
    return await value if inspect.isawaitable(value) else value


SERVICES = web.AppKey("services", Services)


# Who may use a route

class Check(enum.Enum):
    OPEN = "open"          # anyone on this machine
    SIGNED = "signed"      # the dashboard's proxy
    OWNER = "owner"        # the proxy, for the signed-in owner
    TICKET = "ticket"      # the dashboard's page itself, with a ticket the owner was given


class Refused(Exception):
    def __init__(self, status: int, code: str, error: str = "", **more: Any) -> None:
        super().__init__(code)
        self.status = status
        self.body = {"code": code, **({"error": error} if error else {}), **more}


Handler = Callable[[web.Request], Awaitable[Any]]


@dataclass(frozen=True)
class Route:
    method: str
    path: str
    check: Check
    handler: Handler
    limit: int = MAX_BODY
    over_limit: int = 413


ROUTES: list[Route] = []
_RULES = web.AppKey("rules", dict)
# web.RequestKey is new in aiohttp 3.14, which warns about plain names. Kiro Crew may bring 3.13, which has only those.
_request_key: Callable[[str, type], Any] = getattr(web, "RequestKey", lambda name, _type: f"kiro_voice.{name}")
_BODY = _request_key("body", bytes)
_CLAIM = _request_key("claim", object)


def route(method: str, path: str, check: Check, **limits: int) -> Callable[[Handler], Handler]:
    if not isinstance(check, Check):
        raise TypeError(f"{method} {path} must say which check it has")

    def add(handler: Handler) -> Handler:
        ROUTES.append(Route(method, path, check, handler, **limits))
        return handler
    return add


async def _read_body(request: web.Request, rule: Route) -> bytes:
    too_large = Refused(rule.over_limit, "too_large")
    if (request.content_length or 0) > rule.limit:
        raise too_large
    body = bytearray()
    async for chunk in request.content.iter_any():
        body += chunk
        if len(body) > rule.limit:
            raise too_large
    return bytes(body)


async def _admit(request: web.Request, rule: Route) -> None:
    """Returns only when the request may go on."""
    gate = request.app[SERVICES].gate
    if rule.check is Check.OPEN:
        return
    if rule.check is Check.TICKET:
        problem = ("origin_not_allowed" if not gate.origin_ok(request.headers.get("Origin")) else
                   "ticket_invalid" if not gate.redeem_ticket(
                       gate.ticket_from(request.headers.get("Sec-WebSocket-Protocol"))) else "")
        if problem:
            log.warning("direct socket refused: %s", problem)
            raise Refused(403, problem)
        return
    body = await _read_body(request, rule)
    signed_parts = (request.headers, request.method, request.raw_path, body)
    if not gate.signed(*signed_parts):
        raise Refused(401, "proxy_signature_invalid")
    claim = gate.claim(*signed_parts)
    if rule.check is not Check.SIGNED and not (claim and claim.is_owner):
        raise Refused(403, "owner_session_required")
    request[_BODY], request[_CLAIM] = body, claim


@web.middleware
async def guard(request: web.Request, handler: Handler) -> web.StreamResponse:
    try:
        if missing := request.match_info.http_exception:
            raise Refused(missing.status, "method_not_allowed" if missing.status == 405 else "not_found")
        rule = request.app[_RULES].get(request.match_info.route)
        if rule is None:
            raise Refused(403, "route_without_check")
        await _admit(request, rule)
        answer = await handler(request)
        return answer if isinstance(answer, web.StreamResponse) else _json(answer)
    except Refused as no:
        return _json(no.body, no.status)
    except CrewError as exc:
        return _json({"code": exc.code or "gateway_error", "error": exc.brief()}, 502)
    except web.HTTPException:
        raise
    except Exception as exc:
        # Its text could repeat what was said, so only its kind and place are logged.
        log.error("%s %s failed: %s", request.method, request.match_info.route.resource.canonical, _where(exc))
        return _json({"code": "internal_error"}, 500)


def _json(body: Any, status: int = 200) -> web.Response:
    return web.json_response(body, status=status, headers={"Cache-Control": "no-store"})


def _where(exc: BaseException) -> str:
    trace = exc.__traceback__
    while trace and trace.tb_next:
        trace = trace.tb_next
    place = f" at {os.path.basename(trace.tb_frame.f_code.co_filename)}:{trace.tb_lineno}" if trace else ""
    return type(exc).__name__ + place


def _object(request: web.Request) -> dict[str, Any]:
    try:
        data = json.loads(request[_BODY])
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise Refused(400, "invalid_json")
    return data


def _string(data: dict[str, Any], name: str) -> str:
    value = data.get(name)
    return value if isinstance(value, str) else ""


def _stamp(data: dict[str, Any]) -> float | None:
    value = data.get("updated")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return value if math.isfinite(value) else None
    except OverflowError:
        return None


# One call at a time

@dataclass(eq=False)
class OpenCall:
    page: Any
    call: Any
    task: asyncio.Task[Any] | None
    gone: asyncio.Event = field(default_factory=asyncio.Event)


class Calls:
    """The newest call wins: a forgotten tab must not block a new one."""

    def __init__(self, services: Services) -> None:
        self._services = services
        self._lock = asyncio.Lock()
        self._jobs: set[asyncio.Task[None]] = set()
        self.open: OpenCall | None = None
        self.last: Any = None      # the running call, else the one before

    async def run(self, page: Any, messages: AsyncIterator[bytes | str]) -> None:
        """Serve one page until it leaves, hangs up or is replaced."""
        s = self._services
        try:
            call = s.make_call(page=page, settings=s.settings, crew=s.crew, make_link=s.make_link, desk=s.desk,
                               aws_account=s.aws_account, record=partial(s.recorder.begin, **support.started_as()))
        except Exception as exc:
            log.error("call: could not be made: %s", _where(exc))
            await page.close(FAILED)
            return
        mine = OpenCall(page, call, asyncio.current_task())
        code = NORMAL
        try:
            async with self._lock:
                await self._end_open("replaced", REPLACED)
                self.open, self.last = mine, call
            await page.opened()
            async for item in messages:
                await self._feed(call, item)
        except Exception as exc:
            log.error("call: failed: %s", _where(exc))
            code = FAILED
        finally:
            try:
                await call.close()
            except Exception as exc:
                log.error("call: could not close: %s", _where(exc))
            finally:
                if self.open is mine:
                    self.open = None
                mine.gone.set()
            await page.close(code)

    async def shut(self) -> None:
        async with self._lock:
            await self._end_open("stopped", GOING_AWAY)

    async def _end_open(self, reason: str, code: int) -> None:
        old = self.open
        if old is None:
            return
        stood = f"; its stream: {old.page.stood()}" if isinstance(old.page, Pipe) else ""
        log.info("call: ending the open one (%s)%s", reason, stood)

        async def end() -> None:
            try:
                await old.call.stop(reason)
            finally:
                await old.page.close(code)

        self._background(end())
        try:
            async with asyncio.timeout(REPLACE_WAIT):
                await old.gone.wait()
        except TimeoutError:
            log.warning("call: the old one did not end in time")
            if old.task:
                old.task.cancel()
        self.open = None

    async def _feed(self, call: Any, item: bytes | str) -> None:
        if isinstance(item, bytes):
            await call.audio(item)
            return
        try:
            message = json.loads(item)
        except (ValueError, RecursionError):
            return
        if not isinstance(message, dict):
            return
        if message.get("t") == "start":
            # Connecting takes seconds, and a "stop" must get through meanwhile.
            self._background(call.message(message))
            await asyncio.sleep(0)
        else:
            await call.message(message)

    def _background(self, work: Any) -> None:
        async def job() -> None:
            try:
                await work
            except Exception as exc:
                log.error("call: failed: %s", _where(exc))

        task = asyncio.create_task(job())
        self._jobs.add(task)
        task.add_done_callback(self._jobs.discard)


class SocketPage:
    """The page at the other end of the direct WebSocket. A lost connection is not an error."""

    def __init__(self, socket: web.WebSocketResponse) -> None:
        self._socket = socket

    async def opened(self) -> None:
        pass

    async def send_json(self, message: dict[str, Any]) -> None:
        with contextlib.suppress(OSError, RuntimeError):
            await self._socket.send_str(json.dumps(message))

    async def send_bytes(self, sound: bytes) -> None:
        with contextlib.suppress(OSError, RuntimeError):
            await self._socket.send_bytes(sound)

    async def close(self, code: int) -> None:
        with contextlib.suppress(OSError, RuntimeError):
            await self._socket.close(code=code)

    async def messages(self) -> AsyncIterator[bytes | str]:
        async for message in self._socket:
            if message.type in (web.WSMsgType.TEXT, web.WSMsgType.BINARY):
                yield message.data


class ChipLog:
    """One line when a session's chip changes; pages ask every few seconds."""

    LIMIT = 200

    def __init__(self) -> None:
        self._seen: OrderedDict[str, tuple[str, str]] = OrderedDict()

    def note(self, key: str, chip: dict[str, Any]) -> None:
        now = (str(chip.get("state")), str(chip.get("voice")))
        if self._seen.get(key, ("none", "idle")) != now:
            log.info("chip: session %r is %s, voice %s", key[-8:], *now)
        self._seen[key] = now
        self._seen.move_to_end(key)
        while len(self._seen) > self.LIMIT:
            self._seen.popitem(last=False)


# Routes: health, connection test, tickets

@route("GET", "/health", Check.OPEN)
async def health(_request: web.Request) -> dict[str, Any]:
    return {"status": "ok", "app": APP_NAME}


async def open_tls(host: str) -> None:
    _reader, writer = await asyncio.open_connection(host, 443, ssl=True)
    writer.close()
    with contextlib.suppress(OSError):
        await writer.wait_closed()


async def _tls(provider: str, host: str) -> dict[str, Any]:
    try:
        async with asyncio.timeout(TLS_TIMEOUT):
            await open_tls(host)
    except Exception as exc:
        return {"provider": provider, "host": host, "ok": False, "error": f"{type(exc).__name__}: {exc}"[:160]}
    return {"provider": provider, "host": host, "ok": True}


async def _exchange(crew: Any) -> dict[str, Any]:
    try:
        await crew.app_token(fresh=True)
    except CrewError as exc:
        return {"ok": False, "error": exc.brief()[:160]}
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__}
    return {"ok": True}


def _installed(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


@route("GET", "/api/diag", Check.SIGNED)
async def diag(request: web.Request) -> dict[str, Any]:
    s = request.app[SERVICES]
    claim: Claim | None = request[_CLAIM]
    *tls, exchange = await asyncio.gather(*(_tls(*vendor) for vendor in VENDOR_HOSTS.items()), _exchange(s.crew))
    mode = s.settings.keys_file_mode()
    return {
        "port": s.port,
        "principalKind": claim.kind if claim else "absent-or-invalid",
        "envPresent": {name: bool(os.environ.get(name)) for name in ENVIRONMENT},
        "imports": {name: _installed(name) for name in ("aiohttp", "websockets", "kiro_crew")},
        "tls": tls,
        "tokenExchange": exchange,
        "keysFileMode": None if mode is None else f"{mode:04o}",
    }


@route("POST", "/api/ws-ticket", Check.OWNER)
async def ws_ticket(request: web.Request) -> dict[str, Any]:
    s = request.app[SERVICES]
    ticket = s.gate.issue_ticket()
    if ticket is None:
        raise Refused(429, "too_many_tickets")
    return {"port": s.port, "ticket": ticket}


# Settings and keys

def _ready(settings: Any, provider: str) -> bool:
    return provider == "test" or settings.ready(provider)


def _view(settings: Any) -> dict[str, Any]:
    config = settings.get_config()
    return {"ready": _ready(settings, config["provider"]), "config": config, "keys": settings.public_view(),
            "minutesToday": round(settings.minutes_today(), 2), "voice": VoicePrints(settings.root).when()}


@route("GET", "/api/settings", Check.OWNER)
async def get_settings(request: web.Request) -> dict[str, Any]:
    return _view(request.app[SERVICES].settings)


@route("PUT", "/api/settings", Check.OWNER)
async def put_settings(request: web.Request) -> dict[str, Any]:
    s = request.app[SERVICES]
    settings = s.settings
    if _object(request).get("onlyMyVoice") is True and not VoicePrints(settings.root).when():
        raise Refused(400, "no_voice", "Teach it your voice first")
    try:
        settings.update_config(_object(request))
    except SettingsError as exc:
        raise Refused(400, "invalid_setting", str(exc)) from None
    s.recorder.settings_changed()
    if "debugDays" in _object(request):
        await asyncio.to_thread(s.recorder.expire)
    return _view(settings)


# The owner's voice, for "Answer only my voice"

@route("GET", "/api/voice", Check.OWNER)
async def get_voice(request: web.Request) -> dict[str, Any]:
    return {"voices": VoicePrints(request.app[SERVICES].settings.root).all()}


@route("PUT", "/api/voice", Check.OWNER)
async def put_voice(request: web.Request) -> dict[str, Any]:
    settings, data = request.app[SERVICES].settings, _object(request)
    try:
        VoicePrints(settings.root).save(data.get("kind"), data.get("model"), data.get("print"))
    except ValueError as exc:
        raise Refused(400, "invalid_voice", str(exc)) from None
    settings.update_config({"onlyMyVoice": True})       # whoever teaches it wants it on
    return _view(settings)


@route("DELETE", "/api/voice", Check.OWNER)
async def delete_voice(request: web.Request) -> dict[str, Any]:
    settings = request.app[SERVICES].settings
    settings.update_config({"onlyMyVoice": False})
    VoicePrints(settings.root).forget()
    return _view(settings)


@route("PUT", "/api/settings/keys", Check.OWNER)
async def put_key(request: web.Request) -> dict[str, Any]:
    settings, data = request.app[SERVICES].settings, _object(request)
    try:
        settings.set_key(_string(data, "provider"), _string(data, "key"))
    except SettingsError as exc:
        raise Refused(400, "invalid_key", str(exc)) from None
    return _view(settings)


@route("DELETE", "/api/settings/keys/{provider}", Check.OWNER)
async def delete_key(request: web.Request) -> dict[str, Any]:
    settings = request.app[SERVICES].settings
    try:
        settings.delete_key(request.match_info["provider"])
    except SettingsError as exc:
        raise Refused(400, "invalid_provider", str(exc)) from None
    return _view(settings)


# AWS

async def _account(services: Services, data: dict[str, Any]) -> str:
    profile, region = _string(data, "profile"), _string(data, "region")
    if not profile or not region:
        raise Refused(400, "aws", "Choose an AWS profile and a region first")
    try:
        return await asyncio.to_thread(services.aws_account, profile, region)
    except aws.AwsError as exc:
        raise Refused(400, exc.code, str(exc)) from None


@route("GET", "/api/aws/profiles", Check.OWNER)
async def aws_profiles(request: web.Request) -> dict[str, Any]:
    return {"profiles": await asyncio.to_thread(request.app[SERVICES].aws_profiles), "regions": list(aws.REGIONS)}


@route("POST", "/api/aws/account", Check.OWNER)
async def aws_account(request: web.Request) -> dict[str, Any]:
    return {"account": await _account(request.app[SERVICES], _object(request))}


@route("POST", "/api/aws/confirm", Check.OWNER)
async def aws_confirm(request: web.Request) -> dict[str, Any]:
    s, data = request.app[SERVICES], _object(request)
    account = await _account(s, data)
    if account != data.get("account"):
        raise Refused(409, "aws_account_changed",
                      "This profile now belongs to another AWS account. Check the number and confirm again.",
                      account=account)
    try:
        s.settings.confirm_aws(data["profile"], data["region"], account)
    except SettingsError as exc:
        raise Refused(400, "invalid_setting", str(exc)) from None
    return _view(s.settings)


@route("POST", "/api/aws/check", Check.OWNER)
async def aws_check(request: web.Request) -> dict[str, Any]:
    s = request.app[SERVICES]
    config = s.settings.get_config()
    if not s.settings.ready("nova"):
        raise Refused(400, "aws_setup", "Choose an AWS profile and confirm its account first")
    if s.calls.open:
        return {"ok": True}
    account = await _account(s, {"profile": config["awsProfile"], "region": config["awsRegion"]})
    if account != config["awsAccount"]:
        raise Refused(400, "aws_account",
                      "This profile now belongs to another AWS account. Confirm the account in Settings.")
    from .providers.link import Setup
    from .providers.socket_link import why

    link = s.make_link("nova", Setup(
        instructions=lambda _tag: "This is a connection test. Wait and say nothing.", tools=[],
        language=config["language"], aws_profile=config["awsProfile"], aws_region=config["awsRegion"],
        patience=config["patience"]))
    try:
        async with asyncio.timeout(CHECK_TIMEOUT):
            await link.open()
    except Exception as exc:
        reason = outbound(str(exc) if isinstance(exc, aws.AwsError) else why(exc))
        code = getattr(exc, "code", None)
        raise Refused(400, code if isinstance(code, str) and code else aws.trouble(reason) or "nova",
                      reason) from None
    finally:
        with contextlib.suppress(Exception):
            async with asyncio.timeout(REPLACE_WAIT):
                await link.close()
    return {"ok": True}


# Tasks and what the desk knows

def _desk_answer(result: Any, status: Callable[[str], int]) -> dict[str, Any]:
    if isinstance(result, dict) and (result.get("error") or result.get("code")):
        code = str(result.get("code") or "refused")
        raise Refused(status(code), code, str(result.get("error") or ""))
    return result if isinstance(result, dict) else {"ok": True}


@route("GET", "/api/tasks", Check.OWNER)
async def tasks(request: web.Request) -> dict[str, Any]:
    return await _done(request.app[SERVICES].desk.fresh_view())


@route("GET", "/api/voices", Check.OWNER)
async def line_voices(request: web.Request) -> dict[str, Any]:
    return await _done(request.app[SERVICES].desk.voices_view())


@route("POST", "/api/tasks/seen", Check.OWNER)
async def task_seen(request: web.Request) -> dict[str, Any]:
    data = _object(request)
    result = await _done(request.app[SERVICES].desk.seen(_string(data, "task"), _stamp(data)))
    return _desk_answer(result, lambda _code: 409)


@route("POST", "/api/tasks/dismiss", Check.OWNER)
async def task_dismiss(request: web.Request) -> dict[str, Any]:
    data = _object(request)
    result = await _done(request.app[SERVICES].desk.dismiss(_string(data, "task"), _string(data, "session"), _stamp(data), data.get("back") is not True))
    return _desk_answer(result, lambda _code: 409)


@route("POST", "/api/tasks/reply", Check.OWNER)
async def task_reply(request: web.Request) -> dict[str, Any]:
    desk, data = request.app[SERVICES].desk, _object(request)
    text, stamp = _string(data, "text").strip()[:MAX_REPLY], _stamp(data)
    if not text:
        raise Refused(400, "empty", "There is nothing to send")
    if session := _string(data, "session"):
        result = await _done(desk.reply_session(session, text, stamp))
    else:
        result = await _done(desk.reply(_string(data, "task"), text, stamp))
    return _desk_answer(result, lambda code: 409 if code == "stale" else 400)


@route("POST", "/api/approvals", Check.OWNER)
async def approve(request: web.Request) -> dict[str, Any]:
    """The owner pressed Allow or Reject on the card of one request. There is no other way to answer one here."""
    services, data = request.app[SERVICES], _object(request)
    if data.get("answer") not in ("allow", "reject"):
        raise Refused(400, "invalid")
    result = await services.approvals.answer(_string(data, "session"), _string(data, "mark"), data["answer"] == "allow", _string(data, "press"))
    await _done(services.desk.look_again())
    return _desk_answer(result, lambda code: {"invalid": 400, "not_allowed": 403, "offline": 502, "failed": 502}.get(code, 409))


@route("POST", "/api/sessions/search", Check.OWNER)
async def search(request: web.Request) -> Any:
    return await _done(request.app[SERVICES].desk.search(_string(_object(request), "text")[:MAX_SEARCH]))


@route("DELETE", "/api/talk", Check.OWNER)
async def forget_talk(request: web.Request) -> dict[str, Any]:
    desk = request.app[SERVICES].desk
    await _done(desk.forget_talk())
    return await _done(desk.view())


def _briefing(services: Services) -> dict[str, Any]:
    return {**services.desk.briefing.view(), "receiving": bool(services.live and services.live.connected)}


@route("GET", "/api/briefing", Check.OWNER)
async def briefing(request: web.Request) -> dict[str, Any]:
    return _briefing(request.app[SERVICES])


@route("DELETE", "/api/briefing", Check.OWNER)
async def forget_briefing(request: web.Request) -> dict[str, Any]:
    s = request.app[SERVICES]
    await _done(s.desk.briefing.forget())
    return _briefing(s)


@route("GET", "/api/usage", Check.OWNER)
async def usage(request: web.Request) -> dict[str, Any]:
    settings = request.app[SERVICES].settings
    return {**settings.meter().summary(date.today()), "geminiTier": settings.get_config()["geminiTier"]}


# The chip, page events, the bug report

@route("GET", "/api/status", Check.SIGNED)
async def status(request: web.Request) -> dict[str, Any]:
    s = request.app[SERVICES]
    key = slot_key(request.query.get("session_key", ""))
    claim = request[_CLAIM]
    chip = _chip(s, key, bool(claim and claim.is_owner))
    s.chips.note(key, chip)
    return chip


def _for_others(chip: dict[str, Any]) -> dict[str, Any]:
    """What was said, and what went wrong with whose account, is for the owner only."""
    voice = chip["voice"]
    return {"state": chip["state"], "voice": voice, "detail": "error" if voice == "error" else chip["detail"],
            "tooltip": "Only the owner can see more."}


def _chip(services: Services, key: str, owner: bool) -> dict[str, Any]:
    ready = _ready(services.settings, services.settings.get_config()["provider"])
    call = services.calls.last
    if key and call is not None and call.focus == key:
        chip = call.chip()
        if ready or chip.get("voice") != "idle":
            return chip if owner else _for_others(chip)
    if not ready:
        return {"state": "warn", "detail": "no key", "voice": "nokey",
                "tooltip": "No API key is set. Click Talk to open the settings."}
    return {"state": "none", "detail": "", "voice": "idle",
            "tooltip": "Click Talk to start a voice conversation with this session."}


@route("POST", "/api/clientlog", Check.SIGNED, limit=support.PAGE_LINE_MAX_BODY, over_limit=400)
async def client_log(request: web.Request) -> Any:
    quota = request.app[SERVICES].page_lines
    if not quota.allow():
        return _json({"ok": False, "dropped": quota.dropped}, 429)
    log.info("%s", support.page_line(_object(request)))
    return {"ok": True}


@route("GET", "/api/diagnostics", Check.OWNER)
async def diagnostics(request: web.Request) -> dict[str, Any]:
    s = request.app[SERVICES]
    return await asyncio.to_thread(support.report, s.settings, s.scrubber)


# Personal details in what the owner wants to share

@route("GET", "/api/personal", Check.OWNER)
async def personal_state(request: web.Request) -> dict[str, Any]:
    return request.app[SERVICES].finder.view()


@route("POST", "/api/personal", Check.OWNER, limit=MAX_CALL_BODY)
async def find_personal(request: web.Request) -> dict[str, Any]:
    parts = _object(request).get("parts")
    if (not isinstance(parts, list) or not 0 < len(parts) <= personal.MAX_PARTS
            or not all(isinstance(p, str) and 0 < len(p) <= personal.MAX_PART for p in parts)):
        raise Refused(400, "invalid_parts", "This text cannot be checked.")
    return await request.app[SERVICES].finder.start(parts)


@route("DELETE", "/api/personal", Check.OWNER)
async def stop_personal(request: web.Request) -> dict[str, Any]:
    finder = request.app[SERVICES].finder
    await finder.stop()
    return finder.view()


# Debug mode: the logs of calls

async def _logs(recorder: Recorder) -> dict[str, Any]:
    return {"on": recorder.on, "days": recorder.days, "logs": await asyncio.to_thread(recorder.list)}


@route("GET", "/api/debug", Check.OWNER)
async def debug_logs(request: web.Request) -> dict[str, Any]:
    recorder = request.app[SERVICES].recorder
    return await _logs(recorder)


@route("DELETE", "/api/debug", Check.OWNER)
async def delete_debug_logs(request: web.Request) -> dict[str, Any]:
    recorder = request.app[SERVICES].recorder
    await asyncio.to_thread(recorder.delete_all)
    return await _logs(recorder)


@route("GET", "/api/debug/{log}", Check.OWNER)
async def debug_log(request: web.Request) -> dict[str, Any]:
    """The events from byte `start` on. With `share=1`, private details are taken out as in a bug report."""
    start = request.query.get("start", "")
    try:
        return await asyncio.to_thread(request.app[SERVICES].recorder.read, request.match_info["log"],
                                       int(start) if start.isascii() and start.isdigit() else 0,
                                       share=request.query.get("share") == "1")
    except (KeyError, FileNotFoundError):
        raise Refused(404, "no_log", "This log was deleted.") from None


@route("DELETE", "/api/debug/{log}", Check.OWNER)
async def delete_debug_log(request: web.Request) -> dict[str, Any]:
    try:
        await asyncio.to_thread(request.app[SERVICES].recorder.delete, request.match_info["log"])
    except KeyError:
        raise Refused(404, "no_log", "This log was deleted.") from None
    return {"ok": True}


# Calls

@route("GET", "/api/call/stream", Check.OWNER)
async def call_stream(request: web.Request) -> web.StreamResponse:
    response = web.StreamResponse(headers={
        "Content-Type": "text/event-stream", "Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})
    await response.prepare(request)
    pipe = Pipe(response)

    async def beat() -> None:
        while not pipe.ended:
            await asyncio.sleep(PIPE_BEAT)
            await pipe.beat()

    beating = asyncio.create_task(beat())
    try:
        await request.app[SERVICES].calls.run(pipe, pipe.messages())
    finally:
        beating.cancel()
        pipe.end()
    return response


@route("POST", "/api/call/up", Check.OWNER, limit=MAX_CALL_BODY)
async def call_up(request: web.Request) -> web.Response:
    body, current = request[_BODY], request.app[SERVICES].calls.open
    start = ID_LENGTH + 4
    if len(body) < start:
        raise Refused(400, "invalid_frames")
    pipe = current.page if current else None
    if not isinstance(pipe, Pipe) or pipe.ended or not hmac.compare_digest(body[:ID_LENGTH], pipe.id.encode()):
        raise Refused(409, "call_ended")
    try:
        frames = read_frames(body[start:])
    except ValueError:
        raise Refused(400, "invalid_frames") from None
    if not pipe.take(int.from_bytes(body[ID_LENGTH:start], "little"), frames):
        raise Refused(409, "out_of_order")
    return web.Response(status=204)


@route("GET", "/ws", Check.TICKET)
async def call_socket(request: web.Request) -> web.StreamResponse:
    socket = web.WebSocketResponse(protocols=(SUBPROTOCOL,), heartbeat=20.0, max_msg_size=MAX_CALL_BODY,
                                   timeout=REPLACE_WAIT, compress=False)
    await socket.prepare(request)
    page = SocketPage(socket)
    await request.app[SERVICES].calls.run(page, page.messages())
    return socket


# Towards the gateway

async def http_transport(method: str, url: str, *, headers: dict[str, str] | None = None,
                         params: dict[str, Any] | None = None, json: Any = None,
                         timeout: float = HTTP_TIMEOUT) -> tuple[int, Any]:
    try:
        async with (aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session,
                    session.request(method, url, headers=headers, params=params, json=json,
                                    allow_redirects=False) as answer):
            if answer.content_type == "text/event-stream":
                return answer.status, None
            return answer.status, _parsed(await answer.read())
    except (aiohttp.ClientError, OSError, ValueError) as exc:
        # The text of the exception can hold the address, and with it the token.
        problem = f"{method} {urlsplit(url).path[:60]}: {type(exc).__name__}"
    raise CrewError(problem, code="transport")


def _parsed(data: bytes) -> Any:
    try:
        return json.loads(data)
    except (ValueError, RecursionError):
        return None


@contextlib.asynccontextmanager
async def live_frames(url: str, token: str) -> AsyncIterator[AsyncIterator[str]]:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None)) as session:
        async with asyncio.timeout(10):
            socket = await session.ws_connect(url, params={"token": token}, heartbeat=30, max_msg_size=MAX_FRAME)

        async def texts() -> AsyncIterator[str]:
            async for message in socket:
                if message.type is aiohttp.WSMsgType.TEXT:
                    yield message.data

        try:
            yield texts()
        finally:
            await socket.close()


# The application

async def _expire(recorder: Recorder) -> None:
    while True:
        try:
            await asyncio.to_thread(recorder.expire)
        except Exception as exc:
            log.warning("debug log: old ones could not be looked for (%s)", type(exc).__name__)
        await asyncio.sleep(EXPIRE_EVERY)


async def _start(app: web.Application) -> None:
    s = app[SERVICES]
    log.info("lifecycle: started pid=%d %s", os.getpid(), support.started_as()["app"])
    await _done(s.desk.start())
    if s.live:
        s.live.start()
    s.expiring = asyncio.create_task(_expire(s.recorder))


async def _hang_up(app: web.Application) -> None:
    await app[SERVICES].calls.shut()


async def _stop(app: web.Application) -> None:
    s = app[SERVICES]
    if s.expiring:
        s.expiring.cancel()
    await s.finder.stop()
    try:
        if s.live:
            await s.live.close()
        await _done(s.desk.close())
    finally:
        log.info("lifecycle: stopped (%s)", s.stop_reason)


def make_app(services: Services) -> web.Application:
    app = web.Application(client_max_size=MAX_CALL_BODY, middlewares=[guard])
    app[SERVICES] = services
    app[_RULES] = {app.router.add_route(r.method, r.path, r.handler): r for r in ROUTES}
    app.on_startup.append(_start)
    app.on_shutdown.append(_hang_up)
    app.on_cleanup.append(_stop)
    return app
