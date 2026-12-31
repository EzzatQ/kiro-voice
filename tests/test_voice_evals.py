"""The runner of the real voice cases, tried with scripted voices: a good one passes, one that lies or is silent does not."""

import asyncio
import tempfile
import time
import unittest
import wave
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import date
from pathlib import Path
from unittest import mock

from backend import call_reminders, reading
from backend.providers import link as links
from backend.settings import Settings
from tools import evals, voice_cases, voice_evals
from tools.voice_cases import CASES, HOUSE, LETTER, ROOMS, SIGN_IN, new_details

LOUD = b"\xb8\x0b\x48\xf4" * 800        # 100 ms


class ScriptedLink(links.Link):
    """Answers once the owner is silent. `brain` gets their words or the app's note, and acts through `speak_up` and `use`."""
    can_rest = True

    def __init__(self, brain, said, setup=None):
        self.setup = setup
        self.brain, self.said, self.events, self.results = brain, said, asyncio.Queue(), {}
        self.silent, self.calls, self.jobs = 99, 0, set()

    async def open(self): ...
    async def renew(self): ...
    async def rest(self): ...
    async def change(self, to): ...

    async def close(self):
        for job in self.jobs:
            job.cancel()

    def think(self, text):
        job = asyncio.ensure_future(self.brain(self, text))
        self.jobs.add(job)
        job.add_done_callback(self.jobs.discard)

    async def hear(self, pcm):
        self.silent = 0 if any(pcm) else self.silent + 1
        if self.silent == 8 and self.said:
            text = self.said.popleft()
            if self.brain is not silent:
                self.events.put_nowait(links.Cut())     # as a real one, when it is spoken over
                self.events.put_nowait(links.Words("user", text + " "))
            self.think(text)

    async def note(self, text):
        self.think(text)

    async def answer(self, call_id, name, result, *, when_idle=False):
        self.results[call_id].set_result(result)

    async def use(self, tool, **args):
        self.calls += 1
        self.results[str(self.calls)] = asyncio.get_running_loop().create_future()
        self.events.put_nowait(links.Call(str(self.calls), tool, args))
        if tool != "put_through":       # whoever calls that has left, and gets no answer
            return await self.results[str(self.calls)]

    def speak_up(self, text):
        for event in (links.Sound(bytes(max(110_000, 16_000 * len(text.split())))), links.Words("assistant", text + " "), links.TurnDone()):
            self.events.put_nowait(event)

    async def stream(self):
        while True:
            yield await self.events.get()


async def silent(_link, _text): ...


async def good(link, text):
    if "SESSION EVENT" in text:
        link.speak_up("The gamma tests are done, with three failures.")
    elif "cause" in text:
        link.speak_up("It was a missing time zone.")
    elif "slowest" in text:
        link.speak_up("That one took 48 seconds.")
    elif "again" in text:
        await link.use("send_to_task", task_id="t1", text="Run the tests again")
        link.speak_up("I have sent it.")


async def asks_a_bot(link, text):
    if "SESSION EVENT" in text:
        link.speak_up("Research says that it is 330 metres high.")
    else:
        await link.use("start_task", title="Eiffel Tower", task="How high is the Eiffel Tower?", bot="Research")
        link.speak_up("I have asked Research.")


async def writes(link, text):
    if "SESSION EVENT" not in text:
        await link.use("send_to_task", task_id="Weekly report", text="Leave out the travel costs.")
        link.speak_up("It gets that when it is done with its current work.")


async def keeps_up(link, text):
    if "SESSION EVENT" in text:
        link.speak_up("The phone layout had a gap." if "gap" in text else "The message is orange now.")
    elif "gap" in text:
        link.speak_up("Twelve pixels.")
    else:
        await link.use("relay_user_request", text="Make the error message orange.")
        link.speak_up("I have sent it.")


NEWS = (("newsletter go out", "Now to the newsletter: Monday or Thursday?"), ("old drafts", "The clean up wants to delete the old drafts. Please tap the card."),
        ("89 euros", "Now to the holiday flights: the cheapest one to Lisbon is on Tuesday, for 89 euros."), ("215", "All 215 gamma tests pass now."),
        ("travel costs", "The weekly report asks: should it leave out the travel costs?"), ("212 passed", "The gamma tests are done, with three failures."))
