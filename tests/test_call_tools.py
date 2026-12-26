import asyncio
import unittest

from backend.providers import link as links
from tests.call_fakes import PCM, CallCase, settle


class TalkCall(CallCase):
    async def ask(self, name="send_instruction", args=None, id_="c1"):
        await self.happen(links.Call(id_, name, args if args is not None else {"text": "run the tests"}))

    async def test_run_and_answer(self):
        await self.begin()
        await self.ask("get_status", {})
        self.assertEqual(self.page.of("tool"), [
            {"t": "tool", "name": "get_status", "id": "c1", "status": "start"},
            {"t": "tool", "name": "get_status", "id": "c1", "status": "done", "ok": True, "target": ""}])
        (id_, name, result, when_idle), = self.link.all("answer")
        self.assertEqual((id_, name, result["title"], when_idle), ("c1", "get_status", "Build", True))
        self.assertEqual(self.link.did[-1], ("quiet",))

    async def test_errors(self):
        await self.begin()
        with self.assertLogs("kiro-voice") as logs:
            await self.ask("get_status", {"session": "my secret words"})
        self.assertFalse(self.page.of("tool")[1]["ok"])
        self.assertIn("get_status: other_sessions_disabled", logs.output[-1])
        self.assertNotIn("secret", str(logs.output))

    async def test_quiet_waits_for_the_page_or_five_seconds(self):
        await self.begin()
        await self.happen(links.Sound(PCM))
        await self.ask("cancel_pending", {})
        await self.time.advance(4.9)
        self.assertNotIn(("quiet",), self.link.did)
        await self.time.advance(0.2)
        self.assertEqual(self.link.did.count(("quiet",)), 1)
        await self.ask("cancel_pending", {}, "c2")
        await self.say("playback", idle=True)
        await self.time.advance(6)
        self.assertEqual(self.link.did.count(("quiet",)), 2)

    async def test_confirm(self):
        await self.begin()
        await self.ask()
        waiting = self.page.of("pending")[0]
        self.assertNotIn(waiting["nonce"], str(self.link.did))
        await self.say("confirm", pendingId=waiting["pendingId"], nonce="wrong")
        self.assertEqual((self.errors, self.crew.chats), (["bad_nonce"], []))
        await self.say("confirm", pendingId=waiting["pendingId"], nonce=waiting["nonce"])
        self.assertEqual(self.crew.chats, [("s1", "run the tests")])
        self.assertEqual(self.call.chip()["voice"], "listening")
        await self.say("confirm", pendingId=waiting["pendingId"], nonce=waiting["nonce"])
        self.assertEqual((self.errors, len(self.crew.chats)), (["bad_nonce", "no_pending"], 1))

    async def test_reject_and_stop_take_the_message_back(self):
        await self.begin()
        await self.ask()
        await self.say("reject", pendingId=self.page.of("pending")[0]["pendingId"])
        self.assertEqual(len(self.page.of("pending_cleared")), 1)
        await self.say("reject", pendingId="x")
        self.assertEqual(self.errors, ["no_pending"])
        await self.ask(id_="c2")
        await self.say("stop")
        self.assertEqual(self.page.of("pending_cleared")[1]["reason"], "rejected")
        self.assertEqual(self.crew.chats, [])

    async def test_language_and_stop(self):
        await self.begin()
        await self.ask("set_language", {"bcp47": "pl-PL"})
        self.assertEqual(self.link.all("speak"), ["pl-PL"])
        self.assertEqual(self.link.all("answer")[0][2], {"ok": True, "method": "hint"})
        await self.ask("stop_listening", {}, "c2")
        self.assertEqual(self.page.of("closed"), [{"t": "closed", "reason": "model_requested"}])

    async def test_a_language_change_that_fails_ends_the_call(self):
        await self.begin()
        self.link.failing["speak"] = ConnectionError()
        await self.ask("set_language", {"bcp47": "pl-PL"})
        self.assertEqual(self.errors, ["dropped"])
        self.assertEqual(len(self.page.of("closed")), 1)


class DeskCall(CallCase):
    async def test_result_target_and_when_idle(self):
        await self.begin(desk=True)
        await self.happen(links.Call("c1", "start_task", {"a": 1}), links.Call("c2", "search", {}))
        self.assertEqual(self.desk.executed, [("start_task", {"a": 1}), ("search", {})])
        self.assertEqual([a[3] for a in self.link.all("answer")], [False, True])
        self.assertEqual(self.page.of("tool")[-1]["target"], "Build")

    async def test_a_tool_that_breaks(self):
        await self.begin(desk=True)
        self.desk.result = RuntimeError("what was said")
        with self.assertLogs("kiro-voice") as logs:
            await self.happen(links.Call("c1", "start_task", {}))
        self.assertNotIn("what was said", str(logs.output))
        self.assertEqual(self.link.all("answer")[0][2], {"error": "tool_failed"})
        self.assertTrue(self.call.active)

    async def test_an_error_text_is_not_logged(self):
        await self.begin(desk=True)
        self.desk.result = {"error": "no task about the merger"}
        with self.assertLogs("kiro-voice") as logs:
            await self.happen(links.Call("c1", "start_task", {}))
        self.assertNotIn("merger", str(logs.output))

    async def test_dropped(self):
        await self.begin(desk=True)
        self.desk.gate = asyncio.Event()
        await self.happen(links.Call("c1", "start_task", {}))
        await self.happen(links.Dropped(["c1", "other"]))
        self.desk.gate.set()
        await settle()
        self.assertEqual(self.link.all("answer"), [])
        self.assertEqual([(m["status"], m.get("ok")) for m in self.page.of("tool")], [("start", None), ("done", False)])

    async def test_the_call_itself_changes_language_and_stops(self):
        await self.begin(desk=True)
        await self.happen(links.Call("c1", "set_language", {"bcp47": "fr-FR"}))
        self.assertEqual((self.link.all("speak"), self.desk.executed), (["fr-FR"], []))
        await self.happen(links.Call("c2", "stop_listening", {}))
        self.assertEqual(self.page.of("closed")[0]["reason"], "model_requested")

    async def test_an_answer_that_cannot_be_sent_ends_the_call(self):
        await self.begin(desk=True)
        self.link.failing["answer"] = ConnectionError()
        await self.happen(links.Call("c1", "start_task", {}))
        self.assertEqual(self.errors, ["dropped"])


if __name__ == "__main__":
    unittest.main()
