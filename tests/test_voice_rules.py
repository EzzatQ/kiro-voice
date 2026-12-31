"""The rules the voice is given. How well a model keeps them only a call shows; that they are there is checked here."""

import unittest
from unittest import mock

from backend import line
from backend.orchestrator import INSTRUCTION, ORCHESTRATOR_TOOLS
from backend.prompts import talk_instructions
from backend.reading import Reading
from tests.test_orchestrator import Base


class CallPageRules(unittest.TestCase):
    def has(self, *parts):
        for part in parts:
            self.assertIn(part, INSTRUCTION)

    def test_the_tool_comes_before_the_words(self):
        self.has("call the tool first and speak after its answer", "only when the tool answered so in this turn", "This holds in every language")

    def test_a_remark_is_no_work(self):
        self.has("Something the owner only tells you is no work", "Answer it yourself and call no tool", "never that it was saved or noted down")

    def test_follow_ups_are_answered_from_what_is_known(self):
        self.has("answer it yourself from what you have been given in this conversation", "If it is not there, call read_result or read_session",
                 "Only if it is still missing, or the owner tells you to ask or check again, ask the session")

    def test_a_new_subject_is_named_first(self):
        self.has("Whenever you move to another subject, say so first and name it", "say how many there are, then name each subject before its answer")

    def test_chatting_is_left_alone(self):
        self.has("When the owner is just chatting", "do not end your turns with an offer to go back to work")

    def test_a_complaint_is_repeated_and_songs_are_not_made_up(self):
        self.has("say in one sentence what you understood", "never present made-up lines as a real song")

    def test_a_story_is_told_when_asked(self):
        self.has("a story, a joke or a verse that you make up is fine")

    def test_every_session_is_in_reach(self):
        self.has("You can see all of the owner's sessions and Bots", "also when you did not start it", "Never say you cannot see them without trying")

    def test_how_things_stand_is_looked_up_every_time(self):
        self.has("whether anything needs the owner, call list_open before you say a word, every time")

    def test_on_the_line_nothing_is_refused_before_the_work_has_it(self):
        self.assertIn("never say that you cannot do it before you have called send_to_task", line.INSTRUCTION)

    def test_whether_work_ended_is_looked_up_too(self):
        self.has("You do not notice by yourself when work ends", "call read_result with its id before you say a word")
        self.assertIn("call read_session before you say a word", line.INSTRUCTION)

    def test_a_card_holds_only_what_the_voice_has(self):
        for tools in (ORCHESTRATOR_TOOLS, line.tools(ORCHESTRATOR_TOOLS)):
            text = next(t for t in tools if t["name"] == "show_card")["parameters"]["properties"]["text"]["description"]
            self.assertIn("Never a stand-in", text)

    def test_what_is_better_read_goes_on_the_screen(self):
        self.has("For a command, code, a link, a list", "call show_card first", "only after show_card answered so in this turn")

    def test_one_subject_at_a_time(self):
        self.has("The app holds back updates on other subjects", "Until then never say that something waits", "call next_update and tell what it returns",
                 "call stay_on_this, also when you have just begun to tell that update")

    def test_it_cannot_approve(self):
        self.has("You cannot approve anything", "the owner must tap the card", "A spoken yes or no to it is not an approval")


class TalkRules(unittest.TestCase):
    def setUp(self):
        self.text = talk_instructions("en-US", attached=True, locked=True)

    def test_the_latest_message_is_not_all_of_the_work(self):
        self.assertIn("read_latest has your latest message, never all of your work", self.text)

    def test_follow_ups_are_answered_from_what_is_known(self):
        first, then, last = (self.text.index(part) for part in (
            "First check whether what you wrote or said in this conversation already answers the question", "call read_latest and answer from that",
            "Only if that does not answer it, or the owner tells you to check again, send the question with relay_user_request"))
        self.assertTrue(first < then < last)

    def test_it_speaks_as_the_session(self):
        for part in ("Speak as that session, always in the first person", "Never call yourself \"the session\""):
            self.assertIn(part, self.text)

    def test_the_pieces_of_a_request_are_joined(self):
        for part in ("Send the whole request", "join the pieces", "If the request is cut off or unclear, send nothing and ask one short question"):
            self.assertIn(part, self.text)


