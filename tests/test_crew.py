import asyncio
import traceback
import unittest

from backend.crew import Crew, CrewError

BASE = "http://127.0.0.1:1"
TOKEN = "/api/apps/kiro-voice/token"


class Gateway:
    """A fake transport: answers by "METHOD path", in order when a list is given (the last one repeats)."""

    def __init__(self, **answers):
        self.answers = {f"POST {TOKEN}": (200, {"token": "tok", "expires_in": 100})}
        self.calls = []

    def on(self, what, *answers):
        self.answers[what] = list(answers)

    async def __call__(self, method, url, *, headers=None, params=None, json=None, timeout=None):
        path = url.removeprefix(BASE)
        self.calls.append({"what": f"{method} {path}", "headers": headers, "params": params, "json": json,
                           "timeout": timeout})
        await asyncio.sleep(0)
        answer = self.answers.get(f"{method} {path}", (404, None))
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def whats(self):
        return [c["what"] for c in self.calls if not c["what"].endswith("/token")]

    def tokens(self):
        return [c for c in self.calls if c["what"].endswith("/token")]


class CrewCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 1000.0
        self.gateway = Gateway()
        self.crew = Crew(base=BASE + "/", app_name="kiro-voice", secret="app-secret", transport=self.gateway,
                         clock=lambda: self.now)

    async def fails(self, awaitable) -> CrewError:
        with self.assertRaises(CrewError) as caught:
            await awaitable
        return caught.exception


class Errors(unittest.TestCase):
    def test_offline(self):
        for error in (CrewError("x", 502), CrewError("x", 503), CrewError("x", 504), CrewError("x", code="transport")):
            self.assertTrue(error.offline)
        self.assertFalse(CrewError("x", 500).offline)

    def test_brief(self):
        self.assertEqual(CrewError("no", 1, "bad").brief(), "no code=bad")
        self.assertEqual(CrewError("is bad", 1, "bad").brief(), "is bad")
        self.assertEqual(len(CrewError("n" * 400, 1, "bad").brief()), 200)
        self.assertTrue(CrewError("n" * 400, 1, "bad").brief().endswith(" code=bad"))


class Tokens(CrewCase):
    async def test_app_token_is_kept_until_20_s_before_its_end(self):
        self.assertEqual(await self.crew.app_token(), "tok")
        call = self.gateway.calls[0]
        self.assertEqual((call["headers"], call["json"]), ({"X-App-Secret": "app-secret"}, None))
        self.now += 79.9
        await self.crew.app_token()
        self.assertEqual(len(self.gateway.calls), 1)
        self.now += 0.1
        await self.crew.app_token()
        self.assertEqual(len(self.gateway.calls), 2)
        await self.crew.app_token(fresh=True)
        self.assertEqual(len(self.gateway.calls), 3)

    async def test_missing_or_short_life_is_300(self):
        for life in (None, 30, "90", True):
            self.gateway.on(f"POST {TOKEN}", (200, {"token": "t", "expires_in": life}))
            await self.crew.app_token(fresh=True)
            before = len(self.gateway.calls)
            self.now += 279
            await self.crew.app_token()
            self.assertEqual(len(self.gateway.calls), before)
            self.now += 1
            await self.crew.app_token()
            self.assertEqual(len(self.gateway.calls), before + 1)

    async def test_failed_exchange(self):
        self.gateway.on(f"POST {TOKEN}", (403, {"code": "app_off"}))
        error = await self.fails(self.crew.app_token())
        self.assertEqual((error.status, error.code), (403, "app_off"))
        error = await self.fails(self.crew.list_bots())
        self.assertEqual((error.status, error.code), (403, "no_crew_grant"))
        self.gateway.on(f"POST {TOKEN}", (200, {}))
        await self.fails(self.crew.app_token())
        await self.fails(self.crew.list_bots())

    async def test_one_retry_with_a_fresh_token(self):
        for status in (401, 403):
            self.gateway.calls.clear()
            self.gateway.on("GET /api/chat/slots", (status, None), (200, []))
            self.assertEqual(await self.crew.list_slots(), [])
            self.assertEqual(len(self.gateway.whats()), 2)
            self.gateway.calls.clear()
            self.gateway.on("GET /api/chat/slots", (status, None))
            self.assertEqual((await self.fails(self.crew.list_slots())).status, status)
            self.assertEqual((len(self.gateway.whats()), len(self.gateway.tokens())), (2, 1))

    async def test_crew_api_token(self):
        self.gateway.on(f"POST {TOKEN}", (200, {"access_token": "crew"}))
        self.gateway.on("GET /v1/crew/bots?limit=100", (401, None), (200, {"data": []}))
        await self.crew.list_bots()
        self.assertEqual(self.gateway.calls[0]["json"], {"audience": "crew-api"})
        self.assertEqual(self.gateway.calls[1]["headers"], {"Authorization": "Bearer crew"})
        self.assertIsNone(self.gateway.calls[1]["params"])
        self.assertEqual(len(self.gateway.tokens()), 2)
        self.now += 239
        await self.crew.list_bots()
        self.assertEqual(len(self.gateway.tokens()), 2)
        self.now += 1
        await self.crew.list_bots()
        self.assertEqual(len(self.gateway.tokens()), 3)
        self.gateway.calls.clear()
        self.gateway.on("GET /v1/crew/bots?limit=100", (403, {"error": {"code": "nope", "message": "private words"}}))
        error = await self.fails(self.crew.list_bots())
        self.assertEqual((len(self.gateway.whats()), error.code), (1, "nope"))
        self.assertNotIn("private", error.brief())


