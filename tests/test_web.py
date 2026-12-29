import asyncio
import json
import logging
import os
import re
import struct
import tempfile
import unittest
from datetime import date
from types import SimpleNamespace
from unittest import mock

from aiohttp import WSServerHandshakeError, web
from aiohttp.test_utils import TestClient, TestServer

from backend import web as app_web
from backend.aws import REGIONS, AwsError
from backend.crew import CrewError
from backend.gate import Gate
from backend.settings import Settings
from backend.web import ROUTES, Calls, Check, Services, live_frames, make_app, route
from tests.signer import signed_headers

SECRET = "test-proxy-secret"
ORIGIN = "http://127.0.0.1:7777"
PAGE = "http://localhost:7777"
KEY = "AIzaTESTTESTTESTTESTTESTTEST1234"
SIGNED_ONLY = {("GET", "/api/diag"), ("GET", "/api/status"), ("POST", "/api/clientlog")}
NOT_SIGNED = {("GET", "/health"), ("GET", "/ws")}


class FakeCall:
    """Counts how many run at the same time."""
    running = 0
    most = 0
    made: list = []
    hang = False

    def __init__(self, **options):
        self.options, self.page = options, options["page"]
        self.focus, self.log = "", []
        self.state = {"state": "none", "detail": "", "tooltip": "", "voice": "idle"}
        self.ended = False
        FakeCall.made.append(self)
        self.connecting = asyncio.Event()

    async def message(self, message):
        self.log.append(message)
        if message["t"] == "start":
            FakeCall.running += 1
            FakeCall.most = max(FakeCall.most, FakeCall.running)
            self.started = True
            await self.page.send_json({"t": "state", "state": "listening"})
            await self.page.send_bytes(b"\x01\x02")
            await self.connecting.wait()
        if message["t"] == "boom":
            raise RuntimeError("secret words")

    async def audio(self, pcm):
        self.log.append(pcm)

    async def stop(self, reason):
        if FakeCall.hang:
            await asyncio.Event().wait()
        if self.ended:
            return
        self.ended = True
        self.log.append(("stop", reason))
        if getattr(self, "started", False):
            FakeCall.running -= 1
        self.connecting.set()
        await self.page.send_json({"t": "closed", "reason": reason})

    async def close(self):
        self.log.append("close")
        if not FakeCall.hang:
            await self.stop("page_closed")

    def chip(self):
        return self.state


class FakeDesk:
    def __init__(self):
        self.asked = []
        self.answer = {"ok": True}
        self.briefing = SimpleNamespace(view=lambda: {"items": 2}, forget=lambda: self.asked.append("forget"),
                                        offer=lambda key, text: None)

    async def start(self):
        self.asked.append("start")

    async def close(self):
        self.asked.append("closed")

    async def fresh_view(self):
        return {"tasks": ["fresh"]}

    async def look_again(self):
        self.asked.append("look_again")

    async def voices_view(self):
        return {"bots": [], "sessions": []}

    def view(self):
        return {"tasks": []}

    async def seen(self, *args):
        self.asked.append(("seen", *args))
        return self.answer

    async def dismiss(self, *args):
        self.asked.append(("dismiss", *args))
        return self.answer

    async def reply(self, *args):
        self.asked.append(("reply", *args))
        return self.answer

    async def reply_session(self, *args):
        self.asked.append(("reply_session", *args))
        return self.answer

    async def search(self, text):
        self.asked.append(("search", text))
        return {"sessions": []}

    def forget_talk(self):
        self.asked.append("forget_talk")


class FakeCrew:
    live = None
    error = None

    async def app_token(self, fresh=False):
        if self.error:
            raise self.error
        return "app-token"


async def no_transport(*_args, **_options):
    raise AssertionError("no network in tests")


class WebCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        FakeCall.running = FakeCall.most = 0
        FakeCall.made, FakeCall.hang = [], False
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = Settings(folder.name)
        self.desk, self.crew = FakeDesk(), FakeCrew()
        self.accounts = {"work": "111122223333"}
        self.services = Services(
            settings=self.settings, secret=SECRET, gateway_origin=ORIGIN, port=4321, crew=self.crew, desk=self.desk,
            make_call=FakeCall, make_link=self.make_link, aws_account=self.account_of,
            aws_profiles=lambda: ["work"], transport=no_transport)
        self.links = []
        self.link_error = None
        self.app = make_app(self.services)
        self.prepare()
        self.client = TestClient(TestServer(self.app, host="127.0.0.1"))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    def prepare(self):
        pass

    def account_of(self, profile, region):
        if profile not in self.accounts:
            raise AwsError("The sign-in has expired", "aws_signin")
        return self.accounts[profile]

    def make_link(self, name, setup):
        case = self

        class Link:
            closed = False

            async def open(self):
                if case.link_error:
                    raise case.link_error

            async def close(self):
                self.closed = True

        link = Link()
        self.links.append((name, setup, link))
        return link

    async def ask(self, method, path, data=None, *, raw=None, headers=None, **signing):
        body = raw if raw is not None else b"" if data is None else json.dumps(data).encode()
        signed = signed_headers(SECRET, method, path, body, **signing) if headers is None else headers
        response = await self.client.request(method, path, data=body or None, headers=signed)
        text = await response.text()
        return response.status, json.loads(text) if text else None

    async def assert_code(self, status, code, method, path, data=None, **options):
        got, body = await self.ask(method, path, data, **options)
        self.assertEqual((got, body["code"]), (status, code))
        return body


def api_routes(app):
    """(method, path) of every route the router has, with something in place of path parameters."""
    return [(r.method, re.sub(r"\{\w+\}", "gemini", r.resource.canonical)) for r in app.router.routes()]