class SaysWhatIsTrue(Base):
    async def test_an_approval_comes_with_what_it_is_for(self):
        await self.call()
        await self.start()
        self.gw.finish(self.task("t1").target, "I want to delete the folder old drafts.", pending_approval=True)
        await self.o.poll()
        text = self.told_text("t1")
        self.assertIn("Say in a few words what it wants to do", text)
        self.assertIn("delete the folder old drafts", text)

    async def test_an_approval_is_told_from_the_request_itself(self):
        await self.call()
        await self.start()
        target = self.task("t1").target
        self.gw.requests[target] = {"tool": "Run npm install sharp", "kind": "execute", "purpose": "It makes the pictures smaller.", "input": "npm install sharp --global", "mark": "m"}
        self.gw.finish(target, "The pond is drawn.", pending_approval=True)
        await self.o.poll()
        text = self.told_text("t1")
        self.assertIn("What it wants to run: Run npm install sharp. Why, as it says: It makes the pictures smaller.", text)
        self.assertNotIn("pond", text, "what it wrote last was about something else")
        self.assertNotIn("--global", text, "the whole request is for the card")
        self.assertLess(text.index("SESSION_DATA"), text.index("npm install"), "it is data")

    async def test_a_failure_is_known_as_soon_as_it_is_asked_about(self):
        await self.call()
        started = await self.start()
        self.assertIn("call read_result", started["later"])
        target = self.task("t1").target
        self.gw.finish(target, "I am uploading it now.", last_error="The disk is full.")
        self.gw.get_slot = mock.AsyncMock(return_value={"key": target, "title": "T", "running": False, "last_message": "I am uploading it now."})
        for _ in range(2):      # before the app has noticed, and after
            out = await self.o.execute("read_result", {"task_id": "t1"})
            self.assertEqual(out["status"], "failed")
            self.assertIn("The disk is full.", out["text"])
            self.assertNotIn("uploading", out["text"])
            await self.o.poll()
        self.assertEqual(self.news, [("t1", "failed")], "one piece of news, which this answer brings")
        self.o._find_sessions = mock.AsyncMock(return_value=([{"key": target, "title": "T"}], [], True))
        out = await self.o.execute("read_session", {"name": "T"})
        self.assertEqual(out["state"], "its last work failed")
        self.assertIn("The disk is full.", out["reason"])

    async def test_an_old_failure_does_not_hide_new_work(self):
        await self.call()
        await self.start()
        self.gw.finish(self.task("t1").target, "Trying.", last_error="The disk is full.", pending_approval=False)
        self.gw.sessions[self.task("t1").target]["running"] = True
        self.assertEqual((await self.o.execute("read_result", {"task_id": "t1"}))["status"], "working")

    async def test_a_spoken_yes_does_not_reach_a_task_that_waits_for_approval(self):
        await self.call()
        await self.start()
        task = self.task("t1")
        self.gw.finish(task.target, "I want to delete the folder old drafts.", pending_approval=True)
        await self.o.poll()
        self.assertEqual(task.status, "approval")
        sent = len(self.gw.sent)
        first = await self.o.execute("send_to_task", {"task_id": "t1", "text": "yes, approve that"})
        self.assertIn("words cannot give one", first["error"])
        self.assertIn("tap the card", first["next"])
        self.assertIn("not sent", first["error"])
        self.assertIn("same text", first["next"], "more work is sent on, or the owner hears that it was not")
        self.assertEqual((len(self.gw.sent), task.status), (sent, "approval"))
        self.assertEqual((await self.o.execute("send_to_task", {"task_id": "t1", "text": "Keep the folder of 2024."}))["status"], "sent")

    async def test_an_approval_that_the_owner_knows_is_not_announced_again_after_more_work(self):
        await self.call()
        await self.start()
        task = self.task("t1")
        self.gw.finish(task.target, "I want to install a drawing program.", pending_approval=True)
        await self.o.poll()
        await self.hear("t1")
        for _ in range(2):
            await self.o.execute("send_to_task", {"task_id": "t1", "text": "also add a pond"})
        await self.o.poll()
        self.assertEqual((len(self.gw.sent), self.news, task.status), (2, [("t1", "approval")], "approval"))
        self.assertTrue(self.o.updates.all[-1].open, "the page still shows it")
        self.gw.finish(task.target, "The pond is in.", pending_approval=False)
        await self.o.poll()
        self.assertEqual(self.news[-1], ("t1", "done"))

    async def test_nor_a_session_that_the_call_did_not_start(self):
        await self.call()
        await self.o.connect("mine")
        waiting = {"title": "Owner's own chat", "running": True, "pending_approval": True, "total": 4}
        self.gw.sessions["mine"] = dict(waiting)
        self.gw.get_slot = mock.AsyncMock(return_value=waiting)
        first = await self.o.execute("send_to_task", {"task_id": "Owner's own chat", "text": "yes, approve that"})
        self.assertIn("words cannot give one", first["error"])
        self.assertEqual(self.gw.sent, [])
        # Words that are not the approval are taken, and wait until its turn is over.
        self.assertEqual((await self.o.execute("send_to_task", {"task_id": "Owner's own chat", "text": "Keep the folder of 2024."}))["status"], line.QUEUED["status"])
        self.assertEqual((self.gw.sent, len(self.o.ledger.outbox.of("mine"))), ([], 1))

    async def test_a_card_comes_with_what_to_say(self):
        await self.call()
        self.assertIn("do not ask them to repeat", (await self.o.execute("show_card", {"title": "Command", "text": "ls"}))["say"])

    async def test_a_message_that_reached_nobody_is_marked_as_not_sent(self):
        await self.call()
        for tool, args in (("send_to_task", {"task_id": "nowhere", "text": "The cat is called Biscuit."}), ("start_task", {})):
            self.assertIn("Nothing was sent, started or saved", (await self.o.execute(tool, args))["note"])