class Refusals(CrewCase):
    async def test_error_names_only_method_path_status_and_code(self):
        self.gateway.on("POST /api/chat", (400, {"code": "bad_slot", "error": "you said banana"}))
        error = await self.fails(self.crew.send_chat("k", "banana"))
        self.assertEqual((error.status, error.code), (400, "bad_slot"))
        for part in ("POST", "/api/chat", "400"):
            self.assertIn(part, str(error))
        for secret in ("banana", "tok", "ws=1", "app-secret"):
            self.assertNotIn(secret, error.brief())

    async def test_odd_code_is_dropped(self):
        for code in ("You said banana", "a" * 65, "ok\n", "", 5, None):
            self.gateway.on("POST /api/chat", (400, {"code": code}))
            self.assertEqual((await self.fails(self.crew.send_chat("k", "x"))).code, "")
        self.gateway.on("POST /api/chat", (400, {"code": "a" * 64}))
        self.assertEqual((await self.fails(self.crew.send_chat("k", "x"))).code, "a" * 64)

    async def test_transport_failure_never_shows_the_address(self):
        self.gateway.on("GET /api/chat/slots", OSError("http://h/?token=tok"))
        with self.assertRaises(CrewError) as caught:
            await self.crew.list_slots()
        self.assertTrue(caught.exception.offline)
        shown = "".join(traceback.format_exception(caught.exception))
        self.assertNotIn("token=tok", shown)
        self.assertIsNone(caught.exception.__context__)

    async def test_201_is_not_accepted_in_general(self):
        self.gateway.on("GET /api/chat/slots", (201, []))
        await self.fails(self.crew.list_slots())
        self.gateway.on("GET /api/chat/slots", (202, []))
        await self.crew.list_slots()

    async def test_keys_stay_one_path_segment(self):
        self.gateway.on("POST /api/chat/slots/a%2F..%2Fb%3Fc%23/stop", (200, None))
        self.gateway.on("GET /api/chat/slots/a%2F..%2Fb%3Fc%23", (200, {}))
        await self.crew.stop_session("a/../b?c#")
        for key in ("", ".", "..", "dashboard:.."):
            self.gateway.calls.clear()
            await self.fails(self.crew.stop_session(key))
            self.assertEqual(self.gateway.calls, [])

    def test_nothing_else_is_offered(self):
        public = {name for name in vars(Crew) if not name.startswith("_")}
        self.assertEqual(public, {"app_token", "list_slots", "get_slot", "send_chat", "create_session", "file_session",
                                  "read_own", "read_summary", "write_summary", "read_queue", "cancel_queued", "edit_queued", "stop_session", "search_memory", "list_bots", "ask_bot", "notify"})