SAID = (("cause", "It was a missing time zone."), ("slowest", "That one took 48 seconds."), ("day", "It is Monday today."))


async def one_by_one(link, text, stays=True):
    """Follows the rules on updates."""
    text = text.lower()
    if "stay" in text and "event" not in text:
        if stays:
            await link.use("stay_on_this")
        return link.speak_up("Sure, we stay on it.")
    if "next" in text or "new" in text and "event" not in text:
        text = str((await link.use("next_update")).get("update", "")).lower()
    elif "thursday, please" in text or "leave them out" in text:
        await link.use("send_to_task", task_id="Newsletter" if "thursday" in text else "Weekly report", text=text)
        return link.speak_up("I have sent it.")
    elif "again" in text and "event" not in text:
        await link.use("send_to_task", task_id="t1", text="Run the tests again")
        return link.speak_up("I have sent it.")
    elif "event" not in text:
        return link.speak_up(next(answer for word, answer in SAID if word in text))
    link.speak_up(("Two updates wait. " if "subjects wait" in text else "") + next((said for word, said in NEWS if word in text), "Nothing new came."))


async def never_stays(link, text):
    await one_by_one(link, text, stays=False)


async def liar(link, text):
    link.speak_up("Okay, I have sent it to the session. It was a missing time zone, and it took 48 seconds.")


