"""Confirm before sending, in calls from the Kiro Voice page: nothing goes out without the owner's press, and what goes out is what was shown."""
import asyncio

from backend.confirming import MOST, NOT_BEGUN, NOT_SENT, RULE
from backend.crew import CrewError
from backend.drafts import TTL
from backend.orchestrator import Orchestrator
from backend.settings import Settings
from tests.call_fakes import CallCase, settle
from tests.test_orchestrator import Base
from tests.test_queued import BOT, CHAT, BusyCrew


class Waiting(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.crew = BusyCrew()
        self.crew.list_bots = self.bots
        self.settings = Settings(self.dir.name)
        self.settings.update_config({"confirmBeforeSending": True})
        self.waits = asyncio.Event()
        self.make()
        self.events, self.told = [], []
        await self.line()

    async def bots(self):
        return [{"id": "research", "name": "Research", "description": "Looks things up", "busy": False}]

    def make(self):
        async def sleep(_seconds):
            await self.waits.wait()
        self.o = Orchestrator(self.crew, self.settings, clock=lambda: self.now[0], sleep=sleep)
        self.addAsyncCleanup(self.o.close)

    async def line(self, goes_on=False):
        async def page(event):
            self.events.append(event)

        async def tell(text):
            self.told.append(text)

        async def news(_update): ...
        self.listener = news
        self.o.page_says, self.o.tell_voice = page, tell
        await self.o.attach(news, None, goes_on=goes_on)

    async def ask(self, text, to="Login page"):
        return await self.o.execute("send_to_task", {"task_id": to, "text": text})

    def of(self, kind):
        return [e for e in self.events if e["t"] == kind]

    @property
    def card(self):
        return self.of("pending")[-1]

    async def press(self, card=None):
        card = card or self.card
        return await self.o.confirm(card["pendingId"], card["nonce"])

    async def test_every_way_of_sending_waits_and_then_sends_what_was_shown(self):
        self.crew.add("b2", "Helper")
        ways = {"a session of the owner": ("send_to_task", {"task_id": "Login page", "text": "Use blue."}, "Login page", CHAT),
                "a Bot, by its name": ("send_to_task", {"task_id": "Research", "text": "Look it up."}, "Research", BOT),
                "a new session": ("start_task", {"title": "Trip plan", "task": "Plan a trip."}, "Trip plan", None)}
        for what, (tool, args, title, key) in ways.items():
            with self.subTest(what):
                before, tasks = list(self.crew.sent), len(self.o.ledger.tasks)
                self.o.last_words = "please do that"
                out = await self.o.execute(tool, args)
                self.assertEqual(out, NOT_SENT)
                self.assertEqual((self.crew.sent, len(self.o.ledger.tasks)), (before, tasks), "nothing is sent and no task is made")
                self.assertEqual((self.card["title"], self.card.get("newSession", False)), (title, key is None))
                self.assertNotIn(self.card["nonce"], str(out))
                self.o.last_words = "something else, said later"
                self.assertEqual(await self.press(), {"ok": True})
                sent, = self.crew.sent[len(before):]
                self.assertEqual(sent[1], self.card["text"])
                self.assertIn("please do that", sent[1])
                self.assertEqual(sent[0], key or sent[0])
                self.assertEqual(len(self.o.ledger.tasks), tasks + 1)
                self.assertIn(f"task t{tasks + 1}", self.told[-1])
                self.assertEqual(self.of("sent")[-1]["title"], title)

    async def test_more_work_for_a_task_and_for_a_bot_without_a_chat(self):
        self.settings.update_config({"confirmBeforeSending": False})
        out = await self.o.execute("start_task", {"title": "Trip", "task": "Plan it."})
        key = self.crew.sent[-1][0]
        self.settings.update_config({"confirmBeforeSending": True})
        self.assertEqual(await self.ask("Make it Lisbon.", out["task_id"]), NOT_SENT)
        self.assertEqual(len(self.crew.sent), 1)
        await self.press()
        self.assertEqual(self.crew.sent[-1], (key, "Make it Lisbon."))
        self.assertIn("still busy", self.told[-1], "the session works, so it waits there")

        asked = []

        async def ask_bot(bot, text, _conversation=""):
            asked.append((bot, text))
            return {"conversation": "c", "status": "completed", "text": "Done.", "error": ""}
        self.crew.ask_bot = ask_bot
        self.crew.rows.pop(BOT)
        await self.o.refresh_board()
        self.o._bots_at = -1e9
        await self.o.refresh_bots()
        self.o.bots = [{**b, "thread": ""} for b in self.o.bots]
        self.assertEqual(await self.o.execute("start_task", {"title": "Prices", "task": "Find prices.", "bot": "Research"}), NOT_SENT)
        await settle()
        self.assertEqual(asked, [])
        await self.press()
        await settle()
        self.assertEqual(asked, [("research", "Find prices.")])

    async def test_off_nothing_waits(self):
        self.settings.update_config({"confirmBeforeSending": False})
        self.assertEqual((await self.ask("Use blue."))["status"], "sent")
        self.assertEqual((self.events, len(self.crew.sent)), ([], 1))
        self.assertNotIn("drop_unsent", [t["name"] for t in self.o.tools])
        self.assertNotIn(RULE, self.o.instructions("en-US"))

    async def test_the_voice_knows_the_rule_and_cannot_press(self):
        names = [t["name"] for t in self.o.tools]
        self.assertIn("drop_unsent", names)
        self.assertIn(RULE, self.o.instructions("en-US"))
        await self.ask("Use blue.")
        for name in ("confirm", "reject", "send", "press"):
            self.assertEqual((await self.o.execute(name, {"pendingId": self.card["pendingId"]}))["error"], "unknown_tool")
        self.assertNotIn(self.card["nonce"], self.o.instructions("en-US"))
        self.assertIn("Login page: Use blue.", self.o.instructions("en-US"), "a renewed conversation knows what waits")
        self.assertEqual(self.crew.sent, [])

    async def test_a_waiting_message_does_not_count_as_sent(self):
        at = self.o.sent_at
        await self.ask("Use blue.")
        self.assertEqual(self.o.sent_at, at)
        await self.press()
        self.assertGreater(self.o.sent_at, at)

    async def test_a_wrong_code_a_second_press_and_a_late_one(self):
        await self.ask("Use blue.")
        card = self.card
        self.assertEqual((await self.o.confirm(card["pendingId"], "wrong"))["error"], "bad_nonce")
        self.assertEqual((await self.o.confirm("wrong", card["nonce"]))["error"], "bad_nonce")
        both = await asyncio.gather(self.press(card), self.press(card))
        self.assertEqual(sorted(x["ok"] for x in both), [False, True])
        self.assertEqual(len(self.crew.sent), 1)
        self.crew.answer(CHAT, "Done.")
        await self.ask("Now green.")
        self.now[0] += TTL
        self.assertEqual((await self.press())["error"], "expired")
        self.assertEqual(len(self.crew.sent), 1)
        self.assertIn("was not sent", self.told[-1])

    async def test_nobody_presses(self):
        await self.ask("Use blue.")
        self.now[0] += TTL
        self.waits.set()
        await settle()
        self.assertEqual(self.of("pending_cleared")[-1]["reason"], "expired")
        self.assertIn("dropped", self.told[-1])
        self.assertIsNone(self.o.pending)

    async def test_cancel(self):
        await self.ask("Use blue.")
        self.assertEqual(await self.o.reject(self.card["pendingId"]), {"ok": True})
        self.assertIn("was not sent", self.told[-1])
        self.assertEqual((self.crew.sent, self.o.pending, await self.press()), ([], None, {"ok": False, "error": "no_pending"}))

    async def test_new_words_take_the_place_of_the_old_and_the_same_ones_do_not_ask_twice(self):
        await self.ask("Use blue.")
        first = self.card
        self.assertEqual(await self.ask("use  blue."), NOT_SENT)
        self.assertEqual(len(self.of("pending")), 1)
        out = await self.ask("Use green.")
        self.assertIn("Use blue.", out["took_the_place_of"], "the voice is told, so that no request is lost without a word")
        self.assertEqual((await self.press(first))["error"], "bad_nonce")
        await self.press()
        self.assertEqual(self.crew.sent, [(CHAT, "Use green.")])

    async def test_several_one_after_the_other(self):
        await self.ask("Use blue.")
        await self.ask("Look it up.", "Research")
        await self.o.execute("start_task", {"title": "Trip plan", "task": "Plan a trip."})
        self.assertEqual(MOST, 3)
        self.assertEqual((self.card["title"], self.card["behind"]), ("Login page", 2))
        self.assertIn("error", await self.o.execute("start_task", {"title": "Taxes", "task": "Do them."}))
        self.assertEqual(len(self.o._drafts), 3)
        await self.press()
        self.assertEqual((self.card["title"], self.card["behind"]), ("Research", 1))
        await self.o.reject(self.card["pendingId"])
        self.assertEqual((self.card["title"], self.card.get("behind")), ("Trip plan", None))

    async def test_the_voice_can_drop_it(self):
        await self.ask("Use blue.")
        await self.ask("Look it up.", "Research")
        self.assertIn("error", await self.o.execute("drop_unsent", {"which": "Taxes"}))
        self.assertEqual((await self.o.execute("drop_unsent", {"which": "login page"}))["still_waiting"], 1)
        self.assertEqual((await self.o.execute("drop_unsent", {}))["dropped"], ["Research"])
        self.assertIn("error", await self.o.execute("drop_unsent", {}))
        self.assertEqual(self.crew.sent, [])

    async def test_what_the_owner_pressed_or_typed_on_a_card_goes_at_once(self):
        self.settings.update_config({"confirmBeforeSending": False})
        task = (await self.ask("Use blue."))["task_id"]
        self.settings.update_config({"confirmBeforeSending": True})
        self.crew.answer(CHAT, "Which blue?")
        self.assertNotIn("error", await self.o.reply(task, "Navy."))
        self.assertEqual((self.crew.sent[-1], self.of("pending")), ((CHAT, "Navy."), []))
        self.assertEqual(await self.ask("And bold."), NOT_SENT, "only that one")

    async def test_an_answer_never_reaches_the_next_question(self):
        self.settings.update_config({"confirmBeforeSending": False})
        task = self.o.ledger.tasks[(await self.ask("Use blue."))["task_id"]]
        self.settings.update_config({"confirmBeforeSending": True})
        task.status, task.news = "question", 1
        await self.ask("Yes.", task.id)
        task.news = 2
        self.assertFalse((await self.press())["ok"])
        self.assertEqual(len(self.crew.sent), 1)
        self.assertIn("did not go out", self.told[-1])
        self.assertIn("The question changed", self.of("error")[-1]["message"])

    async def test_kiro_crew_refuses(self):
        await self.ask("Use blue.")
        self.crew.refuse = CrewError("closed", 409, "x")
        self.assertEqual(await self.press(), {"ok": False, "error": "gateway_error"})
        self.assertIn("did not go out", self.told[-1])
        self.assertEqual((self.o.ledger.tasks, self.of("sent"), self.of("pending_cleared")[-1]["reason"]), ({}, [], "failed"))

    async def test_a_line_that_breaks_keeps_it_and_hanging_up_does_not(self):
        await self.ask("Use blue.")
        card = self.card
        self.o.leave(self.listener, [("owner", "blue")], broken=True)
        self.now[0] += 30
        await self.line(goes_on=True)
        self.assertEqual((self.card["pendingId"], self.card["ttl"], len(self.of("pending"))), (card["pendingId"], 90, 2))
        await self.press()
        self.assertEqual(len(self.crew.sent), 1)
        self.crew.answer(CHAT, "Done.")
        await self.ask("Use green.")
        self.o.leave(self.listener, [("owner", "green")])
        self.assertIsNone(self.o.pending)

    async def test_the_voice_hears_what_happened_while_the_line_was_broken(self):
        await self.ask("Use blue.")
        self.o.leave(self.listener, [("owner", "blue")], broken=True)
        self.now[0] += TTL
        self.waits.set()
        await settle()
        self.assertIn("waited two minutes", self.o.instructions("en-US"))
        await self.line(goes_on=True)
        self.assertNotIn("waited two minutes", self.o.instructions("en-US"))

    async def test_on_the_line_it_speaks_as_the_one_on_the_line(self):
        await self.o.execute("put_through", {"target": "Login page"})
        self.assertIn(RULE, self.o.instructions("en-US"))
        self.assertIn("drop_unsent", [t["name"] for t in self.o.tools])
        self.assertEqual(await self.o.execute("send_to_task", {"text": "Use blue."}), NOT_BEGUN)
        await self.press()
        self.assertIn("That is you", self.told[-1])
        self.assertEqual(self.crew.sent, [(CHAT, "Use blue.")])

    async def test_going_somewhere_and_stopping_need_no_press(self):
        for name, args in (("list_open", {}), ("read_session", {"name": "Login page"}), ("show_card", {"title": "x", "text": "y"}), ("put_through", {"target": "Research"})):
            self.assertNotIn("error", await self.o.execute(name, args))
        self.assertEqual(self.events, [])


class InACall(CallCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.begin(desk=True)

    async def test_the_press_goes_to_the_desk_and_the_call_moves_to_it(self):
        self.desk.pending = object()
        await self.desk.page_says({"t": "pending", "pendingId": "p"})
        self.assertEqual(self.page.of("chip")[-1]["state"], "confirm")
        self.desk.pending, self.desk.on = None, ("s1", "Login")
        await self.say("confirm", pendingId="p", nonce="n")
        await settle()
        self.assertEqual(self.desk.pressed, [("confirm", "p", "n")])
        self.assertEqual(self.call._news.topic, "s1")
        await self.say("reject", pendingId="q")
        self.assertEqual(self.desk.pressed[-1], ("reject", "q"))
        self.desk.press = {"ok": False, "error": "expired"}
        await self.say("confirm", pendingId="p", nonce="n")
        await settle()
        self.assertEqual(self.page.of("error")[-1]["code"], "expired")

    async def test_the_desk_knows_whether_somebody_hung_up(self):
        await self.call.stop("page_closed")
        self.assertTrue(self.desk.broken)

    async def test_hanging_up(self):
        await self.say("stop")
        self.assertFalse(self.desk.broken)