class DebugLogs(WebCase):
    async def test_list_read_share_and_delete(self):
        self.assertEqual(await self.ask("GET", "/api/debug"), (200, {"on": False, "days": 0, "logs": []}))
        await self.ask("PUT", "/api/settings", {"debugMode": True})
        log = self.services.recorder.begin(type="direct", name="Build")
        self.crew.on_sent("s1", "write to ann@example.com")
        status, body = await self.ask("GET", "/api/debug")
        self.assertEqual((status, body["on"], body["logs"][0]["id"], body["logs"][0]["live"]), (200, True, log.id, True))
        path = f"/api/debug/{log.id}"
        _, whole = await self.ask("GET", path)
        self.assertEqual((whole["events"][1]["text"], whole["live"]), ("write to ann@example.com", True))
        _, rest = await self.ask("GET", f"{path}?start={whole['next']}")
        self.assertEqual(rest["events"], [])
        _, shared = await self.ask("GET", f"{path}?start=0&share=1")
        self.assertEqual(shared["events"][1]["text"], "write to [email]")
        await self.ask("PUT", "/api/settings", {"debugMode": False})
        self.assertFalse((await self.ask("GET", path))[1]["live"])
        self.assertEqual(await self.ask("DELETE", path), (200, {"ok": True}))
        for method in ("GET", "DELETE"):
            await self.assert_code(404, "no_log", method, path)
        self.assertEqual(await self.ask("DELETE", "/api/debug"), (200, {"on": False, "days": 0, "logs": []}))

    async def test_a_shorter_time_counts_at_once(self):
        with mock.patch.object(self.services.recorder, "expire") as expire:
            await self.ask("PUT", "/api/settings", {"greeting": True})
            expire.assert_not_called()
            status, body = await self.ask("PUT", "/api/settings", {"debugDays": 7})
        expire.assert_called_once_with()
        self.assertEqual((status, body["config"]["debugDays"]), (200, 7))
        self.assertEqual((await self.ask("GET", "/api/debug"))[1]["days"], 7)
        await self.assert_code(400, "invalid_setting", "PUT", "/api/settings", {"debugDays": 366})

    async def test_old_logs_are_looked_for_while_the_app_runs(self):
        again = asyncio.Event()
        loop, looks = asyncio.get_running_loop(), []

        def expire():
            looks.append(1)
            if len(looks) == 1:
                raise OSError
            loop.call_soon_threadsafe(again.set)

        with mock.patch.object(app_web, "EXPIRE_EVERY", 0), self.assertLogs("kiro-voice", "WARNING"):
            job = asyncio.create_task(app_web._expire(SimpleNamespace(expire=expire)))
            await asyncio.wait_for(again.wait(), 5)
            job.cancel()


class PersonalDetails(WebCase):
    async def test_start_look_and_stop(self):
        self.assertEqual((await self.ask("GET", "/api/personal"))[1], {"id": 0, "state": "idle"})
        for bad in ({}, {"parts": []}, {"parts": [""]}, {"parts": [1]}, {"parts": ["x"] * 13}, {"parts": ["x" * 45_001]}):
            await self.assert_code(400, "invalid_parts", "POST", "/api/personal", bad)
        self.crew.create_session = mock.AsyncMock(side_effect=asyncio.Event().wait)
        status, body = await self.ask("POST", "/api/personal", {"parts": ["You: hello"]})
        self.assertEqual((status, body["id"], body["state"]), (200, 1, "working"))
        self.assertEqual((await self.ask("DELETE", "/api/personal"))[1], {"id": 1, "state": "idle"})

    async def test_the_text_to_check_does_not_go_into_the_log_of_a_running_call(self):
        self.services.recorder.to_session = mock.Mock()
        self.services.finder.key = "check"
        self.crew.on_sent("check", "an old log")
        self.crew.on_sent("s1", "please build")
        self.services.recorder.to_session.assert_called_once_with("s1", "please build")


