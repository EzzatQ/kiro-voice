import asyncio
import unittest

from backend.claims import ANSWER_CHECKS, ANSWER_WINDOW, NOT_ANSWERED, NOT_CHECKED, NOT_SENT, SENT_GRACE, SENT_RECENT
from backend.providers import link as links
from tests.call_fakes import PCM, CallCase, news as update, settle, task


class Reminding(CallCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.settings.update_config({"idleMinutes": 30})
        await self.begin(desk=True)

    @property
    def notes(self):
        return self.link.all("note")

    async def exchange(self, reply, owner="tell them it is fine", item=""):
        await self.speak(0.5)
        await self.happen(links.Words("user", owner, item=item))
        await self.time.advance(1)
        await self.answer(reply)
        await self.time.advance(SENT_GRACE + 0.1)


class Claims(Reminding):
    async def test_claimed_but_not_sent(self):
        await self.exchange("Okay, I sent it.")
        self.assertEqual(self.notes, [NOT_SENT])

    async def test_claimed_in_pieces_and_after_the_turn(self):
        await self.speak()
        await self.happen(links.Sound(PCM), links.Words("assistant", "I"), links.Words("assistant", " sent"),
                          links.TurnDone(), links.Words("assistant", " it to the session."))
        await self.time.advance(SENT_GRACE)
        self.assertEqual(self.notes, [NOT_SENT])

    async def test_no_claim(self):
        await self.exchange("It is Tuesday.")
        self.assertEqual(self.notes, [])

    async def test_silent_while_a_message_waits_for_the_press(self):
        self.desk.pending = object()        # the reminder would make the voice send it again
        await self.exchange("Okay, I sent it.")
        self.assertEqual(self.notes, [])

    async def test_really_sent(self):
        await self.speak()
        await self.happen(links.Sound(PCM), links.Words("assistant", "I sent it."))
        await self.happen(links.TurnDone())
        self.desk.sent_at = self.time.now + 1
        await self.time.advance(3)
        self.assertEqual(self.notes, [])

    async def test_sent_shortly_before(self):
        self.desk.sent_at = self.time.now
        await self.time.advance(SENT_RECENT - 5)
        await self.exchange("Yes, I sent it.")
        self.assertEqual(self.notes, [])
        await self.time.advance(5)
        await self.exchange("Yes, I sent it.")
        self.assertEqual(self.notes, [NOT_SENT])

    async def test_a_check(self):
        await self.exchange("Let me check.")
        self.assertEqual(self.notes, [NOT_CHECKED])
        self.desk.acted_at = self.time.now
        await self.answer("")
        await self.exchange("Let me check.")
        self.assertEqual(len(self.notes), 1)

    async def test_not_before_the_grace_is_over(self):
        await self.speak()
        await self.answer("I sent it.")
        await self.time.advance(SENT_GRACE - 0.1)
        self.assertEqual(self.notes, [])

    async def test_the_owner_speaks_again(self):
        await self.speak()
        await self.answer("I sent it.")
        await self.time.advance(1.5)
        await self.speak()
        await self.time.advance(5)
        self.assertEqual(self.notes, [])

    async def test_a_tool_is_running(self):
        self.desk.gate = asyncio.Event()
        await self.speak()
        await self.happen(links.Call("c", "start_task", {}))
        await self.answer("I sent it.")
        await self.time.advance(5)
        self.assertEqual(self.notes, [])
        self.desk.gate.set()
        await settle()

    async def test_once_for_the_same_words(self):
        await self.exchange("I sent it.")
        await self.answer("I sent it.")
        await self.time.advance(3)
        await self.answer("I sent it.")
        await self.time.advance(3)
        self.assertEqual(self.notes, [NOT_SENT])

    async def test_an_answer_to_an_app_note(self):
        await self.speak()
        await self.desk.tell_voice("[SESSION EVENT] something")
        await self.answer("I sent it.")
        await self.time.advance(3)
        self.assertEqual(len(self.notes), 1)

    async def test_nobody_spoke_yet(self):
        await self.answer("I sent it.")
        await self.time.advance(3)
        self.assertEqual(self.notes, [])

    async def test_a_late_transcript_is_not_new_speech(self):
        await self.speak()
        await self.happen(links.Sound(PCM), links.Words("assistant", "I sent it."), links.TurnDone(),
                          links.Words("user", "tell them", final=True, whole=True, item="u1"))
        await self.time.advance(3)
        self.assertEqual(self.notes, [NOT_SENT])


class Questions(Reminding):
    async def ask(self, news=1):
        self.desk.tasks["t1"] = task("t1", "question", news)
        self.desk.waiting = [update("t1", "question")]
        await self.desk.listener(self.desk.waiting[0])
        await self.time.advance(0.5)
        await self.answer("It asks which color.")
        await self.time.advance(2)
        self.link.did.clear()

    async def test_answered_but_not_sent(self):
        await self.ask()
        await self.exchange("Great, blue it is.", "blue")
        self.assertEqual(self.notes, [NOT_ANSWERED.format(id="t1")])

    async def test_at_most_twice(self):
        await self.ask()
        for _ in range(ANSWER_CHECKS + 1):
            await self.exchange("Great, blue it is.", "blue")
            await self.answer("Hm.")
        self.assertEqual(len(self.notes), ANSWER_CHECKS)

    async def test_the_voice_asks_back(self):
        await self.ask()
        await self.exchange("Light or dark blue?", "blue")
        self.assertEqual(self.notes, [])

    async def test_the_question_was_dismissed(self):
        await self.ask()
        self.desk.tasks["t1"].dismissed = True
        await self.exchange("Great, blue it is.", "blue")
        self.assertEqual(self.notes, [])

    async def test_the_question_is_closed_or_another(self):
        await self.ask()
        self.desk.tasks["t1"] = task("t1", "working", 2)
        await self.exchange("Great, blue it is.", "blue")
        self.desk.tasks["t1"] = task("t1", "question", 3)
        await self.exchange("Great, blue it is.", "blue")
        self.assertEqual(self.notes, [])

    async def test_too_late(self):
        await self.ask()
        await self.time.advance(ANSWER_WINDOW)
        await self.exchange("Great, blue it is.", "blue")
        self.assertEqual(self.notes, [])

    async def test_typed_answer(self):
        await self.ask()
        await self.say("text", text="blue")
        await self.answer("Great, blue it is.")
        await self.time.advance(2.1)
        self.assertEqual(self.notes, [NOT_ANSWERED.format(id="t1")])


if __name__ == "__main__":
    unittest.main()
