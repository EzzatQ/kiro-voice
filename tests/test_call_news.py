import unittest

from backend.call_floor import NOISE_AFTER
from backend.call_news import OWN_AFTER_ASKING, REST, REST_AFTER_ASKING, SOUND_AGAIN
from backend.crew import CrewError
from backend.providers import link as links
from tests.call_fakes import LOUD, PCM, SILENCE, SPOKEN, CallCase, news, settle


class Updates(CallCase):
    """The queue, seen from a desk call."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.begin(desk=True)

    async def news(self, key="t1", kind="done", id_=""):
        self.desk.waiting.append(update := news(key, kind, id_))
        await self.desk.listener(update)
        await self.time.advance(0)

    async def owner(self, text="hello there"):
        """The owner says something and gets an answer."""
        await self.happen(links.Words("user", text, final=True))
        await self.answer("Sure.")

    async def tool(self, name, on=None, **args):
        self.desk.on = on
        await self.happen(links.Call(f"c{len(self.link.did)}", name, args))
        self.desk.on = None
        return self.link.all("answer")[-1][2]

    @property
    def notes(self):
        return self.link.all("note")

    @property
    def told(self):
        return [note.split()[4] for note in self.notes if "news of" in note]

    @property
    def topic(self):
        return self.page.of("topic")[-1]


class Telling(Updates):
    async def test_told_when_it_was_played_to_its_end(self):
        await self.news()
        self.assertEqual(self.page.of("announce"), [{"t": "announce", "kind": "done", "task": "t1"}])
        self.assertEqual(self.link.did[-1], ("quiet",))
        await self.happen(links.TurnDone())
        await self.happen(links.Sound(SPOKEN), links.TurnDone())
        self.assertEqual(self.desk.told, [])
        await self.say("playback", idle=True)
        self.assertEqual(self.desk.told, ["u-t1"])

    async def test_a_page_that_never_says_that_it_was_played(self):
        await self.news()
        await self.happen(links.Sound(SPOKEN), links.TurnDone())
        await self.time.advance(8)
        self.assertEqual(self.desk.told, ["u-t1"])

    async def test_cut_off_is_told_once_more_after_the_owner_was_answered(self):
        await self.news()
        await self.happen(links.Sound(SPOKEN), links.Cut(), links.Words("user", "wait, which file?", final=True), links.TurnDone())
        await self.time.advance(3)
        self.assertEqual((self.desk.told, self.told), ([], ["t1"]))
        await self.answer("The date parser.")
        await self.time.advance(1)
        self.assertEqual(self.told, ["t1", "t1"])
        await self.happen(links.Sound(SPOKEN), links.Cut())
        await self.time.advance(100)
        self.assertEqual((self.told, self.desk.unsure), (["t1", "t1"], ["u-t1"]), "not a third time")

    async def test_an_answer_over_the_last_word_is_no_interruption(self):
        await self.news()
        await self.happen(links.Sound(SPOKEN), links.TurnDone())
        await self.time.advance(1.5)
        await self.happen(links.Cut())
        self.assertEqual(self.desk.told, ["u-t1"])

    async def test_cut_while_the_rest_is_still_played(self):
        await self.news()
        await self.happen(links.Sound(SPOKEN * 5), links.TurnDone())
        await self.time.advance(3)
        await self.happen(links.Cut())
        self.assertEqual(self.desk.told, [])

    async def test_what_was_held_back_was_not_heard(self):
        await self.news()
        await self.happen(links.Sound(SPOKEN * 3), links.TurnDone())
        await self.time.advance(2)
        for _ in range(3):
            await self.call.audio(LOUD)
        await self.time.advance(2.5)
        self.assertTrue(self.page.of("hush"))
        await self.time.advance(0)
        await self.happen(links.Cut())
        self.assertEqual(self.desk.told, [])

    async def test_a_turn_that_answers_the_owner_does_not_count(self):
        await self.news()
        await self.happen(links.Words("user", "what time is it", final=True))
        await self.answer("It is ten past nine.")
        self.assertEqual(self.desk.told, [])
        await self.time.advance(1)
        self.assertEqual(self.told, ["t1", "t1"])
        await self.answer()
        self.assertEqual(self.desk.told, ["u-t1"])

    async def test_a_very_short_turn_does_not_count_unless_it_names_the_news(self):
        await self.news()
        await self.happen(links.Sound(PCM), links.TurnDone())
        await self.say("playback", idle=True)
        self.assertEqual(self.desk.told, [])
        self.desk.news_text = lambda key, **_how: ("The backup copied 812 photos", ["u-t1"])
        await self.time.advance(1)
        await self.happen(links.Sound(PCM), links.Words("assistant", "Backup: 812 photos."), links.TurnDone())
        await self.say("playback", idle=True)
        self.assertEqual(self.desk.told, ["u-t1"])

    async def test_captions_do_not_make_an_answer(self):
        await self.happen(links.Words("assistant", "late caption"))
        await self.news()
        self.assertEqual(len(self.notes), 1)

    async def test_not_taken_up_is_given_once_more(self):
        await self.news()
        await self.time.advance(5.5)
        self.assertEqual(len(self.notes), 1)
        await self.time.advance(1)
        self.assertEqual(len(self.notes), 2)
        await self.time.advance(60)
        self.assertEqual((len(self.notes), self.desk.told), (2, []))
        self.assertEqual(self.desk.gives, {"u-t1": 0}, "nothing was said, so it was not told")
        self.assertEqual(len(self.page.of("announce")), 1)
        self.assertIn("news of t1", (await self.tool("next_update"))["update"], "it can still be asked for")

    async def test_not_while_the_owner_speaks(self):
        await self.call.audio(LOUD)
        self.call._news.move("t1", "T1")
        await self.news()
        await self.time.advance(1)
        self.assertEqual(self.notes, [])
        await self.time.advance(0.5)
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

    async def test_skipped_when_it_was_settled_elsewhere(self):
        await self.say("pause", on=True)
        await self.news("t1")
        await self.news("t2")
        self.desk.waiting.pop(0)
        await self.say("pause", on=False)
        await self.time.advance(0.5)
        self.assertEqual(self.told, ["t2"])

    async def test_one_bad_item_does_not_block_the_rest(self):
        good = self.desk.news_text

        def bad(key, **how):
            if key == "t1":
                raise ValueError
            return good(key, **how)
        self.desk.news_text = bad
        with self.assertLogs("kiro-voice", "ERROR"):
            await self.news("t1")
            await self.news("t2")
            await self.time.advance(1)
        self.assertEqual(self.told, ["t2"])

    async def test_nothing_after_the_end(self):
        await self.say("pause", on=True)
        await self.news()
        await self.call.close()
        await self.desk.listener(news("t9"))
        await self.time.advance(60)
        self.assertEqual(self.notes, [])


class TheRest(Updates):
    """Cut off, and then the owner lets the voice go on."""
    NEWS = "The garden plan is ready. Should the pond stand beside the wooden bench, or behind the greenhouse near the fence?"

    async def cut_off(self):
        plain = self.desk.news_text

        def news_text(key, **how):
            text, ids = plain(key, **how)
            return f"{text} {self.NEWS}", ids
        self.desk.news_text = news_text
        await self.news()
        await self.happen(links.Sound(SPOKEN * 5), links.Words("assistant", "The garden plan is ready."), links.Cut(), links.TurnDone())
        await self.time.advance(1)

    async def says(self, owner, voice, sound=SPOKEN):
        await self.happen(links.Words("user", owner, final=True), links.Sound(sound), links.Words("assistant", voice), links.TurnDone())
        await self.say("playback", idle=True)

    async def test_the_rest_is_not_told_again(self):
        await self.cut_off()
        await self.says("Sorry, continue.", "beside the wooden bench, or behind the greenhouse near the fence?")
        await self.time.advance(30)
        self.assertEqual((len(self.notes), self.desk.told), (1, ["u-t1"]))

    async def test_nor_when_the_owner_answers_at_once(self):
        await self.cut_off()
        await self.says("go on", "beside the wooden bench, or behind the greenhouse near the fence?")
        await self.happen(links.Words("user", "Beside the bench.", final=True))
        self.assertEqual(self.desk.told, ["u-t1"])

    async def test_captions_that_come_after_the_turn_count(self):
        await self.cut_off()
        await self.happen(links.Words("user", "go on", final=True), links.Sound(SPOKEN), links.TurnDone(),
                          links.Words("assistant", "beside the wooden bench, or behind the greenhouse near the fence?"))
        await self.say("playback", idle=True)
        await self.time.advance(30)
        self.assertEqual((len(self.notes), self.desk.told), (1, ["u-t1"]))

    async def test_another_answer_is_not_the_rest(self):
        await self.cut_off()
        await self.says("What time is it?", "It is ten past nine.")
        await self.time.advance(2)
        self.assertEqual((len(self.notes), self.desk.told), (2, []))

    async def test_a_late_caption_of_what_was_cut_off_is_not_the_rest(self):
        plain = self.desk.news_text

        def news_text(key, **how):
            text, ids = plain(key, **how)
            return f"{text} {self.NEWS}", ids
        self.desk.news_text = news_text
        await self.news()
        await self.happen(links.Sound(SPOKEN), links.Cut(), links.Words("assistant", self.NEWS), links.TurnDone())
        await self.time.advance(1)
        await self.says("What day is it?", "Today is Tuesday.")
        await self.time.advance(3)
        self.assertEqual((len(self.notes), self.desk.told), (2, []))

    async def test_the_rest_cut_off_as_well_is_told_once_more(self):
        await self.cut_off()
        await self.happen(links.Words("user", "go on", final=True), links.Sound(SPOKEN * 5), links.Words("assistant", "beside the wooden bench, or behind the greenhouse"),
                          links.Cut(), links.TurnDone())
        await self.says("One moment.", "Sure.")
        await self.time.advance(3)
        self.assertEqual((len(self.notes), self.desk.told), (2, []))

    async def test_the_last_word_of_the_rest_may_be_talked_over(self):
        await self.cut_off()
        await self.happen(links.Words("user", "go on", final=True), links.Sound(SPOKEN), links.Words("assistant", "beside the wooden bench, or behind the greenhouse near the fence?"), links.TurnDone())
        await self.time.advance(1.6)
        await self.happen(links.Cut(), links.Words("user", "Beside the bench.", final=True))
        self.assertEqual(self.desk.told, ["u-t1"])

    async def test_something_newer_there_is_still_told(self):
        await self.cut_off()
        await self.news(id_="u-new")
        await self.says("go on", "beside the wooden bench, or behind the greenhouse near the fence?")
        await self.time.advance(OWN_AFTER_ASKING + 1)
        self.assertEqual(len(self.notes), 2)


class OtherSubjects(Updates):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.owner()

    async def test_waits_for_a_rest(self):
        await self.news()
        await self.time.advance(REST - 1)
        self.assertEqual(self.told, [])
        await self.time.advance(1.5)
        self.assertEqual((self.told, self.desk.given), (["t1"], [("t1", True, 0)]))
        self.assertEqual(self.topic["topic"], {"key": "t1", "title": "T1"})

    async def test_never_while_the_owner_goes_on_talking(self):
        await self.news()
        for _ in range(20):
            await self.time.advance(REST / 2)
            await self.owner()
        self.assertEqual(self.told, [])

    async def test_a_long_speech_without_a_transcript_is_no_rest(self):
        await self.news()
        for _ in range(100):
            await self.call.audio(LOUD)
            await self.time.advance(0.4)
        await self.time.advance(3)
        self.assertEqual(self.told, [])

    async def test_a_noisy_street_does_not_hold_it_back_for_ever(self):
        await self.news()
        for _ in range(int(NOISE_AFTER / 0.4) + 10):
            await self.call.audio(LOUD)
            await self.time.advance(0.4)
        self.assertEqual(self.told, ["t1"])

    async def test_a_tool_that_runs_is_no_rest(self):
        import asyncio
        self.desk.gate = asyncio.Event()
        await self.happen(links.Call("c1", "start_task", {}))
        await self.news()
        await self.time.advance(REST * 3)
        self.assertEqual(self.told, [])
        self.desk.gate.set()
        await settle()
        await self.time.advance(REST - 1)
        self.assertEqual(self.told, [])
        await self.time.advance(1.5)
        self.assertEqual(self.told, ["t1"])

    async def test_a_rest_is_longer_after_a_question(self):
        await self.answer("Shall I start it?")
        await self.news()
        await self.time.advance(REST_AFTER_ASKING - 1)
        self.assertEqual((self.told, self.topic["phase"]), ([], "asked"))
        await self.time.advance(1.5)
        self.assertEqual(self.told, ["t1"])

    async def test_a_question_counts_before_its_caption_comes(self):
        await self.happen(links.Words("user", "and now", final=True), links.Planned("It is done."), links.Planned("Shall I start the next one?"), links.Sound(PCM), links.TurnDone())
        await self.say("playback", idle=True)
        await self.news()
        await self.time.advance(REST + 1)
        self.assertEqual((self.told, self.topic["phase"]), ([], "asked"))

    async def test_nobody_moves_on_while_the_owner_waits_for_an_answer(self):
        await self.news()
        await self.happen(links.Words("user", "and what about the other one", final=True))
        for _ in range(8):
            await self.time.advance(1)
            self.assertEqual((self.told, self.topic["phase"]), ([], "busy"))
        await self.answer("It is fine.")
        await self.time.advance(1)
        self.assertEqual(self.topic["phase"], "rest")

    async def test_no_news_between_the_plan_of_an_answer_and_its_sound(self):
        await self.tool("send_to_task", ("t1", "T1"))
        await self.happen(links.Words("user", "on Thursday", final=True))
        await self.news("t1")
        await self.happen(links.Planned("I have passed it on."))
        await self.time.advance(2)
        self.assertEqual(self.told, [])
        await self.answer("I have passed it on.")
        await self.time.advance(2)
        self.assertEqual(self.told, ["t1"])

    async def test_more_on_the_same_subject_leaves_the_owner_their_turn(self):
        for said in ("Shall I start it?", "You were just about to say something about..."):
            with self.subTest(said):
                before = len(self.told)
                await self.tool("send_to_task", ("t1", "T1"))
                await self.answer(said)
                await self.news("t1")
                await self.time.advance(OWN_AFTER_ASKING - 1)
                self.assertEqual(len(self.told), before)
                await self.time.advance(1.5)
                self.assertEqual(len(self.told), before + 1)
                await self.answer("T1 is done.")
                await self.time.advance(3)

    async def test_the_page_can_show_what_is_about_to_be_said(self):
        await self.happen(links.Words("user", "go on", final=True), links.Planned("One two. "), links.Planned("Three four."), links.Sound(PCM))
        await self.happen(links.Words("assistant", "One two."), links.TurnDone(), links.Words("assistant", "Three four."))
        self.assertEqual([m["text"] for m in self.page.of("planned")], ["One two.", "One two. Three four.", "Three four.", ""])

    async def test_a_rest_that_began_before_the_news_counts(self):
        await self.time.advance(REST + 5)
        await self.news()
        self.assertEqual((self.told, self.page.of("held")), (["t1"], []))

    async def test_the_same_subject_comes_at_the_next_pause(self):
        await self.tool("send_to_task", ("t1", "T1"))
        await self.answer("Sent.")
        await self.news("t1")
        await self.time.advance(0.5)
        self.assertEqual((self.told, self.desk.given), (["t1"], [("t1", False, 0)]))

    async def test_going_to_a_subject_brings_its_news(self):
        await self.news("t1")
        await self.tool("put_through", ("t1", "T1"))
        await self.answer("Connected.")
        await self.time.advance(0.5)
        self.assertEqual(self.told, ["t1"])

    async def test_next_by_voice(self):
        await self.news("t1")
        await self.news("t2", "question")
        self.assertEqual(await self.tool("next_update"), {"update": "[SESSION EVENT] news of t2 question"}, "questions first")
        self.assertEqual(self.desk.given, [("t2", True, 1)])
        await self.answer("Two updates wait. The first is about T2.")
        self.assertEqual((self.desk.told, self.told), (["u-t2"], []))
        await self.time.advance(2)
        self.assertEqual(self.told, [], "the other one waits for its own next")
        self.assertIn("t1", (await self.tool("next_update"))["update"])
        await self.answer("Now to T1.")
        self.assertEqual((await self.tool("next_update"))["status"], "nothing new waits")

    async def test_next_by_name(self):
        await self.news("t1")
        await self.news("t2")
        self.assertIn("t2", (await self.tool("next_update", about="t2"))["update"])
        await self.answer("News.")
        self.assertEqual((await self.tool("next_update", about="t7"))["waiting"], ["T1"])

    async def test_next_on_the_page(self):
        await self.news()
        await self.say("next")
        await self.time.advance(0.5)
        self.assertEqual(self.told, ["t1"])

    async def test_all_that_is_new_there_is_told_at_once(self):
        await self.news("t1", id_="a")
        await self.news("t1", "question", id_="b")
        await self.time.advance(REST)
        await self.answer("News.")
        self.assertEqual((self.desk.told, len(self.told)), (["a", "b"], 1))

    async def test_an_answer_the_voice_reads_out_is_not_told_again(self):
        await self.news()
        self.desk.result = {"status": "done", "text": "It passed."}
        self.assertIn("has not heard", (await self.tool("read_result", ("t1", "T1"), task_id="t1"))["not_told_yet"])
        await self.answer("The tests passed.")
        await self.time.advance(REST * 2)
        self.assertEqual((self.desk.told, self.told), (["u-t1"], []))


class Stay(Updates):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.owner()
        await self.news()

    async def test_stops_the_clock_until_next(self):
        self.assertIn("stay", (await self.tool("stay_on_this"))["status"])
        await self.answer("Sure, we stay on it.")
        await self.time.advance(REST * 5)
        self.assertEqual((self.told, self.topic["phase"], self.topic["left"]), ([], "stay", None))
        await self.say("next")
        await self.time.advance(0.5)
        self.assertEqual(self.told, ["t1"])

    async def test_from_the_page_and_ended_by_a_move(self):
        await self.say("stay")
        self.assertEqual(self.topic["phase"], "stay")
        await self.tool("read_session", ("t5", "T5"))
        await self.answer("It works.")
        await self.time.advance(REST + 0.5)
        self.assertEqual(self.told, ["t1"])

    async def test_right_after_the_next_subject_was_named(self):
        self.call._news.move("t0", "T0")
        await self.time.advance(REST)
        self.assertEqual(self.told, ["t1"])
        await self.happen(links.Sound(PCM), links.Cut(), links.Words("user", "stay on this", final=True))
        await self.tool("stay_on_this")
        await self.answer("Sure, we stay on it.")
        await self.time.advance(REST * 4)
        self.assertEqual((self.told, self.desk.told, self.desk.gives), (["t1"], [], {"u-t1": 0}))
        self.assertEqual(self.topic["topic"], {"key": "t0", "title": "T0"})
        await self.tool("next_update")
        await self.answer("Now to T1.")
        self.assertEqual(self.desk.told, ["u-t1"])

    async def test_later_it_means_the_new_subject(self):
        await self.time.advance(REST)
        await self.answer("T1 is done.")
        await self.tool("stay_on_this")
        self.assertEqual(self.topic["topic"]["key"], "t1")


class Page(Updates):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.owner()

    async def test_the_phases(self):
        await self.news()
        self.assertEqual((self.topic["phase"], self.topic["left"], self.topic["waiting"]), ("rest", REST, ["u-t1"]))
        before = len(self.page.of("topic"))
        await self.time.advance(5)
        self.assertEqual(len(self.page.of("topic")), before, "the page counts down by itself")
        await self.call.audio(LOUD)
        await self.time.advance(0.3)
        self.assertEqual((self.topic["phase"], self.topic["left"]), ("busy", None))
        await self.time.advance(1.5)
        self.assertEqual((self.topic["phase"], self.topic["left"]), ("rest", REST - 1))
        await self.time.advance(REST)
        await self.answer("T1 is done.")
        self.assertEqual((self.topic["phase"], self.topic["waiting"]), ("", []))

    async def test_one_sound_at_the_next_pause(self):
        await self.happen(links.Sound(PCM))
        await self.news("t1")
        await self.news("t2")
        await self.time.advance(1)
        self.assertEqual(self.page.of("held"), [])
        await self.happen(links.TurnDone())
        await self.say("playback", idle=True)
        await self.time.advance(3)
        self.assertEqual(self.page.of("held"), [{"t": "held", "kind": "done", "title": "T1", "count": 2, "again": False}])

    async def test_an_approval_sounds_at_once_and_once_more(self):
        await self.happen(links.Sound(PCM))
        await self.news("t1", "approval")
        await self.time.advance(0.5)
        self.assertEqual([(m["kind"], m["again"]) for m in self.page.of("held")], [("approval", False)])
        for _ in range(int(SOUND_AGAIN * 4 / 5)):
            await self.owner()
            await self.time.advance(5)
        self.assertEqual([m["again"] for m in self.page.of("held")], [False, True])
        self.assertEqual(self.told, [], "it is never spoken in between")

    async def test_an_approval_sounds_also_while_staying_and_beside_older_news(self):
        await self.news("t1")
        await self.say("stay")
        await self.news("t2")
        await self.time.advance(0.5)
        self.assertEqual(len(self.page.of("held")), 1)
        await self.news("t1", "approval", id_="b")
        await self.time.advance(0.5)
        self.assertEqual([m["kind"] for m in self.page.of("held")], ["done", "approval"])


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
        self.assertIn("did not reach your work", note)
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