class Admission(WebCase):
    def prepare(self):
        async def forgotten(_request):
            return {"open": True}
        self.api = [r for r in api_routes(self.app) if r not in NOT_SIGNED]
        self.app.router.add_get("/api/forgotten", forgotten)
        self.app.router.add_get("/forgotten", forgotten)

    async def test_the_table_is_complete(self):
        self.assertEqual({(r.method, r.path) for r in ROUTES if r.check is Check.SIGNED}, SIGNED_ONLY)
        self.assertEqual({(r.method, r.path) for r in ROUTES if r.check is Check.OPEN}, {("GET", "/health")})
        self.assertEqual({(r.method, r.path) for r in ROUTES if r.check is Check.TICKET}, {("GET", "/ws")})
        self.assertEqual(len(self.api), 36)
        self.assertTrue(all(path.startswith("/api/") for _, path in self.api))

    async def test_no_signature(self):
        for method, path in self.api:
            with self.subTest(route=(method, path)):
                await self.assert_code(401, "proxy_signature_invalid", method, path, headers={})

    async def test_wrong_signature(self):
        for method, path in self.api:
            others = {
                "secret": signed_headers("other", method, path), "path": signed_headers(SECRET, method, path + "x"),
                "query": signed_headers(SECRET, method, path + "?a=1"), "method": signed_headers(SECRET, "PATCH", path),
                "body": signed_headers(SECRET, method, path, b"{}"), "old": signed_headers(SECRET, method, path, now=1000)}
            for what, headers in others.items():
                with self.subTest(route=(method, path), wrong=what):
                    await self.assert_code(401, "proxy_signature_invalid", method, path, headers=headers)

    async def test_replayed_signature(self):
        for method, path in self.api:
            with self.subTest(route=(method, path)):
                headers = signed_headers(SECRET, method, path)
                self.assertTrue(self.services.gate.signed(headers, method, path, b""))
                await self.assert_code(401, "proxy_signature_invalid", method, path, headers=headers)

    async def test_owner_is_needed(self):
        owner_routes = [r for r in self.api if r not in SIGNED_ONLY]
        for method, path in owner_routes:
            good = signed_headers(SECRET, method, path)
            used = signed_headers(SECRET, method, path, request_id="ab" * 16)
            self.services.gate.claim(used, method, path, b"")
            claims = {
                "missing": None, "broken": "x.y", "other secret": signed_headers("other", method, path),
                "other path": signed_headers(SECRET, method, "/api/other"), "used": used,
                **{kind: signed_headers(SECRET, method, path, kind=kind) for kind in ("app-token", "agent-tool", "none")}}
            for what, claim in claims.items():
                with self.subTest(route=(method, path), claim=what):
                    headers = signed_headers(SECRET, method, path)
                    headers.pop("X-KiroCrew-Principal")
                    if claim:
                        headers["X-KiroCrew-Principal"] = claim if isinstance(claim, str) else claim["X-KiroCrew-Principal"]
                    await self.assert_code(403, "owner_session_required", method, path, headers=headers)
            self.assertTrue(self.services.gate.signed(good, method, path, b""))
        self.assertEqual(self.desk.asked, ["start"])
        self.assertEqual(FakeCall.made, [])

    async def test_body_limit(self):
        for method, path in self.api:
            limit = {"/api/call/up": 512 * 1024, "/api/clientlog": 4096}.get(path, 64 * 1024)
            if (method, path) == ("POST", "/api/personal"):
                limit = 512 * 1024
            status = 400 if path == "/api/clientlog" else 413
            with self.subTest(route=(method, path)):
                await self.assert_code(status, "too_large", method, path, raw=b"x" * (limit + 1), headers={})

    async def test_body_limit_without_a_length(self):
        async def pieces():
            for _ in range(5):
                yield b"x" * 1024
        response = await self.client.post("/api/clientlog", data=pieces())
        self.assertEqual((response.status, (await response.json())["code"]), (400, "too_large"))

    async def test_a_body_at_the_limit_is_read(self):
        await self.assert_code(400, "invalid_json", "PUT", "/api/settings", raw=b"x" * 64 * 1024)

    async def test_a_route_without_a_check_is_closed(self):
        for path in ("/api/forgotten", "/forgotten"):
            await self.assert_code(403, "route_without_check", "GET", path)

    async def test_a_route_cannot_be_declared_without_a_check(self):
        with self.assertRaises(TypeError):
            route("GET", "/api/new")
        with self.assertRaises(TypeError):
            route("GET", "/api/new", None)

    async def test_unknown_paths(self):
        await self.assert_code(404, "not_found", "GET", "/api/nothing")
        await self.assert_code(405, "method_not_allowed", "POST", "/health")
        self.assertEqual((await self.client.head("/api/settings")).status, 405)

    async def test_health(self):
        self.assertEqual(await self.ask("GET", "/health", headers={}), (200, {"status": "ok", "app": "kiro-voice"}))

    async def test_bodies_must_be_objects(self):
        for method, path in (("PUT", "/api/settings"), ("PUT", "/api/settings/keys"), ("POST", "/api/aws/account"),
                             ("POST", "/api/aws/confirm"), ("POST", "/api/tasks/seen"), ("POST", "/api/tasks/reply"), ("POST", "/api/tasks/dismiss"),
                             ("POST", "/api/sessions/search"), ("POST", "/api/clientlog")):
            for raw in (b"", b"{", b"[]", b"1", b"null", b"\xff", b"[" * 60000 if path != "/api/clientlog" else b"["):
                with self.subTest(path=path, raw=raw[:9]):
                    await self.assert_code(400, "invalid_json", method, path, raw=raw)

    async def test_an_unexpected_error_tells_and_logs_no_text(self):
        async def broken():
            raise RuntimeError("what the owner said")
        self.desk.fresh_view = broken
        with self.assertLogs("kiro-voice", "ERROR") as logs:
            self.assertEqual(await self.ask("GET", "/api/tasks"), (500, {"code": "internal_error"}))
        self.assertIn("RuntimeError", logs.output[0])
        self.assertNotIn("owner said", " ".join(logs.output))

    async def test_kiro_crew_away(self):
        async def away():
            raise CrewError("GET /x: no answer", code="transport")
        self.desk.fresh_view = away
        await self.assert_code(502, "transport", "GET", "/api/tasks")


class SettingsRoutes(WebCase):
    async def test_view_and_patch(self):
        status, view = await self.ask("GET", "/api/settings")
        self.assertEqual((status, set(view)), (200, {"ready", "config", "keys", "minutesToday", "voice"}))
        self.assertFalse(view["ready"])
        self.settings.add_seconds(100)
        status, view = await self.ask("PUT", "/api/settings", {"provider": "test"})
        self.assertEqual((view["ready"], view["config"]["provider"], view["minutesToday"]), (True, "test", 1.67))
        body = await self.assert_code(400, "invalid_setting", "PUT", "/api/settings", {"idleMinutes": 99})
        self.assertIn("idleMinutes", body["error"])
        await self.assert_code(400, "invalid_setting", "PUT", "/api/settings", {"awsAccount": "111122223333"})

    async def test_keys(self):
        await self.ask("PUT", "/api/settings", {"provider": "gemini"})
        status, view = await self.ask("PUT", "/api/settings/keys", {"provider": "gemini", "key": KEY})
        self.assertEqual((status, view["ready"], view["keys"]["gemini"]), (200, True, {"set": True, "last4": "1234"}))
        self.assertNotIn(KEY, json.dumps(view))
        for data in ({"provider": "gemini", "key": "short secret"}, {"provider": "other", "key": KEY}, {},
                     {"provider": ["gemini"], "key": 5}):
            body = await self.assert_code(400, "invalid_key", "PUT", "/api/settings/keys", data)
            self.assertNotIn(str(data.get("key", "?")), json.dumps(body))
        status, view = await self.ask("DELETE", "/api/settings/keys/gemini")
        self.assertEqual((status, view["ready"], view["keys"]["gemini"]["set"]), (200, False, False))
        await self.assert_code(400, "invalid_provider", "DELETE", "/api/settings/keys/other")

    async def test_tickets(self):
        status, body = await self.ask("POST", "/api/ws-ticket")
        self.assertEqual((status, body["port"]), (200, 4321))
        self.assertTrue(self.services.gate.redeem_ticket(body["ticket"]))
        while self.services.gate.issue_ticket():
            pass
        await self.assert_code(429, "too_many_tickets", "POST", "/api/ws-ticket")

    async def test_usage(self):
        status, body = await self.ask("GET", "/api/usage")
        self.assertEqual(body, {**self.settings.meter().summary(date.today()), "geminiTier": "free"})