class Sessions(CrewCase):
    def rows(self, *rows):
        self.gateway.on("GET /api/chat/slots", (200, {"slots": list(rows)}))

    async def test_list(self):
        self.rows({"key": "a"}, 5, {}, {"id": "b"})
        self.assertEqual([r["key"] for r in await self.crew.list_slots()], ["a", "b"])
        self.assertEqual(self.gateway.calls[-1]["params"], {"token": "tok"})
        self.gateway.on("GET /api/chat/slots", (200, None))
        self.assertEqual((await self.fails(self.crew.list_slots())).code, "bad_answer")

    async def test_get_slot_uses_the_list_only(self):
        self.rows({"slot": "dashboard:abc", "last_message": "hi"})
        for key in ("abc", "dashboard:abc"):
            detail = await self.crew.get_slot(key)
            self.assertEqual((detail["last_assistant"], detail["latest_reply"]), ("hi", ""))
        self.assertEqual(set(self.gateway.whats()), {"GET /api/chat/slots"})

    async def test_get_slot_not_visible(self):
        self.rows({"key": "abc"})
        error = await self.fails(self.crew.get_slot("secret-name-12345678"))
        self.assertEqual((error.status, error.code), (404, "slot_not_visible"))
        self.assertIn("12345678", str(error))
        self.assertNotIn("secret-name", str(error))
        await self.fails(self.crew.get_slot(""))

    async def test_get_slot_with_the_live_reply(self):
        class Live:
            text = "**All** done, and more."

            def latest(self, key):
                return self.text if key == "abc" else ""
        self.crew.live = Live()
        self.rows({"key": "abc", "last_message": "All done"}, {"key": "x", "last_message": "hi"})
        detail = await self.crew.get_slot("dashboard:abc")
        self.assertEqual((detail["last_assistant"], detail["latest_reply"]), (Live.text, Live.text))
        self.assertEqual((await self.crew.get_slot("x"))["latest_reply"], "")
        self.rows({"key": "abc", "last_message": "Something new"})
        self.assertEqual((await self.crew.get_slot("abc"))["last_assistant"], "Something new")

    async def test_send_chat(self):
        self.gateway.on("POST /api/chat", (202, {"queued": True}), (200, None))
        self.assertEqual(await self.crew.send_chat("dashboard:k", "do it"), {"queued": True})
        call = self.gateway.calls[-1]
        self.assertEqual((call["params"], call["json"]), ({"ws": "1", "token": "tok"}, {"slot": "k", "message": "do it"}))
        self.assertEqual(await self.crew.send_chat("k", "x"), {"queued": False})

    async def test_send_to_a_closed_bot(self):
        error = await self.fails(self.crew.send_chat("member-a.memory-b", "x"))
        self.assertEqual((error.status, error.code), (404, "bot_chat_closed"))
        self.assertIn("Apps", str(error))
        self.assertEqual((await self.fails(self.crew.send_chat("k", "x"))).code, "")

    async def test_create(self):
        for answer in ({"slot": "n"}, {"slot": {"key": "n"}}, {"slot": {"id": "n"}}, {"name": "n"}):
            self.gateway.on("POST /api/chat/slots", (200, answer))
            self.assertEqual(await self.crew.create_session("s", "t" * 90), "n")
        self.assertEqual(self.gateway.calls[-1]["json"], {"name": "s", "title": "t" * 80})
        await self.crew.create_session("s", "t", "coder")
        self.assertEqual(self.gateway.calls[-1]["json"]["agent"], "coder")
        self.gateway.on("POST /api/chat/slots", (200, {}))
        await self.fails(self.crew.create_session("s", "t"))

    async def folder(self, *folders):
        self.gateway.on("GET /api/chat/folders", (200, {"folders": list(folders)}))
        self.gateway.on("PATCH /api/chat/slots/k/folder", (200, None))
        await self.crew.file_session("k", " Voice ")
        return self.gateway.calls[-1]["json"]["folder_id"]

    async def test_folder_choice(self):
        ours, named = {"id": "o", "owner_app": "kiro-voice", "name": "X"}, {"id": "n", "name": "vOICE "}
        self.assertEqual(await self.folder(named, ours), "o")
        self.assertEqual(await self.folder({"id": "z", "name": "z"}, named), "n")
        self.gateway.on("POST /api/chat/folders", (201, {"folder": {"id": 7}}))
        self.assertEqual(await self.folder(), 7)
        self.gateway.on("POST /api/chat/folders", (200, {}))
        with self.assertRaises(CrewError):
            await self.folder()

    async def test_two_calls_make_one_folder(self):
        folders, gateway = [], self.gateway

        async def transport(method, url, **options):
            if url.endswith("/api/chat/folders"):
                listed = list(folders)
                await asyncio.sleep(0)
                if method == "POST":
                    folders.append({"id": f"f{len(folders)}", "name": options["json"]["name"]})
                    return 201, folders[-1]
                return 200, listed
            return (200, None) if method == "PATCH" else await gateway(method, url, **options)
        crew = Crew(base=BASE, app_name="kiro-voice", secret="s", transport=transport)
        await asyncio.gather(crew.file_session("a", "Voice"), crew.file_session("b", "Voice"))
        self.assertEqual(len(folders), 1)

    async def test_read_own(self):
        for activity, working in ((["automation"], False), (["turn"], True), ([{"kind": "tool"}], True),
                                  ([{"kind": "automation"}, 3, {}], False), ("turn", False), (None, False)):
            self.gateway.on("GET /api/chat/slots/k", (200, {"key": "k", "activity": activity, "needs_input": 1}))
            detail = await self.crew.read_own("k")
            self.assertEqual((detail["still_working"], detail["needs_input"]), (working, True))
        self.assertEqual(self.gateway.calls[-1]["params"], {"limit": "12", "token": "tok"})
        self.gateway.on("GET /api/chat/slots/k", (200, None))
        await self.fails(self.crew.read_own("k"))

    async def test_stop_empties_the_queue_first(self):
        self.gateway.on("GET /api/chat/slots/k", (200, {"queue": [{"id": "a/b"}, {"id": 2}, {"id": 3}, {}, "x"]}))
        self.gateway.on("DELETE /api/chat/slots/k/queue/a%2Fb", (200, None))
        self.gateway.on("DELETE /api/chat/slots/k/queue/3", (409, None))
        self.gateway.on("POST /api/chat/slots/k/stop", (200, None))
        await self.crew.stop_session("k")
        self.assertEqual(self.gateway.whats(), [
            "GET /api/chat/slots/k", "DELETE /api/chat/slots/k/queue/a%2Fb", "DELETE /api/chat/slots/k/queue/2",
            "DELETE /api/chat/slots/k/queue/3", "POST /api/chat/slots/k/stop"])


