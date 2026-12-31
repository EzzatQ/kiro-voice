"""Messages that wait for a busy session or Bot: read, cancelled, merged, and never lost without a word."""
import asyncio
import tempfile
import unittest

from backend.crew import CrewError
from backend.orchestrator import INSTRUCTION, ORCHESTRATOR_TOOLS, Orchestrator
from backend.queued import Waiting, pick, spoken
from backend.settings import Settings
from tests.test_crew import CrewCase

BOT, CHAT = "member-research.memory-1", "chat-1"


class BusyCrew:
    """A gateway that refuses, like Kiro Crew, to change the queue of a session this app did not start."""

    def __init__(self):
        self.rows, self.queues, self.sent, self.refuse, self.notes = {}, {}, [], None, []
        self.add(BOT, "Research", bot="Research", bot_agent="research")
        self.add(CHAT, "Login page")

    def add(self, key, title, **more):
        self.rows[key] = {"key": key, "title": title, "bot": "", "bot_agent": "", "running": False, "pending_approval": False, "needs_input": False, "queue_len": 0,
                          "still_working": False, "last_error": "", "last_role": "assistant", "total": 4, "last_message": "", "last_assistant": "",
                          "latest_reply": "", "last_ts": 0, **more}

    async def create_session(self, name, title, agent=""):
        self.add(name, title, total=0)
        self.queues[name] = []
        return name

    async def file_session(self, key, folder): ...

    async def send_chat(self, key, text):
        if self.refuse:
            raise self.refuse
        row = self.rows[key]
        if row["running"]:
            if key not in self.queues:
                raise AssertionError("this message could never be taken back")
            self.queues[key].append({"id": f"q{len(self.sent)}", "text": text})
            row["queue_len"] += 1
            self.sent.append((key, text))
            return {"queued": True}
        self.sent.append((key, text))
        row.update(running=True, total=row["total"] + 1)
        return {"queued": False}

    def answer(self, key, text, **more):
        row = self.rows[key]
        row.update(running=False, total=row["total"] + 1, last_assistant=text, last_message=text[:80], **more)

    async def get_slot(self, key, limit=3):
        if key not in self.rows:
            raise CrewError("gone", 404, "slot_not_visible")
        return dict(self.rows[key])

    async def read_summary(self, key):
        return {"enabled": False}

    async def read_own(self, key):
        return await self.get_slot(key)

    async def list_slots(self):
        return [dict(r) for r in self.rows.values()]

    async def list_bots(self):
        raise CrewError("closed", 403, "owner_only")

    async def read_queue(self, key):
        return [dict(m) for m in self.queues[key]]

    def _place(self, key, message_id):
        return next((i for i, m in enumerate(self.queues[key]) if m["id"] == message_id), None)

    async def cancel_queued(self, key, message_id):
        at = self._place(key, message_id)
        if at is None:
            return False
        del self.queues[key][at]
        self.rows[key]["queue_len"] -= 1
        return True

    async def edit_queued(self, key, message_id, text):
        at = self._place(key, message_id)
        if at is None:
            return False
        self.queues[key][at]["text"] = text
        return True

    async def notify(self, title, body):
        self.notes.append((title, body))