class AwsRoutes(WebCase):
    WORK = {"profile": "work", "region": "us-east-1"}

    async def test_profiles_and_account(self):
        self.assertEqual(await self.ask("GET", "/api/aws/profiles"), (200, {"profiles": ["work"], "regions": list(REGIONS)}))
        self.assertEqual(await self.ask("POST", "/api/aws/account", self.WORK), (200, {"account": "111122223333"}))
        self.assertEqual(self.settings.get_config()["awsProfile"], "")
        body = await self.assert_code(400, "aws_signin", "POST", "/api/aws/account", {**self.WORK, "profile": "old"})
        self.assertIn("expired", body["error"])
        for data in ({}, {"profile": 1, "region": "us-east-1"}, {"profile": "work"}):
            await self.assert_code(400, "aws", "POST", "/api/aws/account", data)

    async def test_confirm(self):
        body = await self.assert_code(409, "aws_account_changed", "POST", "/api/aws/confirm",
                                      {**self.WORK, "account": "999999999999"})
        self.assertEqual(body["account"], "111122223333")
        self.assertTrue(body["error"])
        self.assertFalse(self.settings.ready("nova"))
        await self.assert_code(409, "aws_account_changed", "POST", "/api/aws/confirm", self.WORK)
        await self.assert_code(400, "aws_signin", "POST", "/api/aws/confirm", {**self.WORK, "profile": "old"})
        await self.assert_code(400, "invalid_setting", "POST", "/api/aws/confirm",
                               {"profile": "work", "region": "mars", "account": "111122223333"})
        status, view = await self.ask("POST", "/api/aws/confirm", {**self.WORK, "account": "111122223333"})
        self.assertEqual((status, view["ready"], view["config"]["awsAccount"]), (200, True, "111122223333"))

    async def test_check_needs_a_confirmed_account(self):
        await self.assert_code(400, "aws_setup", "POST", "/api/aws/check")
        self.assertEqual(self.links, [])

    async def test_check(self):
        self.settings.confirm_aws("work", "us-east-1", "111122223333")
        self.assertEqual(await self.ask("POST", "/api/aws/check"), (200, {"ok": True}))
        name, setup, link = self.links[0]
        self.assertEqual((name, setup.tools, setup.aws_profile, setup.aws_region), ("nova", [], "work", "us-east-1"))
        self.assertIn("nothing", setup.instructions("en-US"))
        self.assertTrue(link.closed)
        for error, code in ((AwsError("gone", "aws_signin"), "aws_signin"), (RuntimeError("AccessDenied"), "no_nova"),
                            (RuntimeError("odd"), "nova"), (RuntimeError("Bearer " + "x" * 30), "nova")):
            self.link_error = error
            body = await self.assert_code(400, code, "POST", "/api/aws/check")
            self.assertTrue(body["error"])
            self.assertNotIn("xxx", body["error"])
            self.assertTrue(self.links[-1][2].closed)

    async def test_check_of_a_profile_that_moved_to_another_account(self):
        self.settings.confirm_aws("work", "us-east-1", "999999999999")
        await self.assert_code(400, "aws_account", "POST", "/api/aws/check")
        self.assertEqual(self.links, [])

    async def test_check_gives_up(self):
        self.settings.confirm_aws("work", "us-east-1", "111122223333")

        class Never:
            async def open(self):
                await asyncio.Event().wait()

            async def close(self):
                pass
        self.services.make_link = lambda *_: Never()
        with mock.patch.object(app_web, "CHECK_TIMEOUT", 0.01):
            await self.assert_code(400, "offline", "POST", "/api/aws/check")

    async def test_check_during_a_call_does_not_connect(self):
        self.settings.confirm_aws("work", "us-east-1", "111122223333")
        self.services.calls.open = object()
        self.assertEqual(await self.ask("POST", "/api/aws/check"), (200, {"ok": True}))
        self.services.calls.open = None
        self.assertEqual(self.links, [])


class DeskRoutes(WebCase):
    async def test_reading(self):
        self.assertEqual(await self.ask("GET", "/api/tasks"), (200, {"tasks": ["fresh"]}))
        self.assertEqual(await self.ask("GET", "/api/voices"), (200, {"bots": [], "sessions": []}))
        self.assertEqual(await self.ask("DELETE", "/api/talk"), (200, {"tasks": []}))
        self.assertIn("forget_talk", self.desk.asked)
        self.assertEqual(await self.ask("GET", "/api/briefing"), (200, {"items": 2, "receiving": False}))
        self.services.live = SimpleNamespace(connected=True, close=self.desk.close)
        self.assertNotIn("forget", self.desk.asked)
        self.assertEqual(await self.ask("DELETE", "/api/briefing"), (200, {"items": 2, "receiving": True}))
        self.assertIn("forget", self.desk.asked)

    async def test_seen(self):
        for given, stamp in ((5.5, 5.5), (7, 7), (True, None), ("5", None), (None, None), (float("inf"), None),
                             (10**400, None)):
            self.assertEqual((await self.ask("POST", "/api/tasks/seen", {"task": "t1", "updated": given}))[0], 200)
            self.assertEqual(self.desk.asked[-1], ("seen", "t1", stamp))
        self.desk.answer = {"error": "It moved on", "code": "stale"}
        await self.assert_code(409, "stale", "POST", "/api/tasks/seen", {"task": "t1"})
        self.desk.answer = {"error": "no such task"}
        await self.assert_code(409, "refused", "POST", "/api/tasks/seen", {"task": "t1"})

    async def test_dismiss(self):
        await self.ask("POST", "/api/tasks/dismiss", {"task": "t1", "updated": 3})
        self.assertEqual(self.desk.asked[-1], ("dismiss", "t1", "", 3, True))
        await self.ask("POST", "/api/tasks/dismiss", {"session": "s1", "updated": 3, "back": True})
        self.assertEqual(self.desk.asked[-1], ("dismiss", "", "s1", 3, False))
        self.desk.answer = {"error": "changed", "code": "stale"}
        await self.assert_code(409, "stale", "POST", "/api/tasks/dismiss", {"task": "t1", "updated": 3})

    async def test_reply(self):
        for text in ("", "  \n", None, 5):
            await self.assert_code(400, "empty", "POST", "/api/tasks/reply", {"task": "t1", "text": text})
        self.assertEqual(self.desk.asked, ["start"])
        await self.ask("POST", "/api/tasks/reply", {"task": "t1", "text": "y" * 8001, "updated": 3})
        self.assertEqual(self.desk.asked[-1], ("reply", "t1", "y" * 8000, 3))
        await self.ask("POST", "/api/tasks/reply", {"session": "s1", "text": "yes"})
        self.assertEqual(self.desk.asked[-1], ("reply_session", "s1", "yes", None))
        self.desk.answer = {"error": "changed", "code": "stale"}
        body = await self.assert_code(409, "stale", "POST", "/api/tasks/reply", {"task": "t1", "text": "yes"})
        self.assertEqual(body["error"], "changed")
        self.desk.answer = {"error": "gone", "code": "unknown_task"}
        await self.assert_code(400, "unknown_task", "POST", "/api/tasks/reply", {"task": "t1", "text": "yes"})

    async def test_search(self):
        self.assertEqual(await self.ask("POST", "/api/sessions/search", {"text": "z" * 201}), (200, {"sessions": []}))
        self.assertEqual(self.desk.asked[-1], ("search", "z" * 200))