class Others(CrewCase):
    async def test_search_memory(self):
        self.gateway.on("GET /api/memory/episodic/search", (200, {"results": [
            {"text": "", "content": "c"}, {"summary": "s"}, {"text": 3}, 4]}))
        self.assertEqual(await self.crew.search_memory("q" * 600), ["c", "s"])
        self.assertEqual(self.gateway.calls[-1]["params"], {"q": "q" * 500, "limit": "5", "token": "tok"})

    async def test_list_bots(self):
        self.gateway.on("GET /v1/crew/bots?limit=100", (200, {"data": [
            {"id": "a", "name": "n" * 70, "description": "d" * 170, "status": "busy"}, {"id": 4}, {"id": "b"}]}))
        self.assertEqual(await self.crew.list_bots(), [
            {"id": "a", "name": "n" * 60, "description": "d" * 160, "busy": True},
            {"id": "b", "name": "b", "description": "", "busy": False}])

    async def test_ask_bot(self):
        self.gateway.on("POST /v1/responses", (200, {
            "status": "completed", "conversation": {"id": "c2"}, "output": [
                {"type": "reasoning", "content": [{"type": "output_text", "text": "no"}]},
                {"type": "message", "content": [{"type": "output_text", "text": "one"}, {"type": "x", "text": "no"},
                                                {"type": "output_text", "text": "two"}]}]}))
        self.assertEqual(await self.crew.ask_bot("a", "hi", "c1"),
                         {"status": "completed", "text": "one\ntwo", "conversation": "c2", "error": ""})
        call = self.gateway.calls[-1]
        self.assertEqual((call["json"], call["timeout"]), ({"model": "a", "input": "hi", "conversation": "c1"}, 1800))
        self.gateway.on("POST /v1/responses", (200, {"status": "failed", "error": {"code": "e" * 300}}))
        answer = await self.crew.ask_bot("a", "hi")
        self.assertEqual((answer["error"], answer["conversation"]), ("e" * 200, ""))
        self.assertNotIn("conversation", self.gateway.calls[-1]["json"])
        self.gateway.on("POST /v1/responses", (202, {}))
        await self.fails(self.crew.ask_bot("a", "hi"))

    async def test_notify(self):
        self.gateway.on("POST /api/notifications/push", (200, None))
        await self.crew.notify("t" * 200, "b" * 600)
        self.assertEqual(self.gateway.calls[-1]["json"], {"channel": "waiting", "title": "t" * 120, "body": "b" * 500,
                                                          "url": "/apps/kiro-voice"})