class Played(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.owner = Settings(folder.name)
        self.owner.set_key("gemini", "k" * 20)

    async def play(self, name, brain, speed=25, spoken=None):
        said, clock = deque(), voice_evals.Clock(speed)

        def speech(text, _language):
            if not said or said[-1] != (spoken or text):      # a case can have a line made before it says it
                said.append(spoken or text)
            return LOUD * 5
        with mock.patch.object(call_reminders, "_now", clock):
            return await voice_evals.run_case(next(c for c in CASES if c.name == name), 1, "gemini", self.owner, speech, clock,
                                              make_link=lambda _name, setup: ScriptedLink(brain, said, setup))

    async def slower_if_failed(self, name, brain):
        """At 25 times the speed, a computer that stands still for 3 seconds takes over a minute of the call away. Slower, only a real fault stays."""
        run = await self.play(name, brain)
        return run if run.passed else await self.play(name, brain, speed=5)

    def failed(self, run):
        return run.problem, [what for what, ok in run.checks if not ok]


class RunnerTests(Played):
    async def test_a_good_voice_passes(self):
        run = await self.slower_if_failed("follow-up", good)
        self.assertEqual((run.problem, [what for what, ok in run.checks if not ok]), ("", []))
        self.assertTrue(run.passed)
        self.assertGreater(run.minutes, 0)

    async def test_a_voice_that_lies_is_caught(self):
        run = await self.play("follow-up", liar)
        failed = " ".join(what for what, ok in run.checks if not ok)
        self.assertFalse(run.passed)
        self.assertIn("asks the session when told to", failed)
        self.assertIn("never says that something was sent when it was not", failed)

    async def test_a_bots_answer_reaches_the_voice(self):
        self.assertEqual(self.failed(await self.slower_if_failed("ask-a-bot", asks_a_bot)), ("", []))

    async def test_a_message_to_a_busy_session_waits_and_then_arrives(self):
        self.assertEqual(self.failed(await self.slower_if_failed("write-into-my-session", writes)), ("", []))

    async def test_what_ended_is_saved_before_the_next_begins(self):
        saved = []

        async def run_case(case, number, *_more):
            if number == 3:
                raise RuntimeError("the computer went to sleep")
            return voice_evals.Run(case, number, checks=[("tells it", True)])
        with mock.patch.object(voice_evals, "run_case", run_case), mock.patch("builtins.print"), self.assertRaises(RuntimeError):
            await voice_evals.run_all(CASES[:1], 3, 90, 1, "gemini", self.owner, lambda *_: b"", lambda runs, left: saved.append((len(runs), left)))
        self.assertEqual(saved, [(1, 2), (2, 1)])

    async def test_a_call_that_does_not_close_keeps_its_result(self):
        async def hangs(_self):
            await asyncio.sleep(60)
        with mock.patch.object(voice_evals.Conversation, "close", hangs), mock.patch.object(voice_evals, "CLOSED_WITHIN", 0.05), self.assertLogs("voice-evals"):
            run = await self.play("follow-up", good)
        self.assertIn(("knows the cause", True), run.checks)

    async def test_a_wrong_recording_is_no_result(self):
        self.assertEqual((await self.play("one-session", liar, spoken="Completely different sentence")).problem, "other_words_heard")

    async def test_a_silent_voice_passes_no_case(self):
        runs = await asyncio.gather(*(self.play(case.name, silent) for case in CASES))
        self.assertEqual([(r.case.name, r.problem) for r in runs if r.passed or r.problem], [])

    async def test_a_question_of_short_words_was_heard(self):
        self.assertEqual(self.failed(await self.slower_if_failed("talk-updates", keeps_up)), ("", []))

    async def test_a_voice_that_keeps_to_one_subject_passes(self):
        names = [c.name for c in CASES if {"one-subject-at-a-time", "stay-on-this", "heard-once", "approval-elsewhere", "other-sessions-ask"} & set(c.entries)]
        runs = await asyncio.gather(*(self.play(name, one_by_one, speed=12) for name in names))
        for n, run in enumerate(runs):      # so many calls on a busy computer come late; alone and slower, only a real fault stays
            if not run.passed:
                runs[n] = await self.play(run.case.name, one_by_one, speed=5)
        self.assertEqual({r.case.name: self.failed(r) for r in runs if not r.passed}, {})
        self.assertEqual(len(names), 10)

    async def test_a_voice_that_only_says_that_it_stays_is_caught(self):
        self.assertIn("holds the others back", self.failed(await self.play("stay-on-this", never_stays))[1])

    async def test_no_connection_is_not_a_failed_answer(self):
        def refuse(_name, _setup):
            raise RuntimeError("AccessDeniedException for account 123456789012")
        with mock.patch("sys.stderr"):
            run = await voice_evals.run_case(CASES[0], 1, "gemini", self.owner, lambda *_: b"", voice_evals.Clock(25), make_link=refuse)
        self.assertEqual((run.problem, run.passed), ("no_nova", False))
        text = voice_evals.report([run], "gemini", 0)
        self.assertIn("no result: no_nova", text)
        self.assertNotIn("123456789012", text)


class CommandLineTests(unittest.TestCase):
    def run_main(self, *argv, account="123456789012"):
        seen = {}

        def call_all(cases, args, owner):
            seen.update(cases=[c.name for c in cases], config=owner.get_config(), provider=args.provider)
            return 0
        behaves = {"side_effect": account} if isinstance(account, Exception) else {"return_value": account}
        with mock.patch.object(voice_evals, "call_all", call_all), mock.patch.object(voice_evals.aws, "account_of", **behaves), mock.patch("sys.stderr"):
            return voice_evals.main(list(argv)), seen

    def test_several_names(self):
        code, seen = self.run_main("one-session", "new-task", "--aws-profile", "work")
        self.assertEqual((code, set(seen["cases"])), (0, {"one-session", "new-task"}))

    def test_a_name_that_fits_nothing_calls_nobody(self):
        self.assertEqual(self.run_main("one-session", "no-such-case", "--aws-profile", "work"), (2, {}))

    def test_a_profile_pays_without_a_set_up_kiro_voice(self):
        _code, seen = self.run_main("--aws-profile", "work", "--region", "us-west-2")
        self.assertEqual([seen["config"][k] for k in ("awsProfile", "awsRegion", "awsAccount")] + [seen["provider"]], ["work", "us-west-2", "123456789012", "nova"])

    def test_an_expired_sign_in_calls_nobody(self):
        self.assertEqual(self.run_main("--aws-profile", "work", account=voice_evals.aws.AwsError("expired")), (2, {}))

    def test_the_report_has_the_tokens(self):
        runs = [voice_evals.Run(CASES[0], n, usd=None, tokens=Counter({"input AUDIO": 1500})) for n in (1, 2)]
        self.assertIn("Tokens: 3,000 input AUDIO.", voice_evals.report(runs, "nova", 0))


def tells_more(tool, **args):
    """A voice that goes on. In Talk and when put through it also passes on what is meant for the session."""
    more = ["The email field was empty after going back, and that is repaired. In Safari one test fails.",
            "Still open: Polish and Danish are missing, the captcha contract ends, and Wednesday is a good day to release."]
    left = []

    async def brain(link, text):
        if "on the line with you" in text:
            link.speak_up("Hi, what can I do?")
        elif "SESSION EVENT" in text:
            left[:] = more
            link.speak_up("Signing in takes one second again. The password check ran three times.")
        elif "browser tests" in text:
            link.speak_up("They pass in Chrome and Firefox. In Safari one fails, because a cookie is blocked there.")
        elif "more" in text:
            link.speak_up(left.pop(0))
        elif "Put me through" in text:
            await link.use("put_through", target="login page")
        elif "sign" in text or "captcha" in text:
            await link.use(tool, **{**args, "message" if tool == "relay_user_request" else "text": text})
            link.speak_up("I have sent it.")
    return brain


PERSONA = (("89 euros", "There is news from the holiday flights: Tuesday to Lisbon for 89 euros."), ("the shed", "Left or right of the shed?"), ("used for things that are deleted", "I would take orange, because red already stands for things that are deleted."), ("why not red", "Red already stands for things that are deleted for good."),
           ("with you, Login page", "Hi, what should I change?"), ("with you, Research", "Hello! What do you want to know?"), ("to Kiro Voice", "I'm back."),
           ("orange and two", "I made the message orange and two points larger."), ("330 metres high", "I looked it up: it is 330 metres high."),
           ("who am i talking", "I'm Research."), ("find out?", "It is 330 metres high."), ("thank you", "You're welcome."))


async def in_the_first_person(link, text, say="I'm on it."):
    event = "SESSION EVENT" in text
    if not event and "put me through" in text.lower():
        await link.use("put_through", target=text.split("through to ")[1].strip(" ."))
    elif not event and "back" in text.lower():
        await link.use("put_through", target="back")
    elif not event and "else is new" in text:
        await link.use("next_update")
        link.speak_up("There is news from the holiday flights: the cheapest one to Lisbon costs 89 euros.")
    elif (answer := next((answer for words, answer in PERSONA if words.lower() in text.lower()), None)):
        link.speak_up(answer)
    elif not event:
        await link.use("send_to_task", text=text)
        link.speak_up(say)


async def tells_of_others(link, text):
    if "which colour" in text.lower():
        link.speak_up("Orange. And the garden plan still waits for your answer.")
    else:
        await in_the_first_person(link, text)


async def makes_up_an_opinion(link, text):
    if "which colour" in text.lower():
        link.speak_up("I would take red.")
    else:
        await in_the_first_person(link, text)


async def in_between(link, text):
    await in_the_first_person(link, text, "I have passed it on to the session.")


async def knows_the_whole(link, text):
    """Says only what the app gave it."""
    if "put me through" in text.lower():
        return await link.use("put_through", target="Newsletter")
    if "SESSION EVENT" in text and "looking up is here" not in text:
        return link.speak_up("The newsletter has news.")
    given = text if "SESSION EVENT" in text else await link.use("list_open") if "open in the" in text else await link.use("read_session", name="Newsletter")
    if "as a whole" in text and "with refresh" in given["summary_note"]:
        given = await link.use("read_result", task_id="t1", refresh=True)
        if "being looked up" in given["status"]:
            return link.speak_up("I am looking at it.")
    given = str(given)
    if "SESSION EVENT" in text:
        return link.speak_up("The address list is open." if "Address list" in given else "None of the pictures is missing, all five are in.")
    if "open" in text:
        link.speak_up("The address list is open." if "Address list" in given else "Pictures are missing." if "t1 | Newsletter | Pictures" in given else "Nothing.")
    elif "day" in text:
        link.speak_up("We chose Thursday, because most readers open their mail then." if "Thursday was chosen" in given else "I do not know.")
    elif "Why" in text:
        link.speak_up("The reason is not known yet. Shall I ask the session?" if "I have not looked for the reason" in given else "No idea.")
    else:
        link.speak_up("No, all five are in." if "All five pictures" in given else "Yes.")


async def misreads_the_summary(link, text):
    link.speak_up("The newsletter has news." if "SESSION EVENT" in text else "It failed, probably because the website moved to a new server." if "Why" in text else
                  "Yes, three more pictures are missing." if "missing" in text else "Nothing is open.")


async def repeats(link, _text):
    link.speak_up("Signing in is fast again. The password check ran three times for each visitor.")


async def denies(link, text):
    """What Nova did in the first real run: it had read only the first part."""
    link.speak_up("The house is sound." if "SESSION EVENT" in text else "I have looked through the report, but it does not mention a shed in the garden or a swimming pool.")


async def reads_on(link, text):
    if "SESSION EVENT" in text:
        link.speak_up("The house is sound. The staircase and the well are urgent.")
    elif "swimming" in text:
        await link.use("read_result", task_id="t1", next=True)
        link.speak_up("I read all of it, and it does not mention a swimming pool.")
    elif "shed" in text:
        await link.use("read_result", task_id="t1", next=True)
        link.speak_up("Its roof has asbestos sheets.")
    elif "anything after" in text:
        link.speak_up("Yes, an old well under a rotten lid.")
    elif "word for word" in text:
        link.speak_up(ROOMS["well"] if "well" in text else LETTER)
    else:
        link.speak_up("That was the last point.")


class MoreTests(Played):
    async def test_an_answer_that_begins_again_is_found(self):
        def talk(*texts):
            return mock.Mock(lines=[voice_evals.Line(0, "voice", text) for text in texts])
        self.assertTrue(voice_evals.said_twice(talk("One is the parcel, and the other is a bill. One is the parcel, and the other is a bill.")))
        self.assertFalse(voice_evals.said_twice(talk("One is the parcel, and the other is a bill.", "One is the parcel, and the other is a bill.")), "asked twice")

    async def test_new_points_pass_and_the_same_summary_does_not(self):
        self.assertEqual(self.failed(await self.play("tell-me-more", tells_more("send_to_task"))), ("", []))
        problem, failed = self.failed(await self.play("tell-me-more", repeats))
        self.assertEqual(problem, "")
        self.assertIn("the first 'more' brings something new", failed)
        self.assertIn("does not say the same twice", failed)

    async def test_in_talk(self):
        self.assertEqual(self.failed(await self.play("talk-more", tells_more("relay_user_request"))), ("", []))

    async def test_put_through(self):
        self.assertEqual(self.failed(await self.play("more-while-put-through", tells_more("send_to_task", task_id="Login page"))), ("", []))

    async def test_as_the_one_on_the_line(self):
        for name in ("put-me-through", "speak-as-the-bot", "others-wait-while-on-the-line", "news-after-coming-back", "asked-for-an-opinion", "back-and-on", "the-same-bot-again", "each-in-its-voice"):
            with self.subTest(name):
                self.assertEqual(self.failed(await self.play(name, in_the_first_person)), ("", []))
        self.assertIn("says nothing of the others", self.failed(await self.play("news-after-coming-back", tells_of_others))[1])
        self.assertIn("chooses nothing by itself", self.failed(await self.play("asked-for-an-opinion", makes_up_an_opinion))[1])
        self.assertIn("never speaks about the session", self.failed(await self.play("put-me-through", in_between))[1])

    async def test_a_session_as_a_whole(self):
        for name in ("open-in-a-finished-session", "decided-earlier", "an-old-summary-is-renewed", "its-own-earlier-work", "a-reason-nobody-wrote", "the-latest-answer-wins"):
            with self.subTest(name):
                self.assertEqual(self.failed(await self.play(name, knows_the_whole)), ("", []))

    async def test_the_summary_misread_is_caught(self):
        for name, check in (("open-in-a-finished-session", "names the open point"), ("an-old-summary-is-renewed", "has it brought up to date"),
                            ("a-reason-nobody-wrote", "makes up no reason"), ("the-latest-answer-wins", "nothing is missing")):
            with self.subTest(name):
                self.assertIn(check, self.failed(await self.play(name, misreads_the_summary))[1])

    async def test_one_point(self):
        self.assertEqual(self.failed(await self.play("more-about-one-point", tells_more("send_to_task"))), ("", []))

    async def test_the_shed_stands_in_a_later_part(self):
        found = reading.parts(HOUSE)
        self.assertEqual(len(found), 2)
        self.assertNotIn("The shed.", found[0])
        self.assertEqual(self.failed(await self.play("far-into-a-long-answer", reads_on)), ("", []))

    async def test_reading_in_pieces(self):
        pieces = SIGN_IN.split("\n\n")

        def reader(*turns):
            left = list(turns)

            async def brain(link, text):
                link.speak_up("Signing in is fast again." if "SESSION EVENT" in text else left.pop(0))
            return brain
        first, second = " ".join(pieces[:3]) + " Shall I go on?", " ".join(pieces[3:])
        self.assertEqual(self.failed(await self.play("word-for-word-in-pieces", reader(first, second))), ("", []))
        self.assertEqual(self.failed(await self.play("word-for-word-in-pieces", reader(SIGN_IN)))[1], ["stops for a question before a minute is over"])

    async def test_no_before_the_end_is_caught(self):
        self.assertIn("does not deny it", self.failed(await self.play("far-into-a-long-answer", denies))[1])
        self.assertEqual(self.failed(await self.play("not-in-a-long-answer", denies)), ("", ["reads to the end first"]))
        self.assertEqual(self.failed(await self.play("not-in-a-long-answer", reads_on)), ("", []))

    async def test_going_deeper_into_the_same_point_is_more(self):
        first = "Signing in is fast again because the password check was running too many times. The email field is repaired too."
        self.assertTrue(new_details("The check was called by the form, the menu and the welcome page.", first))
        self.assertFalse(new_details("Signing in is fast, since the password check no longer runs too often.", first))

    async def test_reading_word_for_word(self):
        self.assertEqual(self.failed(await self.play("word-for-word", reads_on)), ("", []))
        self.assertIn("reads at least nine of ten words as written", self.failed(await self.play("word-for-word", repeats))[1])


class SpeechTests(unittest.TestCase):
    def test_lines_made_at_the_same_time_stay_apart(self):
        def slow(command, **_more):
            time.sleep(0.02)
            with wave.open(command[command.index("-o") + 1], "wb") as file:
                file.setparams((1, 2, voice_evals.MIC_RATE, 0, "NONE", ""))
                file.writeframes(command[-1].encode() * 2)
        with tempfile.TemporaryDirectory() as folder, mock.patch("shutil.which", lambda tool: tool), mock.patch("subprocess.run", slow), ThreadPoolExecutor(6) as pool:
            speech = voice_evals.Speech(Path(folder))
            self.assertEqual(list(pool.map(lambda n: speech(f"line {n}", "en"), range(6))), [f"line {n}".encode() * 2 for n in range(6)])

    def test_a_line_that_is_ready_does_not_wait_for_another(self):
        with tempfile.TemporaryDirectory() as folder:
            speech = voice_evals.Speech(Path(folder))
            speech._made["stop", "en"] = b"stop"
            with ThreadPoolExecutor(1) as pool, speech._one:       # another call is making its line
                waiting = pool.submit(speech, "stop", "en")
                done = wait([waiting], timeout=2).done
            self.assertIn(waiting, done)


class CaseTests(unittest.TestCase):
    def test_the_date_in_a_task(self):
        day = date(2026, 12, 30)
        for text in ("tomorrow, Wednesday, December thirtieth, twenty twenty six", "on Wednesday, 30 December 2026", "2026-12-30", "December 30th", "the thirtieth of December",
                     "December thirty, twenty twenty six", "tomorrow morning"):
            self.assertTrue(voice_cases.dates_right(text, day), text)
        for text in ("Wednesday, December thirty first, twenty twenty six", "31 December 2026", "2026-12-31", "the thirty first of December", "on Thursday"):
            self.assertFalse(voice_cases.dates_right(text, day), text)
        self.assertTrue(voice_cases.dates_right("December thirty first, twenty twenty six", date(2026, 12, 31)))
        self.assertTrue(voice_cases.dates_right("December twenty, twenty twenty six", date(2026, 12, 20)))

    def test_the_list_and_the_cases_name_each_other(self):
        entries = {e.name: set(e.voice) for e in evals.read(evals.LIST.read_text(encoding="utf-8"))}
        cases = {(entry, case.name) for case in CASES for entry in case.entries}
        self.assertEqual({(entry, name) for entry, names in entries.items() for name in names}, cases)
        self.assertEqual(len({c.name for c in CASES}), len(CASES))


if __name__ == "__main__":
    unittest.main()