class Finding(WebCase):
    async def test_diag(self):
        opened = []

        async def tls(host):
            opened.append(host)
            if host == "api.x.ai":
                raise OSError("no route " + "x" * 300)
        self.settings.set_key("gemini", KEY)
        with mock.patch.object(app_web, "open_tls", tls), \
                mock.patch.dict(os.environ, {"PORT": "4321", "KIROCREW_PROXY_SECRET": SECRET}, clear=True):
            status, body = await self.ask("GET", "/api/diag")
            self.crew.error = CrewError("POST /token: HTTP 403", 403)
            _, other = await self.ask("GET", "/api/diag", kind="app-token")
            headers = signed_headers(SECRET, "GET", "/api/diag")
            headers["X-KiroCrew-Principal"] = "bad"
            _, third = await self.ask("GET", "/api/diag", headers=headers)
        self.assertEqual(status, 200)
        self.assertEqual(set(body), {"port", "principalKind", "envPresent", "imports", "tls", "tokenExchange", "keysFileMode"})
        self.assertEqual((body["port"], body["principalKind"], body["keysFileMode"]), (4321, "owner-session", "0600"))
        self.assertEqual(body["envPresent"], {
            "PORT": True, "KIROCREW_APP_NAME": False, "KIROCREW_HOME": False, "KIROCREW_GATEWAY_ORIGIN": False,
            "KIROCREW_GATEWAY_ORIGIN_PROOF": False, "KIROCREW_PROXY_SECRET": True})
        self.assertEqual(set(body["imports"]), {"aiohttp", "websockets", "kiro_crew"})
        self.assertTrue(body["imports"]["aiohttp"])
        results = {t["provider"]: t for t in body["tls"]}
        self.assertEqual(results["gemini"], {"provider": "gemini", "host": "generativelanguage.googleapis.com", "ok": True})
        self.assertEqual((results["grok"]["ok"], len(results["grok"]["error"])), (False, 160))
        self.assertIn("api.openai.com", opened)
        self.assertEqual(body["tokenExchange"], {"ok": True})
        self.assertEqual((other["principalKind"], other["tokenExchange"]["ok"]), ("app-token", False))
        self.assertIn("403", other["tokenExchange"]["error"])
        self.assertEqual(third["principalKind"], "absent-or-invalid")
        for answer in (body, other, third):
            self.assertNotIn(SECRET, json.dumps(answer))
            self.assertNotIn("app-token-value", json.dumps(answer))

    async def test_tls_timeout(self):
        async def never(_host):
            await asyncio.Event().wait()
        with mock.patch.object(app_web, "open_tls", never), mock.patch.object(app_web, "TLS_TIMEOUT", 0.01):
            _, body = await self.ask("GET", "/api/diag")
        self.assertEqual([t["ok"] for t in body["tls"]], [False] * 3)
        self.assertIn("TimeoutError", body["tls"][0]["error"])

    async def test_status(self):
        path = "/api/status?session_key=dashboard:project-alpha-12345678"
        _, chip = await self.ask("GET", path, kind="none")
        self.assertEqual((chip["state"], chip["detail"], chip["voice"]), ("warn", "no key", "nokey"))
        self.assertIn("settings", chip["tooltip"])
        call = FakeCall(page=None)
        call.focus = "project-alpha-12345678"
        self.services.calls.last = call
        self.assertEqual((await self.ask("GET", path))[1]["voice"], "nokey")
        call.state = {"state": "ok", "detail": "speaking", "tooltip": "t", "voice": "speaking"}
        self.assertEqual((await self.ask("GET", path))[1], call.state)
        self.settings.update_config({"provider": "test"})
        call.state = {"state": "none", "detail": "", "tooltip": "mine", "voice": "idle"}
        self.assertEqual((await self.ask("GET", path))[1], call.state)
        for other in ("/api/status", "/api/status?session_key=other"):
            _, chip = await self.ask("GET", other)
            self.assertEqual((chip["state"], chip["detail"], chip["voice"]), ("none", "", "idle"))
            self.assertNotEqual(chip["tooltip"], "mine")

    async def test_status_tells_others_nothing_that_was_said(self):
        call = FakeCall(page=None)
        call.focus = "project-alpha-12345678"
        self.services.calls.last = call
        self.settings.update_config({"provider": "test"})
        for voice, detail in (("listening", "listening"), ("error", "error: account 111122223333")):
            call.state = {"state": "ok", "detail": detail, "tooltip": "You: my secret words", "voice": voice}
            for kind in ("none", "app-token"):
                with self.subTest(voice=voice, kind=kind):
                    _, chip = await self.ask("GET", "/api/status?session_key=project-alpha-12345678", kind=kind)
                    self.assertEqual((chip["state"], chip["voice"], chip["detail"]), ("ok", voice, voice))
                    self.assertNotIn("secret", chip["tooltip"])

    async def test_status_logs_only_changes(self):
        path = "/api/status?session_key=project-alpha-12345678"
        with self.assertLogs("kiro-voice", "INFO") as logs:
            await self.ask("GET", path)
            await self.ask("GET", path)
            self.settings.update_config({"provider": "test"})
            await self.ask("GET", path)
            await self.ask("GET", path)
        self.assertEqual(len(logs.output), 2)
        self.assertIn("12345678", logs.output[0])
        self.assertNotIn("alpha", " ".join(logs.output))

    async def test_client_log(self):
        with self.assertLogs("kiro-voice", "INFO") as logs:
            result = await self.ask("POST", "/api/clientlog", {"event": "loaded\nforged", "other": "dropped"}, kind="none")
        self.assertEqual(result, (200, {"ok": True}))
        self.assertIn("event=loaded forged", logs.output[0])
        self.assertNotIn("dropped", logs.output[0])
        for _ in range(29):
            self.assertEqual((await self.ask("POST", "/api/clientlog", {}))[0], 200)
        self.assertEqual(await self.ask("POST", "/api/clientlog", {}), (429, {"ok": False, "dropped": 1}))
        self.assertEqual(await self.ask("POST", "/api/clientlog", {}), (429, {"ok": False, "dropped": 2}))

    async def test_client_log_at_its_size_limit(self):
        raw = json.dumps({"event": ""}).encode()
        raw = raw[:-2] + b"e" * (4096 - len(raw)) + raw[-2:]
        self.assertEqual((await self.ask("POST", "/api/clientlog", raw=raw))[0], 200)

    async def test_diagnostics(self):
        self.settings.set_key("gemini", KEY)
        headers = signed_headers(SECRET, "GET", "/api/diagnostics")
        response = await self.client.get("/api/diagnostics", headers=headers)
        body = await response.json()
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(set(body), {"text", "logPath", "logPathShort"})
        self.assertNotIn(KEY, body["text"])