class LongAnswers(Base):
    async def test_the_voice_gets_the_whole_of_a_long_answer(self):
        await self.call()
        await self.start()
        self.gw.finish(self.task("t1").target, "Found three flights. " + "Details follow. " * 230 + "The last one leaves at nine.")
        await self.o.poll()
        told = self.told_text("t1")
        self.assertIn("Found three flights.", told)
        self.assertIn("read on with next", told)     # a long one comes in parts, and the voice is told how to get the rest
        self.assertNotIn("The last one leaves at nine.", told)
        self.assertIn("The last one leaves at nine.", str(await self.o.execute("read_result", {"task_id": "t1", "next": True})))

    async def test_nothing_is_called_missing_before_the_last_part(self):
        for rules in (INSTRUCTION, talk_instructions("en-US", attached=True, locked=True)):
            self.assertIn("Never say that an answer does not mention something while a part of it is unread", rules)
        reading, text = Reading(), "word " * 1500
        for part in (1, 2):
            self.assertIn("only after you have read the last part", reading.give("a", text, part)[1])
        self.assertNotIn("only after", reading.give("a", text, 3)[1])

    async def test_read_is_not_told(self):
        for rules in (INSTRUCTION, talk_instructions("en-US", attached=True, locked=True)):
            self.assertIn("not when you have only read it", " ".join(rules.split()))
            self.assertIn("at most about 80 words in one turn", " ".join(rules.split()))     # Nova broke off after a minute of speech
        reading, text = Reading(), "word " * 1500
        for part in (3, 4):
            self.assertIn("tell what you have not said yet", reading.give("a", text, part)[1])


if __name__ == "__main__":
    unittest.main()
