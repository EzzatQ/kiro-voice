"""The voice as the session or Bot that the owner is put through to."""
import asyncio

from backend import line
from backend.call_news import REST
from backend.orchestrator import ARRIVING, LINE_NEWS_START, LINE_SCOPE, LINE_START
from backend.providers import link
from backend.updates import DONE, QUESTION, Update
from tests import test_orchestrator, test_whole_call
from tests.call_fakes import SPOKEN, settle


class Persona(test_orchestrator.Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.row = {"key": "mine", "title": "Login page", "running": False, "pending_approval": False, "total": 4, "queue_len": 0, "last_error": "",
                    "last_role": "assistant", "last_message": "The button is", "latest_reply": "The button is green. The tests pass."}

        async def rows():
            return [dict(self.row)]

        async def get_slot(key, limit=3):
            return dict({"mine": self.row}[key])

        async def send(key, text):
            self.gw.sent.append((key, text))
            return {"queued": self.row["running"]}
        self.gw.list_slots, self.gw.get_slot, self.gw.send_chat = rows, get_slot, send
        await self.call()

    async def through(self, target="Login page", talk=()):
        out = await self.o.execute("put_through", {"target": target})
        await self.o.line_opens(list(talk))
        return out

    def names(self):
        return {tool["name"] for tool in self.o.tools}

    async def test_an_opinion_is_asked_for_not_made_up(self):
        await self.through()
        text = self.o.instructions("en-US")
        self.assertIn("what you recommend or why you did something is known only if you wrote it", text)
        self.assertNotIn("I would take", text, "an example of a choice is said as it stands")

    async def test_the_voice_is_the_one_on_the_line(self):
        self.assertIn("You are the voice of Kiro Crew", self.o.instructions("en-US"))
        await self.through(talk=[("user", "I want a bigger button"), ("assistant", "I'll put you through.")])
        text = self.o.instructions("en-US")
        for part in ("You are Login page, one of your owner's work sessions", "first person", "The tests pass.", "I want a bigger button"):
            self.assertIn(part, text)
        self.assertNotIn("You are the voice of Kiro Crew", text)
        self.assertIn("with you, Login page", self.o.connected_note("make it bigger"))
        self.assertIn("make it bigger", self.o.connected_note("make it bigger"))
        await self.through("Research")
        text = self.o.instructions("en-US")
        for part in ("You are Research, one of your owner's Bots", "Looks things up"):
            self.assertIn(part, text)
        self.assertNotIn("The tests pass.", text)
        await self.through("Kiro Voice")
        self.assertIn("You are the voice of Kiro Crew", self.o.instructions("en-US"))
        back = self.o.connected_note("", "Research", [("user", "how high is it"), ("assistant", "330 metres.")])
        self.assertIn("330 metres.", back)
        self.assertIn("with Research", back)

    async def test_its_news_is_its_own_and_other_news_is_not(self):
        await self.through()
        own = Update("u1", "mine", "Login page", DONE, "It is bigger now.", 1.0)
        self.assertTrue(self.o.event_text(own).startswith(line.DONE))
        self.assertNotIn("Login page", self.o.event_text(own))
        self.assertTrue(self.o.event_text(Update("u2", "mine", "Login page", QUESTION, "How big?", 1.0)).startswith(line.QUESTION))
        other = self.o.event_text(Update("u3", "other", "Holiday flights", DONE, "89 euros.", 1.0))
        self.assertIn("This is not about you", other)
        self.assertIn("Holiday flights", other)

    async def test_going_back_is_no_work_for_it(self):
        await self.through()
        for words in ("go back to Kiro Voice", "back to caro voice please", "Can you connect me to kirovoice again?"):
            self.o.last_words = words
            self.assertIn("put_through", (await self.o.execute("send_to_task", {"text": words}))["next"])
            self.assertEqual(self.gw.sent, [])
        await self.o.execute("send_to_task", {"text": words})
        self.assertEqual(len(self.gw.sent), 1, "sent when the voice says once more that it is meant so")
        self.o.last_words = "go back to the green button"
        self.assertNotIn("error", await self.o.execute("send_to_task", {"text": "Go back to the green button"}))

    async def test_the_words_that_led_back_are_not_done_again(self):
        for words in ("Back to caro voice, please.", "Okay, go back to Kiro Voice.", "Can you connect me to carol voice again?", "back to kewl voice, please"):
            with self.subTest(words):
                self.o.last_words = "Put me through to the login page."
                await self.through()
                self.o.last_words = words
                await self.o.execute("put_through", {"target": "back"})
                note = self.o.connected_note(words, "Login page")
                self.assertNotIn(words, note)
                self.assertIn("Login page is done and over", note)
                for target in ("caro voice", "Login page", "t3"):
                    self.assertEqual(await self.o.execute("put_through", {"target": target}), line.HERE)
                self.assertEqual(self.o.direct, "")
        self.o.last_words = "Put me through to the login page."
        await self.through()
        self.o.last_words = "Zurück zu Kirow Weuß bitte"
        await self.o.execute("put_through", {"target": "back"})
        for target in ("Login page", "Kirow Weuß"):
            self.assertEqual(await self.o.execute("put_through", {"target": target}), line.HERE, "also in words that the app does not know")
        self.o.last_words = "Put me through to the login page."
        await self.through()
        self.o.last_words = "Back to Kiro Voice, and then the login page again."
        await self.o.execute("put_through", {"target": "back"})
        self.assertEqual((await self.o.execute("put_through", {"target": "Login page"}))["status"], "connected")
        await self.o.execute("put_through", {"target": "back"})
        for words in ("Back to Kiro Voice, and what is new?", "Back. Did the tests pass?"):
            self.assertIn(words, self.o.connected_note(words, "Login page"))
        self.o.last_words = "Put me back to the login page."
        self.assertEqual((await self.o.execute("put_through", {"target": "Login page"}))["status"], "connected")
        self.assertEqual((await self.o.execute("put_through", {"target": "caro voice"}))["status"], "you are talking to the owner yourself again")

    async def test_on_a_second_visit_an_old_goodbye_does_not_lead_away(self):
        async def visit(words="Put me through to the login page."):
            self.o.last_words = words
            self.assertEqual((await self.through())["status"], "connected")

        async def leave(target="back"):
            return await self.o.execute("put_through", {"target": target})
        await visit()
        self.o.last_words = "Back to Kiro Voice."
        await leave()
        await visit()
        for target in ("back", "Kiro Voice", "Research"):
            self.assertEqual(await leave(target), line.STAY, target)
        self.o.last_words = "Put me through to the login page."      # the same line once more, now complete
        self.assertEqual(await leave(), line.STAY)
        self.assertEqual(self.o.line_name(), "Login page")
        self.o.last_words = "Back."
        await leave()
        self.assertEqual(self.o.direct, "", "asked for on this visit, it is done")
        await visit()
        self.now[0] += ARRIVING + 1
        await leave()
        self.assertEqual(self.o.direct, "", "a service can be late with the owner's words, so this does not last")
        self.o.last_words = "Back to Kiro Voice."
        await self.o.connect("mine")
        self.assertEqual(await leave(), line.STAY, "also when the owner chose it on the page")
        self.o.last_words = "Back to Kiro Voice."
        await leave()
        self.assertEqual(self.o.direct, "", "the same words, said anew")

    async def test_its_tools_need_no_name(self):
        everything = self.names()
        await self.through()
        self.assertEqual(self.names(), {"send_to_task", "read_session", "stop_task", "show_card", "hide_card", "put_through", "next_update", "stay_on_this",
                                        "list_queued", "cancel_queued", "merge_queued"})
        self.assertTrue(self.names() < everything)
        self.assertIn("The tests pass.", str(await self.o.execute("read_session", {})))
        self.assertNotIn("error", await self.o.execute("show_card", {"title": "Latest", "latest": True}))
        self.assertIn("The tests pass.", self.o.cards[-1].text)
        self.o.last_words = "make it bigger"
        self.assertEqual((await self.o.execute("send_to_task", {"text": "Make it bigger"}))["status"], line.SENT["status"])
        self.row["running"] = True
        self.assertEqual((await self.o.execute("send_to_task", {"text": "And blue"}))["status"], line.QUEUED["status"])
        waiting = await self.o.execute("list_queued", {})
        self.assertEqual((waiting["waiting"], "And blue" in waiting["messages"]), (1, True))
        self.assertEqual((await self.o.execute("cancel_queued", {"which": "last"}))["still_waiting"], 0)
        self.assertEqual(len(self.gw.sent), 1, "what was taken back never goes out")

    async def test_with_only_the_start_of_its_message_it_asks_itself(self):
        await self.through()
        self.assertEqual((await self.o.execute("read_session", {}))["scope"], LINE_SCOPE)
        self.row.update(latest_reply="", last_message="The three places are in the file with the...")
        out = await self.o.execute("read_session", {})
        self.assertEqual(out["note"], LINE_START)
        self.assertNotIn("ask the session", str(out))
        news = self.o.event_text(Update("u1", "mine", "Login page", DONE, "The three places are in the file with the...", 1.0))
        self.assertIn(LINE_NEWS_START, news)
        self.assertNotIn("scope", await self.o.execute("read_session", {"name": "other"}))


class Calls(test_whole_call.WholeCallTests):
    async def through(self, target="Research"):
        await self.happen(link.Words("user", "put me through", final=True), link.Call("p", "put_through", {"target": target}))

    async def test_a_conversation_of_its_own_and_back(self):
        await self.open()
        await self.through()
        self.assertEqual(self.link.all("change"), ["research"])
        self.assertEqual(self.link.all("answer"), [], "the voice that asked has handed over")
        self.assertEqual(self.page.of("tool")[-1]["status"], "done")
        self.assertIn("You are Research", self.link.setup.instructions("en-US"))
        self.assertNotIn("start_task", [t["name"] for t in self.link.setup.tools])
        self.assertEqual(len(self.notes("on the line with you, Research")), 1)
        self.assertNotIn("reconnecting", [m["state"] for m in self.page.of("state")])
        await self.answer("Hi, I'm here.")
        await self.happen(link.Words("user", "how high is the tower", final=True))
        await self.answer("330 metres.")
        await self.happen(link.Words("user", "back to Kiro Voice", final=True), link.Call("b", "put_through", {"target": "back"}))
        self.assertEqual(self.link.all("change"), ["research", ""])
        self.assertEqual(self.link.all("forget"), ["back to Kiro Voice"], "only where it was said, and not how the owner got there")
        self.assertLess(self.link.did.index(("forget", "back to Kiro Voice")), self.link.did.index(("change", "")))
        back = self.notes("to Kiro Voice")[-1]
        self.assertIn("330 metres.", back)
        self.assertNotIn("put me through", back, "Kiro Voice was there itself")
        self.assertIn("start_task", [t["name"] for t in self.link.setup.tools])

    async def test_other_news_waits_while_somebody_is_on_the_line(self):
        await self.open()
        await self.happen(link.Call("x", "start_task", {"title": "Flight", "task": "Find a flight"}))
        await self.through()
        await self.answer("Hi.")
        self.crew.finish(self.crew.sent[0][0], "Found one.")
        await self.desk.poll()
        await self.time.advance(120)
        self.assertEqual((self.notes("Found one."), self.page.of("topic")[-1]["phase"]), ([], "stay"))
        await self.happen(link.Words("user", "back", final=True), link.Call("b", "put_through", {"target": "back"}))
        self.assertIn("ask nothing", self.notes("to Kiro Voice")[-1])
        self.assertEqual(self.notes("Found one."), [], "first the voice says that it is back")
        await self.happen(link.TurnDone())
        await self.time.advance(3)
        self.assertEqual(self.notes("Found one."), [], "the end of a turn without a sound is no greeting")
        await self.answer("I'm back.")
        await self.time.advance(1)
        self.assertEqual(self.notes("Found one."), [], "news right behind the greeting cuts it short")
        await self.time.advance(2)
        self.assertEqual(len(self.notes("Found one.")), 1, "then what waited, without another rest")

    async def flight_answers(self, text):
        self.crew.finish(self.crew.sent[0][0], text)
        await self.desk.poll()

    async def test_after_next_the_one_on_the_line_stays_the_subject(self):
        await self.open()
        await self.happen(link.Call("x", "start_task", {"title": "Flight", "task": "Find a flight"}))
        await self.through()
        await self.answer("Hi.")
        await self.flight_answers("Found one.")
        await self.happen(link.Words("user", "what else is new", final=True), link.Call("n", "next_update", {}))
        self.assertIn("Found one.", str(self.link.all("answer")[-1]))
        await self.answer("There is news from Flight. It found one.")
        self.assertEqual(self.page.of("topic")[-1]["topic"]["title"], "Research")
        await self.desk.execute("start_task", {"title": "Hotel", "task": "Find a hotel"})
        self.crew.finish(self.crew.sent[-1][0], "Found a hotel.")
        await self.flight_answers("Found a cheaper one.")
        await self.time.advance(120)
        self.assertEqual((self.notes("Found a cheaper one."), self.notes("Found a hotel.")), ([], []))

    async def test_a_question_from_before_is_not_put_to_the_one_on_the_line(self):
        await self.open()
        await self.happen(link.Call("x", "start_task", {"title": "Flight", "task": "Find a flight"}))
        await self.answer("On it.")
        self.crew.finish(self.crew.sent[0][0], "Window or aisle?", needs_input=True)
        await self.desk.poll()
        await self.time.advance(REST + 1)
        await self.answer("Window or aisle?")
        await self.through()
        await self.answer("Hi, I'm here.")
        await self.happen(link.Words("user", "how are you today", final=True))
        await self.answer("Very well.")
        await self.time.advance(60)
        self.assertEqual(self.notes("is still open and nothing was sent"), [])

    async def test_what_the_owner_does_on_the_screen_about_others_is_for_kiro_voice(self):
        await self.open()
        await self.happen(link.Call("x", "start_task", {"title": "Flight", "task": "Find a flight"}))
        await self.through()
        await self.answer("Hi.")
        self.crew.finish(self.crew.sent[0][0], "Window or aisle?", needs_input=True)
        await self.desk.poll()
        await self.desk.reply("t1", "Window")
        await settle()
        self.assertEqual(self.notes("Flight"), [])
        await self.happen(link.Words("user", "back", final=True), link.Call("b", "put_through", {"target": "back"}))
        self.assertIn("answered 'Flight'", self.notes("to Kiro Voice")[-1])

    async def test_a_result_for_the_voice_before_is_not_lost(self):
        await self.open()
        gate, search = asyncio.Event(), self.crew.search_memory

        async def slow(query, limit=5):
            await gate.wait()
            return await search(query, limit)
        self.crew.search_memory = slow
        memory = next(t["name"] for t in self.link.setup.tools if "memory" in t["name"])
        await self.happen(link.Call("m", memory, {"query": "seats"}))
        await self.through()
        gate.set()
        await settle()
        self.assertEqual(self.link.all("answer"), [])
        self.assertIn("Prefers aisle seats", self.notes("Before the owner was handed over")[0])

    async def test_after_a_drop_the_same_one_is_on_the_line(self):
        await self.open()
        await self.through()
        await self.happen(link.Sound(SPOKEN), link.Words("assistant", "Hi, I'm"))
        await self.drops()
        self.assertEqual(self.link.all("change"), ["research"])
        self.assertIn("You are Research", self.link.setup.instructions("en-US"))
        self.assertEqual(self.notes("on the line with you"), [], "no second greeting")


# Only its helpers are wanted here, not its tests once more.
for name in [n for n in dir(test_whole_call.WholeCallTests) if n.startswith("test_")]:
    setattr(Calls, name, None)