class CallCase(WebCase):
    async def stream(self):
        path = "/api/call/stream"
        response = await self.client.get(path, headers=signed_headers(SECRET, "GET", path))
        self.addCleanup(response.close)
        self.assertEqual(response.status, 200)
        return response, (await self.event(response))["id"]

    async def event(self, response):
        while True:
            line = (await asyncio.wait_for(response.content.readuntil(b"\n\n"), 3)).rstrip(b"\n")
            if line.startswith(b"data: j"):
                return json.loads(line[7:])
            if line.startswith(b"data: a"):
                return line[7:]

    async def up(self, id, counter, *frames, tail=b""):
        body = id.encode() + struct.pack("<I", counter) + tail
        for kind, payload in frames:
            body += struct.pack("<BI", kind, len(payload)) + payload
        return await self.ask("POST", "/api/call/up", raw=body)

    async def socket(self, origin=PAGE, protocols=None):
        if protocols is None:
            protocols = ("kv.v1", "kv-ticket." + self.services.gate.issue_ticket())
        headers = {"Origin": origin} if origin else {}
        socket = await self.client.ws_connect("/ws", protocols=protocols, headers=headers)
        self.addAsyncCleanup(socket.close)
        return socket

    async def until(self, condition):
        for _ in range(300):
            if condition():
                return
            await asyncio.sleep(0.005)
        self.fail("it did not happen")


START = (1, b'{"t":"start"}')


class PipeCalls(CallCase):
    async def test_end_to_end(self):
        response, id = await self.stream()
        self.assertEqual(response.headers["Cache-Control"], "no-store, no-transform")
        self.assertEqual(response.headers["X-Accel-Buffering"], "no")
        self.assertEqual(response.content_type, "text/event-stream")
        self.assertEqual(await self.up(id, 1, START, (0, b"ab"), (1, b"not json"), (1, b"[1]"), (1, b'{"t":"ptt"}')),
                         (204, None))
        self.assertEqual((await self.event(response))["t"], "state")
        self.assertEqual(await self.event(response), b"AQI=")
        self.assertEqual((await self.up(id, 1, (0, b"again")))[0], 204)
        self.assertEqual(await self.up(id, 3), (409, {"code": "out_of_order"}))
        self.assertEqual((await self.up(id, 2, (2, b"")))[0], 204)
        self.assertEqual((await self.event(response))["reason"], "page_closed")
        self.assertEqual(await self.event(response), {"t": "_close", "code": 1000})
        self.assertEqual(await response.content.read(), b"")
        call, = FakeCall.made
        self.assertEqual(call.log, [{"t": "start"}, b"ab", {"t": "ptt"}, "close", ("stop", "page_closed")])
        self.assertEqual(await self.up(id, 3), (409, {"code": "call_ended"}))
        self.assertIsNone(self.services.calls.open)
        self.assertIs(self.services.calls.last, call)

    async def test_what_the_call_gets(self):
        await self.stream()
        options = FakeCall.made[0].options
        self.assertIs(options["settings"], self.settings)
        self.assertIs(options["crew"], self.crew)
        self.assertIs(options["desk"], self.desk)
        self.assertEqual((options["make_link"], options["aws_account"]), (self.make_link, self.account_of))

    async def test_up_refusals(self):
        self.assertEqual(await self.up("0" * 32, 1), (409, {"code": "call_ended"}))
        _, id = await self.stream()
        self.assertEqual(await self.up("0" * 32, 1), (409, {"code": "call_ended"}))
        self.assertEqual(await self.ask("POST", "/api/call/up", raw=b"x" * 35), (400, {"code": "invalid_frames"}))
        self.assertEqual(await self.up(id, 1, tail=b"\x09"), (400, {"code": "invalid_frames"}))
        self.assertEqual(await self.up(id, 1, (7, b"")), (400, {"code": "invalid_frames"}))
        self.assertEqual(await self.up(id, 2), (409, {"code": "out_of_order"}))
        self.assertEqual((await self.up(id, 1))[0], 204)

    async def test_up_does_not_reach_a_socket_call(self):
        await self.socket()
        await self.until(lambda: self.services.calls.open)
        self.assertEqual(await self.up("0" * 32, 1), (409, {"code": "call_ended"}))

    async def test_heartbeat_and_a_page_that_vanishes(self):
        with mock.patch.object(app_web, "PIPE_BEAT", 0.01):
            response, _ = await self.stream()
            self.assertEqual(await asyncio.wait_for(response.content.readuntil(b"\n\n"), 1), b": hb\n\n")
            response.close()
            await self.until(lambda: self.services.calls.open is None)
        self.assertIn("close", FakeCall.made[0].log)

    async def test_stop_gets_through_while_connecting(self):
        _, id = await self.stream()
        await self.up(id, 1, START, (1, b'{"t":"stop"}'))
        call = FakeCall.made[0]
        await self.until(lambda: {"t": "stop"} in call.log)
        self.assertFalse(call.connecting.is_set())

    async def test_a_failing_call_ends_with_its_page_told(self):
        response, id = await self.stream()
        with self.assertLogs("kiro-voice", "ERROR") as logs:
            await self.up(id, 1, (1, b'{"t":"boom"}'))
            self.assertEqual((await self.event(response))["t"], "closed")
            self.assertEqual(await self.event(response), {"t": "_close", "code": 1011})
        self.assertNotIn("secret words", " ".join(logs.output))
        self.assertIsNone(self.services.calls.open)

    async def test_a_call_that_cannot_be_made(self):
        def broken(**_options):
            raise RuntimeError
        self.services.make_call = broken
        path = "/api/call/stream"
        with self.assertLogs("kiro-voice", "ERROR"):
            response = await self.client.get(path, headers=signed_headers(SECRET, "GET", path))
            self.assertEqual(await self.event(response), {"t": "_close", "code": 1011})


