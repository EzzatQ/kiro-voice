import asyncio
import json
import unittest

from backend import personal
from backend.crew import CrewError
from backend.personal import Finder, ask, merged, read
from tools import personal_cases as cases

TEXT = "You: tell Dana Levi that the  heron-shop build is red\nThe voice: I told Dana."


def reply(*rows):
    return f"Here it is.\n\n[{personal.START}]\n{json.dumps(rows)}\n[{personal.END}]"


def entry(kind, *texts):
    return {"kind": kind, "texts": list(texts)}


class Reading(unittest.TestCase):
    def test_only_what_is_in_the_text_counts(self):
        rows = [entry("person", "Dana Levi", "dana", "Bob"), entry("project", "the heron-shop"), entry("spaceship", "red"),
                entry("other", "voice", "[email]", "x"), entry("place", "Paris")]
        self.assertEqual(read(reply(*rows), TEXT), [entry("person", "Dana Levi", "dana"), entry("project", "the heron-shop"),
                                                    entry("other", "red")])

    def test_a_code_block_is_fine_and_an_empty_list_too(self):
        self.assertEqual(read(f"[{personal.START}]\n```json\n[]\n```\n[{personal.END}]", TEXT), [])

    def test_anything_else_is_no_answer(self):
        for bad in ("", "There is nothing.", reply("Dana"), reply({"kind": "person"}), reply(entry("person", "Dana"))[:-30],
                    f"[{personal.START}]\n{{}}\n[{personal.END}]"):
            with self.subTest(bad):
                self.assertIsNone(read(bad, TEXT))

    def test_the_same_thing_in_two_parts_is_one(self):
        rows = [entry("person", "Dana Levi"), entry("person", "Omar"), entry("person", "Dana"), entry("person", "dana", "Dana Levi")]
        self.assertEqual(merged(rows), [entry("person", "Dana Levi", "Dana", "dana"), entry("person", "Omar")])

    def test_the_text_cannot_close_its_own_frame(self):
        first, second = ask("x", 1, 2), ask("x", 1, 2)
        self.assertNotEqual(first.splitlines()[-1], second.splitlines()[-1])
        self.assertEqual(first.splitlines()[-1], first.splitlines()[-3])


class Cases(unittest.TestCase):
    """The judge of tools/personal_cases.py, with written answers. What a model finds, only a model can show."""

    def test_the_judge(self):
        everything = [entry("other", forms[0]) for forms in cases.MUST]
        self.assertEqual(cases.judge(reply(*everything)), ([], [], []))
        self.assertEqual(cases.judge(reply(*everything[1:], entry("other", "Python"))), (["Miriam Kestrel"], ["Python"], []))
        self.assertEqual(cases.judge(reply(entry("person", "Miriam", "mkestrel", "Tobi"), *everything))[2], ["Miriam + Tobi"])
        self.assertIsNone(cases.judge("nothing"))
        self.assertTrue(all(line in cases.long_text() for line in cases.TEXT.splitlines()))
        self.assertEqual(len(cases.judge(reply())[0]), len(cases.MUST))


class FakeCrew:
    def __init__(self, *answers):
        self.answers, self.asked, self.stopped, self.total = list(answers), [], [], 0
        self.now = {}

    async def create_session(self, name, title, agent=""):
        return "s1"

    async def file_session(self, key, folder):
        raise CrewError("no folder")        # a small thing

    async def send_chat(self, key, text):
        self.asked.append(text)
        self.total += 2
        self.now = {"pending_approval": False, "needs_input": False, "running": False, "queue_len": 0, "still_working": False,
                    "last_role": "assistant", "last_error": "", "last_assistant": "", "total": self.total,
                    **self.answers.pop(0)}

    async def read_own(self, key, limit=12):
        return self.now

    async def stop_session(self, key):
        self.stopped.append(key)


class Searching(unittest.IsolatedAsyncioTestCase):
    async def run_with(self, parts, *answers):
        async def sleep(_seconds):
            await asyncio.sleep(0)
        self.crew = FakeCrew(*answers)
        self.finder = Finder(self.crew, sleep=sleep)
        self.addAsyncCleanup(self.finder.stop)
        self.assertEqual((await self.finder.start(parts))["state"], "working")

    async def finished(self):
        await self.finder._job
        return self.finder.view()

    async def test_every_part_is_read_and_a_bad_answer_is_asked_for_again(self):
        await self.run_with(["Dana Levi", "Dana and Omar"], {"last_assistant": "Sure!"},
                            {"last_assistant": reply(entry("person", "Dana Levi", "Dana"))},
                            {"last_assistant": reply(entry("person", "Dana"), entry("person", "Omar"))})
        self.assertEqual(await self.finished(), {"id": 1, "state": "done", "found": [
            entry("person", "Dana Levi", "Dana"), entry("person", "Omar")]})
        self.assertEqual(["Part 1 of 2" in a for a in self.crew.asked], [True, True, False])

    async def test_no_readable_answer_is_a_failure_and_not_an_empty_list(self):
        await self.run_with(["Dana"], {"last_assistant": "No."}, {"last_assistant": "Still no."})
        self.assertEqual((await self.finished())["state"], "failed")

    async def test_an_approval_is_told_and_waited_for(self):
        await self.run_with(["Dana"], {"pending_approval": True})
        while not self.finder.view().get("waits"):
            await asyncio.sleep(0)
        self.crew.now |= {"pending_approval": False, "last_assistant": reply()}
        self.assertEqual((await self.finished())["found"], [])

    async def test_a_slow_session_is_stopped(self):
        await self.run_with(["Dana"], {"running": True})
        self.assertIn("too long", (await self.finished())["error"])
        self.assertEqual(self.crew.stopped, ["s1"])

    async def test_cancel_stops_the_session(self):
        await self.run_with(["Dana"], {"running": True})
        while not self.crew.asked:
            await asyncio.sleep(0)
        await self.finder.stop()
        self.assertEqual((self.finder.view(), self.crew.stopped), ({"id": 1, "state": "idle"}, ["s1"]))