class Base(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.gw, self.now, self.news = folder.name, BusyCrew(), [1000.0], []
        self.o = self.desk()
        await self.o.attach(self.heard, self.pushed)
        await self.o.refresh_bots()

    def desk(self):
        return Orchestrator(self.gw, Settings(self.folder), clock=lambda: self.now[0], sleep=lambda _s: asyncio.sleep(0))

    async def heard(self, update):
        self.news.append((update.kind, update.text))

    async def pushed(self): ...

    async def do(self, tool, **args):
        return await self.o.execute(tool, args)

    async def send(self, to, *texts):
        return [await self.do("send_to_task", task_id=to, text=t) for t in texts]

    def sent(self, key):
        return [spoken(text) for k, text in self.gw.sent if k == key]


class ForABot(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.outs = await self.send("Research", "Compare three projectors", "Add their prices", "Also the noise level")

    async def test_a_message_to_a_busy_bot_waits_and_then_goes_out_in_turn(self):
        self.assertEqual([o["status"] for o in self.outs], ["started", "queued behind its current step", "queued behind its current step"])
        self.assertIn("Never say that it was added", self.outs[1]["say"])
        self.assertEqual(self.sent(BOT), ["Compare three projectors"])
        await self.o.poll()
        self.assertEqual(len(self.sent(BOT)), 1)
        self.gw.answer(BOT, "Here are three.")
        await self.o.poll()
        self.assertEqual((self.news, self.sent(BOT)[1:]), ([("done", "Here are three.")], ["Add their prices"]))
        self.gw.answer(BOT, "Prices added.")
        await self.o.poll()
        self.gw.answer(BOT, "Noise added.")
        await self.o.poll()
        self.assertEqual([t for _k, t in self.news], ["Here are three.", "Prices added.", "Noise added."])
        self.assertEqual(self.sent(BOT)[2:], ["Also the noise level"])
        self.assertEqual(self.o.ledger.tasks["t1"].status, "done")

    async def test_the_last_one_is_cancelled_and_never_goes_out(self):
        out = await self.do("cancel_queued", which="the last one")
        self.assertEqual((out["status"], out["still_waiting"]), ("cancelled", 1))
        self.assertIn("noise level", out["cancelled"])
        self.assertIn("still wait (1)", out["say"])
        for _ in range(3):
            self.gw.answer(BOT, "ok")
            await self.o.poll()
        self.assertEqual(self.sent(BOT), ["Compare three projectors", "Add their prices"])

    async def test_all_are_cancelled_and_the_running_answer_is_still_told(self):
        self.assertIn("Name each message", (await self.do("list_queued"))["say"])
        out = await self.do("cancel_queued", task_id="Research", which="all")
        self.assertEqual(out["still_waiting"], 0)
        self.assertIn("the work before it goes on", out["say"])
        self.gw.answer(BOT, "Here are three.")
        await self.o.poll()
        self.assertEqual((self.news, len(self.gw.sent)), ([("done", "Here are three.")], 1))

    async def test_merged_messages_go_out_as_one(self):
        out = await self.do("merge_queued")
        self.assertEqual((out["status"], out["merged"]), ("merged into one message", 2))
        self.assertEqual((await self.do("list_queued"))["waiting"], 1)
        self.gw.answer(BOT, "Here are three.")
        await self.o.poll()
        self.assertEqual(self.sent(BOT)[1:], ["Add their prices\n\nAlso the noise level"])

    async def test_an_unclear_wish_cancels_nothing(self):
        for which in ("", "the one about lunch"):
            out = await self.do("cancel_queued", which=which)
            self.assertIn("nothing was cancelled", out["error"])
            self.assertIn("Add their prices", out["messages"])
        self.assertEqual(len(self.o.ledger.outbox.of(BOT)), 2)

    async def test_while_put_through_no_name_is_needed_and_a_wrong_one_hits_nobody(self):
        await self.do("put_through", target="Login page")
        self.assertEqual((await self.do("cancel_queued"))["error"], "no message waits")
        self.assertIn("error", await self.do("cancel_queued", task_id="t99", which="all"))
        await self.do("put_through", target="Research")
        self.assertIn("noise", (await self.do("cancel_queued", which="last"))["cancelled"])

    async def test_a_question_is_answered_before_what_waits(self):
        self.gw.answer(BOT, "Which budget?", needs_input=True)
        await self.o.poll()
        self.assertEqual((self.news, len(self.sent(BOT))), ([("question", "Which budget?")], 1))
        await self.send("Research", "Up to 900 euros")
        self.assertEqual(self.sent(BOT)[1:], ["Up to 900 euros"])
        self.gw.answer(BOT, "Three under 900.", needs_input=False)
        await self.o.poll()
        self.assertEqual(self.sent(BOT)[2:], ["Add their prices"])

    async def test_hanging_up_changes_nothing(self):
        self.o.leave(self.heard, [])
        self.gw.answer(BOT, "Here are three.")
        await self.o.poll()
        self.assertEqual(self.sent(BOT)[1:], ["Add their prices"])

    async def test_a_restart_keeps_them_also_between_an_answer_and_the_next_message(self):
        self.o.ledger.tasks["t1"].status = "done"
        self.o.ledger.save()
        self.o = self.desk()
        self.assertEqual([spoken(m.text) for m in self.o.ledger.outbox.of(BOT)], ["Add their prices", "Also the noise level"])
        self.gw.answer(BOT, "Here are three.")
        await self.o.poll()
        self.assertEqual(self.sent(BOT)[1:], ["Add their prices"])

    async def test_what_can_not_go_out_is_told(self):
        self.now[0] += 4 * 3600
        await self.o.poll()
        self.assertEqual(self.news, [], "it is still busy")
        self.gw.answer(BOT, "Here are three.")
        await self.o.poll()
        self.assertEqual(self.news, [("failed", "It was busy for too long. 2 messages that waited for it were not sent.")])
        self.assertEqual((len(self.sent(BOT)), self.o.ledger.outbox.keys()), (1, []))

    async def test_a_refusal_and_a_closed_chat_are_told(self):
        self.gw.refuse = CrewError("no", 500)
        self.gw.answer(BOT, "Here are three.")
        await self.o.poll()
        self.assertEqual(self.news[-1], ("failed", "A message that waited could not be sent: no. A message that waited for it was not sent."))
        self.gw.refuse = None
        await self.asyncSetUp()
        del self.gw.rows[BOT]
        await self.o.poll()
        self.assertEqual(self.news[-1], ("failed", "The session was closed. 2 messages that waited for it were not sent."))

    async def test_stopping_drops_them_and_says_so(self):
        out = await self.do("stop_task", task_id="t1")
        self.assertIn("2 messages that waited", out["note"])
        self.gw.answer(BOT, "Here are three.")
        await self.o.poll()
        self.assertEqual(len(self.sent(BOT)), 1)


class ForAChatTheOwnerUses(Base):
    async def test_what_runs_there_is_not_taken_for_the_answer(self):
        self.gw.rows[CHAT]["running"] = True
        self.assertEqual((await self.send("Login page", "Make it orange"))[0]["status"], "queued behind its current step")
        self.gw.answer(CHAT, "Something the owner asked for in the dashboard.")
        await self.o.poll()
        self.assertEqual((self.news, self.sent(CHAT)), ([], ["Make it orange"]))
        self.gw.answer(CHAT, "It is orange.")
        await self.o.poll()
        self.assertEqual(self.news, [("done", "It is orange.")])

    async def test_a_cancelled_only_message_leaves_no_open_task(self):
        self.gw.rows[CHAT]["running"] = True
        await self.send("Login page", "Make it orange")
        self.assertNotIn("goes on", (await self.do("cancel_queued"))["say"])
        self.assertEqual(self.o.ledger.tasks["t1"].status, "stopped")
        self.gw.answer(CHAT, "Something else.")
        await self.o.poll()
        self.assertEqual((self.news, self.gw.sent), ([], []))

    async def test_also_when_that_chat_waits_for_an_approval(self):
        self.gw.rows[CHAT].update(running=True, pending_approval=True)
        for _ in range(2):      # the first one is held back: words are no approval
            out = await self.do("send_to_task", task_id="Login page", text="Keep the old drafts")
        self.assertEqual(out["status"], "queued behind its current step")
        await self.do("cancel_queued")
        self.assertEqual((self.o.ledger.tasks["t1"].status, self.gw.sent), ("stopped", []))

    async def test_what_was_typed_in_the_dashboard_is_named_as_out_of_reach(self):
        self.gw.rows[CHAT].update(running=True, queue_len=1)
        out = await self.do("cancel_queued", task_id="Login page", which="last")
        self.assertIn("may not change it", out["error"])


class ForASessionOfThisApp(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.do("start_task", title="Calculator", task="Build a calculator")
        self.key = self.o.ledger.tasks["t1"].target
        await self.send("t1", "Make it blue", "Add a memory button")

    async def test_cancel_in_kiro_crews_own_queue(self):
        self.assertEqual(self.o.ledger.outbox.keys(), [])
        self.assertIn("memory button", (await self.do("cancel_queued", which="last"))["cancelled"])
        self.assertEqual([spoken(m["text"]) for m in self.gw.queues[self.key]], ["Make it blue"])

    async def test_merge_there(self):
        await self.do("merge_queued")
        self.assertEqual([spoken(m["text"]) for m in self.gw.queues[self.key]], ["Make it blue\n\nAdd a memory button"])

    async def test_too_late_changes_nothing_and_is_said(self):
        waiting = await self.gw.read_queue(self.key)

        async def old(_key):
            return waiting
        self.gw.read_queue = old
        self.gw.queues[self.key].pop(0)
        self.assertIn("nothing was merged", (await self.do("merge_queued"))["error"])
        self.assertEqual([spoken(m["text"]) for m in self.gw.queues[self.key]], ["Add a memory button"])
        self.assertIn("too late", (await self.do("cancel_queued", which="first"))["error"])

    async def test_after_cancelling_all_the_running_answer_is_told(self):
        await self.do("cancel_queued", which="all")
        self.gw.answer(self.key, "The calculator works.")
        self.now[0] += 100
        await self.o.poll()
        self.assertEqual(self.news, [("done", "The calculator works.")])

    async def test_an_answer_that_was_told_is_not_told_again(self):
        self.gw.rows[self.key].update(running=False, last_assistant="Told before.")     # its helpers still hold the queue
        await self.do("cancel_queued", which="all")
        await self.o.poll()
        self.assertEqual((self.news, self.o.ledger.tasks["t1"].status), ([], "done"))

    async def test_two_queues_need_a_name(self):
        await self.send("Research", "Look it up", "And the price")
        self.assertIn("ask which one", (await self.do("cancel_queued", which="last"))["error"])
        self.assertIn("price", (await self.do("cancel_queued", task_id="Research", which="last"))["cancelled"])


class Words(unittest.TestCase):
    def test_which_message_is_meant(self):
        a, b, c = waiting = [Waiting("1", "Add the prices"), Waiting("2", "Make it blue"), Waiting("3", "Make it blue and round")]
        for which, meant in (("last", [c]), ("the first message", [a]), ("all of them", waiting), ("prices", [a]), ("the one about the prices", [a]),
                             ("blue", []), ("round", [c]), ("", []), ("green", []), ("the message", [])):
            with self.subTest(which):
                self.assertEqual(pick(waiting, which), meant)
        self.assertEqual(pick([a], ""), [a])

    def test_the_transcript_is_not_read_out(self):
        note = '\n\n(From a voice call. The owner\'s own words, as transcribed: "uh (make) it blue")'
        self.assertEqual(spoken(f"Make it blue{note}\n\nAnd round{note}"), "Make it blue\n\nAnd round")

    def test_the_voice_is_told_about_the_tools(self):
        names = {t["name"] for t in ORCHESTRATOR_TOOLS}
        for name in ("list_queued", "cancel_queued", "merge_queued"):
            self.assertIn(name, names)
            self.assertIn(name, INSTRUCTION)


class OnTheWire(CrewCase):
    async def test_read_leaves_out_what_is_no_message_of_the_owner(self):
        self.gateway.on("GET /api/chat/slots/k", (200, {"queue": [
            {"id": "a", "content": "one"}, {"id": "b", "content": "report", "meta": {"kind": "subagent_completion"}},
            {"id": "c", "content": "gone in", "meta": {"written": True}}, {"content": "no id"}, {"id": "d", "content": " "}, "x"]}))
        self.assertEqual(await self.crew.read_queue("dashboard:k"), [{"id": "a", "text": "one"}])

    async def test_cancel_and_edit(self):
        path = "/api/chat/slots/k/queue/a%2Fb"
        self.gateway.on(f"DELETE {path}", (200, {"ok": True}), (404, None), (409, None), (500, None))
        self.assertEqual([await self.crew.cancel_queued("k", "a/b") for _ in range(3)], [True, False, False])
        self.assertEqual((await self.fails(self.crew.cancel_queued("k", "a/b"))).status, 500)
        self.gateway.on(f"PATCH {path}", (200, {"ok": True}))
        self.assertTrue(await self.crew.edit_queued("k", "a/b", "both"))
        self.assertEqual(self.gateway.calls[-1]["json"], {"content": "both"})


if __name__ == "__main__":
    unittest.main()