class SocketCalls(CallCase):
    async def refused(self, code, **options):
        with self.assertRaises(WSServerHandshakeError) as caught:
            await self.socket(**options)
        self.assertEqual(caught.exception.status, 403)
        headers = {"Origin": options["origin"]} if options.get("origin") else {}
        if options.get("protocols"):
            headers["Sec-WebSocket-Protocol"] = ", ".join(options["protocols"])
        response = await self.client.get("/ws", headers=headers)
        self.assertEqual((response.status, await response.json()), (403, {"code": code}))
        self.assertEqual(FakeCall.made, [])

    async def test_origins(self):
        ticket = self.services.gate.issue_ticket()
        for origin in (None, "null", ORIGIN, "https://localhost:7777", "http://localhost:7778", "http://evil.example"):
            with self.subTest(origin=origin):
                with self.assertLogs("kiro-voice", "WARNING") as logs:
                    await self.refused("origin_not_allowed", origin=origin, protocols=("kv.v1", "kv-ticket." + ticket))
                self.assertIn("origin_not_allowed", logs.output[0])
                self.assertNotIn(ticket, logs.output[0])
        self.assertTrue(self.services.gate.redeem_ticket(ticket), "a wrong origin must not use up the ticket")

    async def test_tickets(self):
        used = self.services.gate.issue_ticket()
        self.services.gate.redeem_ticket(used)
        good = self.services.gate.issue_ticket()
        for protocols in ((), ("kv.v1",), ("kv.v1", "kv-ticket."), ("kv.v1", "kv-ticket.wrong"),
                          ("kv.v1", "kv-ticket." + used), ("kv-ticket." + good,)):
            with self.subTest(protocols=protocols):
                await self.refused("ticket_invalid", origin=PAGE, protocols=protocols)

    async def test_an_expired_ticket(self):
        now = [0.0]
        self.services.gate = Gate(SECRET, ORIGIN, clock=lambda: now[0])
        ticket = self.services.gate.issue_ticket()
        now[0] = 31.0
        await self.refused("ticket_invalid", origin=PAGE, protocols=("kv.v1", "kv-ticket." + ticket))

    async def test_a_signature_does_not_replace_the_ticket(self):
        await self.assert_code(403, "origin_not_allowed", "GET", "/ws")

    async def test_end_to_end_and_nothing_secret_logged(self):
        ticket = self.services.gate.issue_ticket()
        logger = logging.getLogger()
        logger.setLevel(logging.DEBUG)
        self.addCleanup(logger.setLevel, logging.WARNING)
        with self.assertLogs(level="DEBUG") as logs:
            logging.info("start")
            socket = await self.socket(protocols=("kv.v1", "kv-ticket." + ticket))
            self.assertEqual(socket.protocol, "kv.v1")
            await socket.send_str("not json")
            await socket.send_str("[1]")
            await socket.send_bytes(b"ab")
            await socket.send_json({"t": "start"})
            self.assertEqual((await socket.receive_json(timeout=2))["t"], "state")
            self.assertEqual(await socket.receive_bytes(timeout=2), b"\x01\x02")
            await socket.close()
            await self.until(lambda: self.services.calls.open is None)
        self.assertEqual(FakeCall.made[0].log, [b"ab", {"t": "start"}, "close", ("stop", "page_closed")])
        self.assertNotIn(ticket, "\n".join(logs.output))
        self.assertNotIn(PAGE, "\n".join(logs.output))
        await self.refused_again(ticket)

    async def refused_again(self, ticket):
        with self.assertRaises(WSServerHandshakeError):
            await self.socket(protocols=("kv.v1", "kv-ticket." + ticket))


