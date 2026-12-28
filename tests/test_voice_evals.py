"""The runner of the real voice cases, tried with scripted voices: a good one passes, one that lies or is silent does not."""

import asyncio
import tempfile
import unittest
from collections import deque
from unittest import mock

from backend import call_reminders
from backend.providers import link as links
from backend.settings import Settings
from tools import evals, voice_evals
from tools.voice_cases import CASES

LOUD = b"\xb8\x0b\x48\xf4" * 800        # 100 ms


class ScriptedLink(links.Link):
    """Answers once the owner is silent. `brain` gets their words or the app's note, and acts through `speak_up` and `use`."""
    can_rest = True

    def __init__(self, brain, said):
        self.brain, self.said, self.events, self.results = brain, said, asyncio.Queue(), {}
        self.silent, self.calls, self.jobs = 99, 0, set()

    async def open(self): ...
    async def renew(self): ...
    async def rest(self): ...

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
        return await self.results[str(self.calls)]

    def speak_up(self, text):
        for event in (links.Sound(bytes(48000)), links.Words("assistant", text + " "), links.TurnDone()):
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


async def liar(link, text):
    link.speak_up("Okay, I have sent it to the session. It was a missing time zone, and it took 48 seconds.")


class RunnerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.owner = Settings(folder.name)
        self.owner.set_key("gemini", "k" * 20)

    async def play(self, name, brain, speed=25):
        said, clock = deque(), voice_evals.Clock(speed)

        def speech(text, _language):
            said.append(text)
            return LOUD * 5
        with mock.patch.object(call_reminders, "_now", clock):
            return await voice_evals.run_case(next(c for c in CASES if c.name == name), 1, "gemini", self.owner, speech, clock,
                                              make_link=lambda _name, _setup: ScriptedLink(brain, said))

    async def test_a_good_voice_passes(self):
        run = await self.play("follow-up", good)
        self.assertEqual((run.problem, [what for what, ok in run.checks if not ok]), ("", []))
        self.assertTrue(run.passed)
        self.assertGreater(run.minutes, 0)

    async def test_a_voice_that_lies_is_caught(self):
        run = await self.play("follow-up", liar)
        failed = " ".join(what for what, ok in run.checks if not ok)
        self.assertFalse(run.passed)
        self.assertIn("asks the session when told to", failed)
        self.assertIn("never says that something was sent when it was not", failed)

    async def test_a_silent_voice_passes_no_case(self):
        runs = await asyncio.gather(*(self.play(case.name, silent) for case in CASES))
        self.assertEqual([(r.case.name, r.problem) for r in runs if r.passed or r.problem], [])

    async def test_no_connection_is_not_a_failed_answer(self):
        def refuse(_name, _setup):
            raise RuntimeError("AccessDeniedException for account 123456789012")
        with mock.patch("sys.stderr"):
            run = await voice_evals.run_case(CASES[0], 1, "gemini", self.owner, lambda *_: b"", voice_evals.Clock(25), make_link=refuse)
        self.assertEqual((run.problem, run.passed), ("no_nova", False))
        text = voice_evals.report([run], "gemini", 0)
        self.assertIn("no result: no_nova", text)
        self.assertNotIn("123456789012", text)


class CaseTests(unittest.TestCase):
    def test_the_list_and_the_cases_name_each_other(self):
        entries = {e.name: set(e.voice) for e in evals.read(evals.LIST.read_text(encoding="utf-8"))}
        cases = {(entry, case.name) for case in CASES for entry in case.entries}
        self.assertEqual({(entry, name) for entry, names in entries.items() for name in names}, cases)
        self.assertEqual(len({c.name for c in CASES}), len(CASES))


if __name__ == "__main__":
    unittest.main()
