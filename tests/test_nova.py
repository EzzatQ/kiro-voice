"""The Nova adapter against a scripted Bedrock stream. Event shapes follow the Nova user guide."""
import asyncio
import base64
import json
import unittest
from unittest import mock

from backend.reading import PART
from backend.providers import link, nova
from backend.providers.nova import NovaLink, RENEW_AFTER, RENEW_LATEST, SILENCE_FRAME, trim_history


class FakeStream:
    def __init__(self):
        self.sent, self.closed, self.q = [], False, asyncio.Queue()

    async def send(self, event):
        self.sent.append(event)

    async def receive(self):
        while True:
            event = await self.q.get()
            if event is None:
                return
            if isinstance(event, Exception):
                raise event
            yield event

    async def close(self):
        self.closed = True

    def kinds(self):
        return [next(iter(e)) for e in self.sent]

    def texts(self):
        roles = {e["contentStart"]["contentName"]: e["contentStart"] for e in self.sent if "contentStart" in e}
        return [(roles[e["textInput"]["contentName"]]["role"], roles[e["textInput"]["contentName"]]["interactive"], e["textInput"]["content"])
                for e in self.sent if "textInput" in e]


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def text(cid, role, content, stage="FINAL"):
    return [{"contentStart": {"contentId": cid, "type": "TEXT", "role": role,
                              "additionalModelFields": json.dumps({"generationStage": stage})}},
            {"textOutput": {"contentId": cid, "content": content}},
            {"contentEnd": {"contentId": cid, "type": "TEXT", "stopReason": "PARTIAL_TURN"}}]


def setUpModule():
    quick = mock.patch.object(nova, "VERDICT_SECONDS", 0.01)
    quick.start()
    unittest.addModuleCleanup(quick.stop)


class NovaTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.streams, self.clock, self.prompt = [], Clock(), "first prompt"

        async def opener():
            self.streams.append(FakeStream())
            return self.streams[-1]
        tools = [{"name": "start_task", "description": "d", "parameters": {"type": "object", "properties": {}}}]
        self.p = NovaLink(link.Setup(lambda lang: self.prompt, tools), opener=opener, clock=self.clock, tick=0.005)
        await self.p.open()

    async def asyncTearDown(self):
        await self.p.close()

    async def feed(self, *events):
        for e in events:
            self.streams[-1].q.put_nowait(e)

    async def next(self):
        return await asyncio.wait_for(anext(self._gen()), 1)

    def _gen(self):
        if not hasattr(self, "g"):
            self.g = self.p.stream()
        return self.g

    async def test_opening_order_and_settings(self):
        s = self.streams[0]
        self.assertEqual(s.kinds()[:6], ["sessionStart", "promptStart", "contentStart", "textInput", "contentEnd", "contentStart"])
        self.assertEqual(s.sent[0]["sessionStart"]["turnDetectionConfiguration"], {"endpointingSensitivity": "LOW"})
        tool = s.sent[1]["promptStart"]["toolConfiguration"]["tools"][0]["toolSpec"]
        self.assertEqual(json.loads(tool["inputSchema"]["json"])["type"], "object")
        self.assertEqual(s.sent[5]["contentStart"]["type"], "AUDIO")
        self.assertEqual(s.texts()[0], ("SYSTEM", False, "first prompt"))

    async def test_an_answer_becomes_events_and_a_preview_is_not_a_caption(self):
        await self.feed(*text("u", "USER", "find a flight"), *text("s", "ASSISTANT", "On it, I will", "SPECULATIVE"),
                        {"contentStart": {"contentId": "a", "type": "AUDIO", "role": "ASSISTANT"}},
                        {"audioOutput": {"contentId": "a", "content": base64.b64encode(b"\1\2").decode()}},
                        {"toolUse": {"toolUseId": "x", "toolName": "start_task", "content": '{"title": "Flight"}'}},
                        *text("f", "ASSISTANT", "On it."), {"contentEnd": {"contentId": "a", "type": "AUDIO", "stopReason": "END_TURN"}})
        got = [await self.next() for _ in range(6)]
        self.assertEqual([type(e) for e in got], [link.Words, link.Planned, link.Sound, link.Call, link.Words, link.TurnDone])
        self.assertEqual((got[0].role, got[0].text.strip()), ("user", "find a flight"))
        self.assertEqual(got.pop(1).text, "On it, I will")
        self.assertEqual(got[2].args, {"title": "Flight"})
        self.assertEqual(got[3].text.strip(), "On it.")

    def sound(self, id_="a", pcm=b"\1\2"):
        return {"audioOutput": {"contentId": id_, "content": base64.b64encode(pcm).decode()}}

    async def test_the_rest_of_an_interrupted_answer_is_not_played(self):
        cut = {"contentEnd": {"contentId": "a", "type": "AUDIO", "stopReason": "INTERRUPTED"}}
        await self.feed(self.sound(), cut, self.sound(), *text("s", "ASSISTANT", "And then", "SPECULATIVE"), self.sound("b"), *text("u", "USER", "stop"), self.sound("c", b"\3\4"))
        got = [await self.next() for _ in range(4)]
        self.assertEqual([type(e) for e in got], [link.Sound, link.Cut, link.Words, link.Sound])
        self.assertEqual(got[3].pcm, b"\3\4")

    async def test_the_new_answer_is_played_when_its_question_came_before_the_interruption(self):
        cut = {"contentEnd": {"contentId": "a", "type": "AUDIO", "stopReason": "INTERRUPTED"}}
        await self.feed(self.sound(), *text("u", "USER", "stop"), cut, self.sound("b"))
        self.assertEqual([type(await self.next()) for _ in range(4)], [link.Sound, link.Words, link.Cut, link.Sound])

    async def test_an_interruption_without_words_mutes_nobody_for_long(self):
        cut = {"contentEnd": {"contentId": "a", "type": "AUDIO", "stopReason": "INTERRUPTED"}}
        await self.feed(self.sound(), cut)
        self.assertEqual([type(await self.next()) for _ in range(2)], [link.Sound, link.Cut])
        await self.p.note("news")
        await self.feed(self.sound("b"))
        self.assertIsInstance(await self.next(), link.Sound)
        await self.feed(cut)
        self.assertIsInstance(await self.next(), link.Cut)
        self.clock.now += 6
        await self.feed(self.sound("c"))
        self.assertIsInstance(await self.next(), link.Sound)

    async def test_both_interruption_signals(self):
        await self.feed({"contentEnd": {"contentId": "a", "type": "AUDIO", "stopReason": "INTERRUPTED"}},
                        *text("i", "ASSISTANT", '{ "interrupted" : true }'))
        self.assertIsInstance(await self.next(), link.Cut)
        self.assertIsInstance(await self.next(), link.Cut)

    async def test_tool_result_and_app_note_are_complete_blocks(self):
        await self.p.answer("x", "start_task", {"task_id": "t1"})
        await self.p.note("[SESSION EVENT] done")
        s = self.streams[0]
        i = s.kinds().index("toolResult")
        self.assertEqual(s.sent[i - 1]["contentStart"]["toolResultInputConfiguration"]["toolUseId"], "x")
        self.assertEqual(json.loads(s.sent[i]["toolResult"]["content"]), {"task_id": "t1"})
        self.assertIn(("USER", True, "[SESSION EVENT] done"), s.texts())

    async def test_silence_keeps_a_quiet_microphone_open(self):
        self.clock.now = 1.0
        await asyncio.sleep(0.03)
        frames = [e["audioInput"]["content"] for e in self.streams[0].sent if "audioInput" in e]
        self.assertIn(base64.b64encode(SILENCE_FRAME).decode(), frames)

    async def test_renewal_waits_for_a_quiet_moment_then_carries_the_thread(self):
        await self.feed(*text("u", "USER", "find a flight"), *text("f", "ASSISTANT", "On it."),
                        {"audioOutput": {"contentId": "a", "content": ""}})
        for _ in range(3):
            await self.next()
        self.clock.now = RENEW_AFTER + 1
        await asyncio.sleep(0.03)
        self.assertTrue(self.p._events.empty(), "must not renew while the voice is answering")
        await self.feed({"contentEnd": {"contentId": "a", "type": "AUDIO", "stopReason": "END_TURN"}})
        self.assertIsInstance(await self.next(), link.TurnDone)
        self.assertIsInstance(await self.next(), link.Leaving)
        self.prompt = "prompt with the current task list"
        await self.p.renew()
        old, new = self.streams
        self.assertEqual(new.texts(), [("SYSTEM", False, self.prompt), ("USER", False, "find a flight"), ("ASSISTANT", False, "On it.")])
        self.assertEqual(old.kinds()[-3:], ["contentEnd", "promptEnd", "sessionEnd"])
        self.assertTrue(old.closed)
        await self.p.hear(b"\0\0")
        self.assertEqual(new.kinds()[-1], "audioInput")

    async def test_each_conversation_keeps_its_own_history(self):
        await self.feed(*text("u", "USER", "find a flight"))
        await self.next()
        self.prompt, self.p.setup.voice = "as the Bot", "amy"
        await self.p.change("bot")
        self.assertEqual(self.streams[1].texts(), [("SYSTEM", False, "as the Bot")])
        self.assertIn('"voiceId": "amy"', json.dumps(self.streams[1].sent))
        await self.feed(*text("v", "USER", "how high is it"))
        await self.next()
        await self.p.change("")
        self.assertEqual([t for r, _, t in self.streams[2].texts() if r != "SYSTEM"], ["find a flight"])
        await self.p.change("bot")
        self.assertEqual([t for r, _, t in self.streams[3].texts() if r != "SYSTEM"], ["how high is it"])

    async def test_a_goodbye_is_not_carried_over_to_the_next_visit(self):
        await self.p.change("bot")
        kept = [("USER", "how high is it"), ("ASSISTANT", "330 metres.")]
        bye = [("USER", "back to"), ("USER", "kiro voice")]
        told = ("USER", "[SESSION EVENT] Result of send_to_task: call put_through")
        for after in ([], [("ASSISTANT", "One moment.")], [told], [told, ("ASSISTANT", "One moment.")]):
            self.p._history = [*kept, *bye, *after]
            self.p.forget("back to  kiro voice")
            self.assertEqual(self.p._history, kept)
        for other in ([*bye, ("USER", "and how old")], [("USER", "back"), ("ASSISTANT", "Hi."), ("USER", "how old is it")]):
            self.p._history = [*kept, *other]
            self.p.forget("back to kiro voice")
            self.assertEqual(self.p._history, [*kept, *other], "other words came last")
        self.p._history = [*kept, *bye]
        self.p.forget("back to kiro voice")
        await self.p.change("")
        await self.p.change("bot")
        self.assertEqual([t for r, _, t in self.streams[-1].texts() if r != "SYSTEM"], ["how high is it", "330 metres."])

    async def test_rest_closes_the_connection_and_the_next_one_knows_the_thread(self):
        await self.feed(*text("u", "USER", "find a flight"), *text("f", "ASSISTANT", "On it."))
        for _ in range(2):
            await self.next()
        await self.p.rest()
        self.assertTrue(self.p.can_rest)
        self.assertEqual(self.streams[0].kinds()[-1], "sessionEnd")
        self.clock.now = 1000.0
        await asyncio.sleep(0.03)
        await self.p.hear(b"\0\0")
        self.assertEqual(len(self.streams), 1)
        await self.p.renew()
        self.assertEqual([t for r, _, t in self.streams[1].texts() if r != "SYSTEM"], ["find a flight", "On it."])

    async def test_renewal_happens_anyway_before_the_connection_dies(self):
        self.p._answering = True
        self.clock.now = RENEW_LATEST + 1
        self.assertIsInstance(await self.next(), link.Leaving)

    async def test_speech_during_a_renewal_is_not_lost(self):
        gate = asyncio.Event()
        plain = self.p._open_stream

        async def slow():
            await gate.wait()
            return await plain()
        self.p._open_stream = slow
        job = asyncio.create_task(self.p.renew())
        await asyncio.sleep(0)
        await self.p.hear(b"\7\7")
        gate.set()
        await job
        self.assertEqual(self.streams[1].sent[-1]["audioInput"]["content"], base64.b64encode(b"\7\7").decode())

    async def test_news_during_a_renewal_goes_to_the_next_connection(self):
        gate, plain = asyncio.Event(), self.p._open_stream

        async def slow():
            await gate.wait()
            return await plain()
        self.p._open_stream = slow
        job = asyncio.create_task(self.p.renew())
        await asyncio.sleep(0)
        news = asyncio.create_task(self.p.note("[SESSION EVENT] done"))
        await asyncio.sleep(0.02)
        gate.set()
        await asyncio.gather(job, news)
        self.assertNotIn(("USER", True, "[SESSION EVENT] done"), self.streams[0].texts())
        self.assertIn(("USER", True, "[SESSION EVENT] done"), self.streams[1].texts())

    async def test_no_renewal_right_after_news_and_the_answer_is_carried_over(self):
        self.clock.now = RENEW_AFTER - 1
        await self.p.note("[SESSION EVENT] the build is green")
        self.clock.now = RENEW_AFTER + 1
        await asyncio.sleep(0.03)
        self.assertTrue(self.p._events.empty(), "the answer to the news is about to start")
        self.clock.now = RENEW_AFTER + nova.SETTLE_SECONDS
        self.assertIsInstance(await self.next(), link.Leaving)
        await self.p.renew()
        self.assertIn(("USER", False, "[SESSION EVENT] the build is green"), self.streams[1].texts())

    async def test_a_tool_result_for_the_previous_connection_arrives_as_a_note(self):
        await self.feed({"toolUse": {"toolUseId": "x", "toolName": "read_result", "content": "{}"}})
        self.assertIsInstance(await self.next(), link.Call)
        self.clock.now = RENEW_AFTER + 1
        await asyncio.sleep(0.03)
        self.assertTrue(self.p._events.empty(), "no renewal while a tool call is open")
        await self.p.renew()
        await self.p.answer("x", "read_result", {"text": "green"})
        self.assertNotIn("toolResult", self.streams[1].kinds())
        self.assertIn("green", self.streams[1].texts()[-1][2])

    async def test_a_part_of_an_answer_is_remembered_whole_in_any_script(self):
        await self.feed({"toolUse": {"toolUseId": "x", "toolName": "read_result", "content": "{}"}})
        await self.next()
        await self.p.answer("x", "read_result", {"status": "done", "text": "א" * PART + " end"})
        self.clock.now = RENEW_AFTER + 1
        await self.p.renew()
        self.assertTrue(any("א" * PART + " end" in text for _role, _live, text in self.streams[1].texts()))

    async def test_a_dead_connection_is_reported_once(self):
        await self.feed(RuntimeError("The model timed out"))
        first, second = await self.next(), await self.next()
        self.assertIn("The model timed out", first.message)
        self.assertIsInstance(second, link.Ended)


