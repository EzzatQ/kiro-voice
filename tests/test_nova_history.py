"""The history measurement against a scripted Nova."""

import argparse
import base64
import json
import unittest
from unittest import mock

from backend.providers import link as links, nova
from tests.test_nova import FakeStream, text
from tools import nova_history


class Answering(FakeStream):
    """Answers each question it hears; `limit` is the most history it takes."""

    def __init__(self, limit):
        super().__init__()
        self.limit, self.loud, self.answers = limit, False, ["Bluebird.", "I do not know.", "It is 4817."]

    async def send(self, event):
        await super().send(event)
        if event.get("contentStart", {}).get("type") == "AUDIO" and sum(len(t.encode()) for _r, _i, t in self.texts()) > self.limit:
            self.q.put_nowait(RuntimeError("history too long"))
        if sound := event.get("audioInput"):
            loud = any(base64.b64decode(sound["content"]))
            if self.loud and not loud:
                for e in ({"audioOutput": {"content": base64.b64encode(bytes(4800)).decode()}}, *text("a", "ASSISTANT", self.answers.pop(0)),
                          {"usageEvent": {"details": {"delta": {"input": {"textTokens": 1000, "speechTokens": 20}}}}}):
                    self.q.put_nowait(e)
            self.loud = loud


class HistoryTests(unittest.IsolatedAsyncioTestCase):
    async def measure(self, shape, kb, limit=200_000):
        streams = []

        async def opener():
            streams.append(Answering(limit))
            return streams[-1]
        with mock.patch.object(nova, "VERDICT_SECONDS", 0.05), mock.patch.object(nova_history, "QUIET", 0.3):
            result = await nova_history.measure(shape, kb, links.Setup(lambda _l: "rules", []), lambda _t, _l: b"\1\1" * 1600, opener=opener)
        return result, streams[0]

    async def test_a_long_message_goes_in_pieces_and_facts_are_checked(self):
        result, stream = await self.measure("parts", 100)
        told = [t for role, _i, t in stream.texts() if role == "USER"]
        self.assertEqual((len(told), max(len(t.encode()) for t in told) < 50_000), (3, True))
        self.assertEqual("".join(told), "\n".join(nova_history.talk(100_000)))
        self.assertEqual((result.refused, result.recalled), ("", {"start": True, "middle": False, "end": True}))
        self.assertEqual(result.tokens, [{"input TEXT": 1000, "input AUDIO": 20}] * 3)
        self.assertEqual(len(result.first_sound), 3)

    async def test_turns_alternate_and_the_app_trims_as_before(self):
        trim = nova.trim_history
        _result, stream = await self.measure("turns", 100)
        roles = [role for role, _i, _t in stream.texts()][1:]
        self.assertEqual(roles, ["ASSISTANT" if i % 2 else "USER" for i in range(len(roles))])
        self.assertGreater(len(roles), 30)
        self.assertIs(nova.trim_history, trim)

    async def test_session_text_goes_in_its_marks(self):
        _result, stream = await self.measure("fenced", 100)
        told = "".join(t for role, _i, t in stream.texts() if role == "USER")
        self.assertTrue(told.startswith("<<<SESSION_DATA") and told.endswith("END_SESSION_DATA>>>"))
        self.assertIn(nova_history.HARSH[0], told)
        self.assertEqual([told.count(fact) for _w, fact, _q, _a in nova_history.FACTS], [1, 1, 1])

    async def test_the_whole_run_is_saved_step_by_step(self):
        async def opener():
            return Answering(200_000)
        args, saved = argparse.Namespace(aws_profile="work", region="us-east-1", kb=[0, 1], shapes=["parts", "turns"], read=True), []
        with mock.patch.object(nova, "VERDICT_SECONDS", 0.05), mock.patch.object(nova_history, "QUIET", 0.3):
            await nova_history.run(args, lambda _t, _l: b"\1\1" * 1600, lambda found: saved.append(json.loads(json.dumps(found))), opener=opener)
        self.assertEqual([len(found["history"]) for found in saved], [1, 2, 3, 3])
        self.assertEqual([(r["shape"], r["kb"]) for r in saved[-1]["history"]], [("parts", 0), ("parts", 1), ("turns", 1)])
        self.assertEqual((saved[0]["history"][0]["tokens"][0]["input TEXT"], saved[-1]["one_turn"]["tokens"]["input TEXT"]), (1000, 1000))

    def test_the_port_is_known_however_it_is_said(self):
        for said in ("It is 4817.", "Port four thousand eight hundred seventeen.", "Forty-eight seventeen."):
            self.assertRegex(said.lower(), nova_history.FACTS[2][3])

    async def test_a_refusal_is_the_result(self):
        result, _stream = await self.measure("parts", 210)
        self.assertIn("history too long", result.refused)
        self.assertEqual(result.recalled, {})

    async def test_reading_aloud(self):
        async def opener():
            stream = Answering(200_000)
            stream.answers = ["Sentence 1. The parser fails"]
            return stream
        with mock.patch.object(nova, "VERDICT_SECONDS", 0.05), mock.patch.object(nova_history, "QUIET", 0.3):
            got = await nova_history.read_aloud(links.Setup(lambda _l: "rules", []), lambda _t, _l: b"\1\1" * 1600, opener=opener)
        self.assertEqual((got["refused"], got["ends_with"], got["spoken_seconds"]), ("", "Sentence 1. The parser fails", 0.1))

    def test_every_size_holds_each_fact_once(self):
        for kb in (40, 210):
            for shape in ("parts", "turns"):
                text = " ".join(t for _r, t in nova_history.history(shape, kb * 1000))
                self.assertAlmostEqual(len(text) / 1000, kb, delta=1)
                self.assertEqual([text.count(fact) for _w, fact, _q, _a in nova_history.FACTS], [1, 1, 1])


if __name__ == "__main__":
    unittest.main()
