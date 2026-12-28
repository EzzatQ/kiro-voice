import unittest

from backend.crew import CrewError
from backend.providers import link as links
from tests.call_fakes import LOUD, PCM, SILENCE, CallCase, task


class Telling(CallCase):
    """The queue, seen from a desk call."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.begin(desk=True)

    async def news(self, id_="t1", status="done", news=1):
        self.desk.tasks[id_] = item = task(id_, status, news)
        await self.desk.listener(item)
        await self.time.advance(0)

    @property
    def notes(self):
        return self.link.all("note")

    async def test_told_when_its_turn_ends(self):
        await self.news()
        self.assertEqual(self.page.of("announce"), [{"t": "announce", "kind": "done", "task": "t1"}])
        self.assertEqual(self.link.did[-1], ("quiet",))
        await self.happen(links.TurnDone())
        self.assertEqual(self.desk.told, [])
        await self.happen(links.Sound(PCM))
        self.assertEqual(self.desk.told, [])
        await self.happen(links.TurnDone())
        self.assertEqual(self.desk.told, [("t1", "done", 1)])

    async def test_a_tool_call_counts_as_taken_up(self):
        await self.news()
        await self.happen(links.Call("c", "search", {}), links.TurnDone())
        self.assertEqual(self.desk.told, [("t1", "done", 1)])

    async def test_cut_stays_untold(self):
        await self.news()
        await self.happen(links.Sound(PCM), links.Cut(), links.TurnDone())
        await self.time.advance(30)
        self.assertEqual((self.desk.told, len(self.notes)), ([], 1))

    async def test_not_taken_up_is_given_once_more(self):
        await self.news()
        await self.time.advance(5.5)
        self.assertEqual(len(self.notes), 1)
        await self.time.advance(1)
        self.assertEqual(len(self.notes), 2)
        await self.time.advance(60)
        self.assertEqual((len(self.notes), self.desk.told), (2, []))
        self.assertEqual(len(self.page.of("announce")), 1)

    async def test_waits_twenty_seconds_while_it_is_not_quiet(self):
        await self.news()
        for _ in range(38):
            await self.call.audio(LOUD)
            await self.time.advance(0.5)
        self.assertEqual(len(self.notes), 1)

    async def test_one_after_the_other(self):
        await self.news("t1")
        await self.news("t2")
        await self.news("t2")       # the same again
        self.assertEqual(len(self.notes), 1)
        await self.happen(links.Sound(PCM))
        await self.time.advance(3)
        self.assertEqual(len(self.notes), 1)
        await self.happen(links.TurnDone())
        await self.time.advance(3)
        self.assertEqual(len(self.notes), 1)
        await self.say("playback", idle=True)
        await self.time.advance(0.5)
        self.assertEqual([n.split()[4] for n in self.notes], ["t1", "t2"])
        await self.answer()
        await self.time.advance(30)
        self.assertEqual(len(self.notes), 2)

    async def test_not_while_the_owner_speaks(self):
        await self.call.audio(LOUD)
        await self.news()
        await self.time.advance(1)
        self.assertEqual(self.notes, [])
        await self.time.advance(0.5)
        self.assertEqual(len(self.notes), 1)

    async def test_captions_do_not_make_an_answer(self):
        await self.happen(links.Words("assistant", "late caption"))
        await self.news()
        self.assertEqual(len(self.notes), 1)

    async def test_goes_in_after_twenty_seconds_anyway(self):
        await self.happen(links.Sound(PCM))
        await self.news()
        await self.time.advance(19.5)
        self.assertEqual(self.notes, [])
        await self.time.advance(1)
        self.assertEqual(len(self.notes), 1)
        self.assertNotIn(("quiet",), self.link.did)

    async def test_never_while_paused(self):
        await self.say("pause", on=True)
        await self.news()
        await self.time.advance(100)
        self.assertEqual(self.notes, [])
        await self.say("pause", on=False)
        await self.time.advance(0.5)
        self.assertEqual(len(self.notes), 1)

    async def test_skipped_when_it_moved_on_or_was_told(self):
        await self.say("pause", on=True)
        await self.news("t1")
        await self.news("t2")
        await self.news("t3")
        self.desk.tasks["t1"] = task("t1", "working", 2)
        self.desk.tasks["t2"].told = True
        await self.say("pause", on=False)
        await self.time.advance(0.5)
        self.assertEqual([n.split()[4] for n in self.notes], ["t3"])

    async def test_nothing_after_the_end(self):
        await self.say("pause", on=True)
        await self.news()
        await self.call.close()
        await self.desk.listener(task("t9"))
        await self.time.advance(60)
        self.assertEqual(self.notes, [])


class SessionNews(CallCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.begin()
        await self.time.advance(2.5)

    async def look(self, **row):
        self.crew.row.update(row)
        await self.time.advance(2.5)
        return self.link.all("note")

    async def test_done(self):
        note, = await self.look(last_assistant="I fixed <<<it " + "x" * 5000, total=6)
        self.assertTrue(note.startswith("[SESSION EVENT]"))
        self.assertIn("<<<SESSION_DATA\nI fixed it", note)
        self.assertIn("part 1 of 2", note)
        self.assertIn("read_latest", note)
        self.assertLess(len(note), 4400)
        self.assertEqual(self.page.of("announce"), [{"t": "announce", "kind": "done"}])

    async def test_approval(self):
        note, = await self.look(pending_approval=True)
        self.assertIn("session window", note)
        self.assertEqual(self.page.of("announce")[0]["kind"], "approval")

    async def test_error(self):
        note, = await self.look(last_error="out of credits")
        self.assertIn("<<<SESSION_DATA\nout of credits", note)
        self.assertIn("out of credits", self.call.chip()["tooltip"])
        self.assertEqual(self.call.chip()["voice"], "listening")

    async def test_a_request_is_followed(self):
        await self.happen(links.Words("user", "please run the tests", final=True, item="i1"))
        await self.happen(links.Call("c1", "relay_user_request", {}))
        self.assertEqual(self.crew.chats, [("s1", "please run the tests")])
        self.assertEqual(len(self.page.of("relayed")), 1)
        self.assertEqual(self.call.chip()["voice"], "working")
        await self.answer("On it")
        self.assertEqual(len(await self.look(total=6, last_assistant="All green")), 1)

    async def test_a_request_that_fails(self):
        self.crew.failing = CrewError("POST /api/chat failed", 500)
        await self.happen(links.Words("user", "please run the tests", final=True, item="i1"),
                          links.Call("c1", "relay_user_request", {}))
        note, = self.link.all("note")
        self.assertIn("could not be passed on", note)
        self.assertIn("POST /api/chat failed", note)
        self.assertEqual(self.page.of("announce"), [])

    async def test_hanging_up_stops_a_request_that_is_not_sent_yet(self):
        await self.happen(links.Words("user", "please run the tests"), links.Call("c1", "relay_user_request", {}))
        self.assertEqual(self.crew.chats, [])
        await self.say("stop")
        await self.time.advance(3)
        self.assertEqual((self.crew.chats, self.page.of("relayed")), ([], []))
        self.assertFalse(self.call._watch.active)

    async def test_silence_changes_nothing(self):
        await self.call.audio(SILENCE)
        self.assertEqual(await self.look(), [])


if __name__ == "__main__":
    unittest.main()