class ContentFilterTests(unittest.IsolatedAsyncioTestCase):
    """Nova refuses a whole call over one word in its opening text."""
    PROMPT = "Rules: be kind.\n<<<SESSION_DATA\nCloned the repo. Badword.\nEND_SESSION_DATA>>>\nTasks: none"

    async def start(self, refuses, history=()):
        self.streams = []

        class Filtering(FakeStream):
            async def send(self, event):
                await super().send(event)
                text = event.get("textInput", {}).get("content", "")
                if refuses in text:
                    self.q.put_nowait(ValueError("Error 1 : This request has been blocked by our content filters."))

        async def opener():
            self.streams.append(Filtering())
            return self.streams[-1]
        p = NovaLink(link.Setup(lambda _l: self.PROMPT, []), opener=opener)
        p._history = list(history)
        self.addAsyncCleanup(p.close)
        await p.open()
        return p

    async def test_the_known_word_is_reworded_only_in_the_opening_text(self):
        p = await self.start("Cloned")
        self.assertEqual(len(self.streams), 1)
        self.assertIn("copied the repo. Badword.", self.streams[0].texts()[0][2])
        await p.note("clone it")
        self.assertEqual(self.streams[0].texts()[-1][2], "clone it")

    def test_every_refused_form_is_reworded(self):
        forms = ("clone clones cloned cloning cloneable git-clone CloneSet mimic mimics mimicking imitate imitates imitation imitating "
                 "impersonate impersonates impersonating impersonation deepfake deepfakes deep fake")  # each one refused live
        self.assertNotRegex(nova.opening_text(forms, True).lower(), r"\b(clon|mimic|imitat|impersonat|deep ?fake)")
        self.assertEqual(nova.opening_text("cyclone, clone it, it mimics", True), "cyclone, copy it, it copies")

    async def test_an_unknown_word_costs_the_background_not_the_call(self):
        p = await self.start("Badword", [("USER", "hello")])
        first, second = self.streams
        self.assertTrue(first.closed)
        self.assertEqual([t[2] for t in second.texts()], ["Rules: be kind.\n(left out)\nTasks: none", "hello"])
        note = await asyncio.wait_for(anext(p.stream()), 1)
        self.assertIn("runs without the briefing", note.message)
        self.assertTrue(p._events.empty(), "the refused connection must not end the call")

    async def test_refused_history_is_dropped_last(self):
        await self.start("hello", [("USER", "hello")])
        self.assertEqual([len(s.texts()) for s in self.streams], [2, 2, 1])

    async def test_when_even_the_rules_are_refused_the_call_says_why(self):
        with self.assertRaisesRegex(RuntimeError, "content filters"):
            await self.start("Rules")
        self.assertTrue(all(s.closed for s in self.streams))


class HangingCloseTests(unittest.IsolatedAsyncioTestCase):
    async def test_end_call_returns_when_the_connection_never_closes(self):

        class Stuck(FakeStream):
            async def close(self):
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    await asyncio.sleep(0.2)  # ignores being cancelled for a while, as a native library can

        async def opener():
            return Stuck()
        p = NovaLink(link.Setup(lambda _l: "x", []), opener=opener)
        await p.open()
        with mock.patch.object(nova, "CLOSE_SECONDS", 0.02):
            await asyncio.wait_for(p.close(), 0.15)


class HistoryTests(unittest.TestCase):
    def test_starts_with_the_person_joins_neighbours_and_fits(self):
        self.assertEqual(trim_history([("ASSISTANT", "hi"), ("USER", "a"), ("USER", "b"), ("ASSISTANT", "c")]),
                         [("USER", "a b"), ("ASSISTANT", "c")])
        half = nova.HISTORY_BYTES // 2
        big = trim_history([("USER", "x" * half), ("ASSISTANT", "y" * half), ("USER", "z" * 100)])
        self.assertEqual(big, [("USER", "z" * 100)])