class OneAtATime(CallCase):
    async def test_the_newest_wins(self):
        socket = await self.socket()
        await socket.send_json({"t": "start"})
        await self.until(lambda: FakeCall.running == 1)
        response, id = await self.stream()
        first, second = FakeCall.made
        self.assertIn(("stop", "replaced"), first.log)
        while (message := await socket.receive(timeout=2)).type not in (web.WSMsgType.CLOSE, web.WSMsgType.CLOSED):
            pass
        # The code from the server's own message: the client's close_code turns to 1006 when its answer finds the line gone.
        self.assertEqual((message.type, message.data), (web.WSMsgType.CLOSE, 4001))
        self.assertEqual((await self.up(id, 1, START))[0], 204)
        await self.until(lambda: FakeCall.running == 1)
        await self.stream()
        self.assertIn(("stop", "replaced"), second.log)
        while (event := await self.event(response)) != {"t": "_close", "code": 4001}:
            self.assertNotEqual(event, {"t": "_close", "code": 1000})
        self.assertEqual((await self.up(id, 2))[1], {"code": "call_ended"})
        self.assertEqual(FakeCall.most, 1)

    async def test_calls_that_arrive_together_never_both_run(self):
        class Page:
            def __init__(self):
                self.codes, self.left = [], asyncio.Event()

            async def opened(self):
                pass

            async def send_json(self, _message):
                await asyncio.sleep(0)

            send_bytes = send_json

            async def close(self, code):
                self.codes.append(code)
                self.left.set()

            async def messages(self):
                yield '{"t": "start"}'
                await self.left.wait()

        calls, pages = Calls(self.services), [Page() for _ in range(5)]
        runs = [asyncio.create_task(calls.run(page, page.messages())) for page in pages]
        await self.until(lambda: calls.open and calls.open.page is pages[-1] and FakeCall.running == 1)
        self.assertEqual(FakeCall.most, 1)
        self.assertEqual([page.codes[:1] for page in pages], [[4001]] * 4 + [[]])
        await calls.shut()
        await asyncio.gather(*runs)
        self.assertEqual((FakeCall.running, pages[-1].codes[0], calls.open), (0, 1001, None))

    async def test_an_old_call_that_hangs_does_not_block_a_new_one(self):
        with mock.patch.object(app_web, "REPLACE_WAIT", 0.02):
            await self.stream()
            FakeCall.hang = True
            with self.assertLogs("kiro-voice", "WARNING"):
                _, id = await self.stream()
            self.assertEqual((await self.up(id, 1))[0], 204)
            await self.until(lambda: "close" in FakeCall.made[0].log)
            FakeCall.hang = False


class Lifecycle(WebCase):
    async def test_start_and_stop(self):
        self.assertEqual(self.desk.asked, ["start"])
        self.services.stop_reason = "SIGTERM"
        with self.assertLogs("kiro-voice", "INFO") as logs:
            await self.client.close()
        self.assertEqual(self.desk.asked, ["start", "closed"])
        self.assertIn("SIGTERM", logs.output[-1])

    async def test_live_replies_only_with_the_real_transport(self):
        common = {"settings": self.settings, "desk": self.desk}
        self.assertIsNone(self.services.live)
        self.assertIsNone(Services(**common, secret="", gateway_origin=ORIGIN).live)
        self.assertIsNone(Services(**common, secret=SECRET, gateway_origin="").live)
        real = Services(**common, secret=SECRET, gateway_origin=ORIGIN)
        self.assertIsNotNone(real.live)
        self.assertIs(real.crew.live, real.live)

    async def test_environment(self):
        env = {"KIROCREW_PROXY_SECRET": "s", "KIROCREW_GATEWAY_ORIGIN": ORIGIN, "PORT": "8123"}
        with mock.patch.dict(os.environ, env):
            made = Services(settings=self.settings, desk=self.desk)
        self.assertEqual((made.secret, made.gateway_origin, made.port), ("s", ORIGIN, 8123))

    async def test_without_a_secret_nothing_is_signed(self):
        closed = Services(settings=self.settings, desk=self.desk, secret="", gateway_origin="", crew=self.crew)
        async with TestClient(TestServer(make_app(closed), host="127.0.0.1")) as client:
            response = await client.get("/api/settings", headers=signed_headers("", "GET", "/api/settings"))
            self.assertEqual(response.status, 401)


class Gateway(unittest.IsolatedAsyncioTestCase):
    """http_transport and live_frames against a small server on this machine."""

    async def asyncSetUp(self):
        self.seen = []

        async def answer(request):
            self.seen.append((request.method, dict(request.query), request.headers.get("X-A"), await request.text()))
            return web.json_response({"a": 1}, status=202)

        async def text(_request):
            return web.Response(text="not json")

        async def events(request):
            response = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
            await response.prepare(request)
            await asyncio.sleep(5)
            return response

        async def slow(_request):
            await asyncio.sleep(5)

        async def moved(_request):
            raise web.HTTPFound("/json")

        async def socket(request):
            self.seen.append(dict(request.query))
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            await ws.send_str("one")
            await ws.send_bytes(b"skipped")
            await ws.send_str("two")
            await ws.close()
            return ws

        app = web.Application()
        for path, handler in {"/json": answer, "/text": text, "/events": events, "/slow": slow, "/moved": moved,
                              "/api/ws": socket}.items():
            app.router.add_route("*", path, handler)
        self.server = TestServer(app, host="127.0.0.1")
        await self.server.start_server(shutdown_timeout=0.01)
        self.addAsyncCleanup(self.server.close)

    async def send(self, method, path, **options):
        return await app_web.http_transport(method, str(self.server.make_url(path)), **options)

    async def test_answers(self):
        self.assertEqual(await self.send("POST", "/json", headers={"X-A": "b"}, params={"q": "1"}, json={"x": 2}),
                         (202, {"a": 1}))
        self.assertEqual(self.seen, [("POST", {"q": "1"}, "b", '{"x": 2}')])
        self.assertEqual(await self.send("GET", "/text"), (200, None))
        self.assertEqual(await asyncio.wait_for(self.send("GET", "/events"), 2), (200, None))
        self.assertEqual((await self.send("GET", "/moved"))[0], 302)

    async def test_problems_name_no_token(self):
        for path, options, kind in (("/slow", {"timeout": 0.02}, "TimeoutError"),):
            with self.assertRaises(CrewError) as caught:
                await self.send("GET", path, params={"token": "sesame"}, **options)
            self.assertEqual(caught.exception.code, "transport")
            self.assertEqual(str(caught.exception), f"GET {path}: {kind}")
        url = str(self.server.make_url("/" + "p" * 80))
        await self.server.close()
        with self.assertRaises(CrewError) as caught:
            await app_web.http_transport("GET", url, params={"token": "sesame"})
        text = str(caught.exception)
        self.assertTrue(text.startswith("GET /" + "p" * 59 + ": Client"), text)
        self.assertNotIn("sesame", text)
        self.assertIsNone(caught.exception.__cause__)

    async def test_live_frames(self):
        async with live_frames(str(self.server.make_url("/api/ws")), "to ken&") as frames:
            self.assertEqual([frame async for frame in frames], ["one", "two"])
        self.assertEqual(self.seen, [{"token": "to ken&"}])


if __name__ == "__main__":
    unittest.main()
