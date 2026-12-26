import base64
import json
import random
import struct
import unittest

from backend.providers.link import Call, Cut, Fault, Sound, TurnDone, Used, Words
from backend.providers.openai import OpenAILink, Upsampler, language_codes
from tests.fakes import KEY, Dialer, FakeSocket, Feed, events, setup

USER = "conversation.item.input_audio_transcription."
CREATED = {"type": "response.created", "response": {"id": "r1"}}
DONE = {"type": "response.done", "response": {"id": "r1", "status": "completed"}}
STARTED = {"type": "input_audio_buffer.speech_started"}
STOPPED = {"type": "input_audio_buffer.speech_stopped"}
ACTIVE = {"type": "error", "error": {"type": "invalid_request_error",
                                     "code": "conversation_already_has_active_response", "message": "busy"}}


def sound(response="r1", data="AQA="):
    return {"type": "response.output_audio.delta", "response_id": response, "item_id": "i", "delta": data}


def call(call_id="c1", arguments='{"text": "a"}'):
    return {"type": "response.function_call_arguments.done", "call_id": call_id, "name": "send",
            "arguments": arguments}


class Upsampling(unittest.TestCase):
    def test_values(self):
        out = Upsampler().feed(struct.pack("<5h", 0, 300, 600, -300, 0))
        self.assertEqual(struct.unpack("<6h", out), (0, 200, 400, 600, 0, -200))

    def test_full_scale(self):
        for level in (32767, -32768):
            out = Upsampler().feed(struct.pack("<3h", *[level] * 3))
            self.assertEqual(struct.unpack("<3h", out), (level,) * 3)

    def test_any_cut_gives_the_same(self):
        rng = random.Random(1)
        pcm = rng.randbytes(2002)
        whole = Upsampler().feed(pcm)
        self.assertEqual(len(whole), 3000)
        for _ in range(20):
            up, out, at = Upsampler(), b"", 0
            while at < len(pcm):
                size = rng.randint(1, 90)
                out += up.feed(pcm[at:at + size])
                at += size
            self.assertEqual(out, whole)


class OpenAI(unittest.IsolatedAsyncioTestCase):
    async def start(self, *sockets, **changes):
        self.socket = sockets[0] if sockets else FakeSocket()
        self.dial = Dialer(*(sockets or (self.socket,)))
        self.link = OpenAILink(setup(**changes), self.dial)
        await self.link.open()
        self.feed = Feed(self.link, self.socket)
        return self.link

    async def read(self, *messages):
        return await events(await self.start(), self.socket, *messages)

    def asked(self):
        return self.socket.kinds().count("response.create")

    def test_language_codes(self):
        self.assertEqual(language_codes(("pl-PL", "en-US", "en-GB", "yue-HK", "de", "fr", "es")),
                         ["pl", "en", "de", "fr"])

    async def test_session(self):
        await self.start(also_spoken=("pl-PL",))
        pcm = {"type": "audio/pcm", "rate": 24000}
        self.assertEqual(self.socket.sent, [{"type": "session.update", "session": {
            "type": "realtime", "output_modalities": ["audio"], "instructions": "Speak en-US.",
            "tools": [
                {"type": "function", "name": "send", "description": "Send it",
                 "parameters": {"type": "object", "properties": {"text": {"type": "string"}}}},
                {"type": "function", "name": "status", "description": "Look",
                 "parameters": {"type": "object", "properties": {}}}],
            "tool_choice": "auto", "reasoning": {"effort": "minimal"},
            "audio": {
                "input": {"format": pcm,
                          "transcription": {"model": "gpt-live-transcribe", "languages": ["en", "pl"]},
                          "turn_detection": {"type": "server_vad", "create_response": True,
                                             "interrupt_response": True}},
                "output": {"format": pcm, "voice": "marin"}}}}])
        self.assertEqual(self.dial.calls, [("wss://api.openai.com/v1/realtime?model=gpt-realtime-2.1",
                                            {"Authorization": f"Bearer {KEY}"})])

    async def test_no_languages_field_when_empty(self):
        await self.start(language="yue-HK")
        self.assertEqual(self.socket.sent[0]["session"]["audio"]["input"]["transcription"],
                         {"model": "gpt-live-transcribe"})

    async def test_sending(self):
        link = await self.start()
        await link.hear(struct.pack("<3h", 0, 300, 600))
        await link.hear(b"\0")
        await link.note("news")
        await link.answer("c9", "send", {"ok": True})
        await link.answer("c8", "send", "plain")
        self.assertEqual(await link.speak("pl-PL"), "hint+instructions")
        self.assertEqual(self.socket.sent[1:], [
            {"type": "input_audio_buffer.append",
             "audio": base64.b64encode(struct.pack("<3h", 0, 200, 400)).decode()},
            {"type": "conversation.item.create", "item": {"type": "message", "role": "user", "content": [
                {"type": "input_text", "text": "news"}]}},
            {"type": "conversation.item.create", "item": {"type": "function_call_output", "call_id": "c9",
                                                          "output": '{"ok": true}'}},
            {"type": "conversation.item.create", "item": {"type": "function_call_output", "call_id": "c8",
                                                          "output": "plain"}},
            {"type": "session.update", "session": {"type": "realtime", "instructions": "Speak pl-PL.", "audio": {
                "input": {"transcription": {"model": "gpt-live-transcribe", "languages": ["pl"]}}}}},
        ])

    async def test_sound_and_captions(self):
        got = await self.read(
            CREATED, sound(), sound(data="*"), sound(data=None),
            {"type": "response.output_audio_transcript.delta", "response_id": "r1", "item_id": "i" * 81,
             "delta": "hello"})
        self.assertEqual(got, [Sound(b"\1\0"), Words("assistant", "hello", item="i" * 80)])

    async def test_owner_captions(self):
        got = await self.read(
            {"type": USER + "delta", "item_id": "a", "delta": "one"},
            {"type": USER + "delta", "item_id": "b", "delta": "other"},
            {"type": USER + "delta", "item_id": "a", "delta": " two"},
            {"type": USER + "completed", "item_id": "a", "transcript": "One two."},
            {"type": USER + "delta", "item_id": "a", "delta": " late"},
            {"type": USER + "completed", "item_id": "b", "transcript": ""})
        self.assertEqual(got, [
            Words("user", "one", whole=True, item="a"), Words("user", "other", whole=True, item="b"),
            Words("user", "one two", whole=True, item="a"), Words("user", "One two.", True, True, "a")])

    async def test_only_32_open_captions(self):
        got = await self.read(*({"type": USER + "delta", "item_id": str(n), "delta": "x"} for n in range(33)),
                              {"type": USER + "delta", "item_id": "1", "delta": "y"},
                              {"type": USER + "delta", "item_id": "0", "delta": "y"})
        self.assertEqual([event.text for event in got[-2:]], ["xy", "y"])

    async def test_failed_transcription(self):
        got = await self.read(
            {"type": USER + "failed", "error": {"code": "audio_unintelligible"}},
            {"type": USER + "failed", "error": {"type": "t" * 61, "code": "c" * 61, "message": "private words"}})
        self.assertEqual(got, [Fault(f"transcription failed: {'t' * 60} {'c' * 60}")])

    async def test_calls(self):
        got = await self.read(call(), call(), call("c2", '{"text": "a'), call("c3", "[1]"), call("c4", None),
                              call("", "{}"))
        self.assertEqual(got, [Call("c1", "send", {"text": "a"})])

    async def test_response_done(self):
        got = await self.read({"type": "response.done", "response": {
            "status": "failed", "usage": {"total_tokens": 3},
            "status_details": {"error": {"type": "server_error", "code": "x", "message": "private words"}}}})
        self.assertEqual(got, [Used({"total_tokens": 3}), Fault("response failed: server_error x"), TurnDone()])

    async def test_repeated_events_are_ignored(self):
        first = sound() | {"event_id": "e0"}
        others = [{"type": "x", "event_id": f"n{n}"} for n in range(511)]
        self.assertEqual(await self.read(first, *others, first), [Sound(b"\1\0")])
        self.assertEqual(len(await self.read(first, *others, {"type": "x", "event_id": "n"}, first)), 2)

    async def test_interruption_drops_late_output_of_that_response(self):
        caption = {"type": "response.output_audio_transcript.delta", "response_id": "r1", "delta": "late"}
        got = await self.read(CREATED, sound(), STARTED, sound(), caption, sound("r2"))
        self.assertEqual(got, [Sound(b"\1\0"), Cut(), Sound(b"\1\0")])

    async def test_error(self):
        got = await self.read({"type": "error", "error": {"type": "t", "code": "c", "message": "m" * 151}},
                              {"type": "error", "error": {"type": "t", "message": "x" * 145 + KEY}}, {"type": "error"})
        self.assertEqual(got[0], Fault("t c: " + "m" * 150))
        self.assertNotIn(KEY[:6], got[1].message)
        self.assertIsInstance(got[2], Fault)

    async def test_refused_hint_is_switched_off_for_good(self):
        refusal = {"type": "error", "error": {"type": "invalid_request_error", "message": "no",
                                              "param": "session.audio.input.transcription.languages"}}
        second = FakeSocket()
        link = await self.start(FakeSocket(), second)
        self.assertEqual(await self.feed.read(refusal), [])
        expected = json.loads(json.dumps(self.socket.sent[0]))
        del expected["session"]["audio"]["input"]["transcription"]["languages"]
        self.assertEqual(self.socket.sent[1:], [expected])
        self.assertEqual(len(await self.feed.read(refusal)), 1)
        self.assertEqual(len(self.socket.sent), 2)
        self.assertEqual(await link.speak("pl-PL"), "instructions")
        await link.renew()
        self.assertNotIn("languages", second.sent[0]["session"]["audio"]["input"]["transcription"])

    async def test_refused_hint_of_a_language_change(self):
        link = await self.start()
        await link.speak("pl-PL")
        await self.feed.read({"type": "error", "error": {"param": "language"}})
        self.assertEqual(self.socket.sent[-1]["session"], {
            "type": "realtime", "instructions": "Speak pl-PL.",
            "audio": {"input": {"transcription": {"model": "gpt-live-transcribe"}}}})

    # When to ask for the next answer

    async def test_quiet_with_nothing_to_say(self):
        link = await self.start()
        await link.quiet()
        await link.note("news")
        self.assertEqual(self.asked(), 0)
        await link.quiet()
        await link.quiet()
        self.assertEqual(self.asked(), 1)

    async def test_all_calls_must_be_answered(self):
        link = await self.start()
        await self.feed.read(CREATED, call("c1", ""), call("c2", {"text": "b"}), DONE)
        await link.answer("c1", "send", "")
        await link.quiet()
        self.assertEqual(self.asked(), 0)
        await link.answer("c2", "send", "")
        await link.quiet()
        self.assertEqual(self.asked(), 1)

    async def test_waits_for_the_open_response(self):
        link = await self.start()
        await self.feed.read(CREATED)
        await link.note("news")
        await link.quiet()
        self.assertEqual(self.asked(), 0)
        self.socket.give(DONE)
        self.assertEqual(await self.feed.next(), TurnDone())
        self.assertEqual(self.asked(), 1)       # asked before the event was handed on

    async def test_an_asked_response_counts_as_open(self):
        link = await self.start()
        await link.note("one")
        await link.quiet()
        await link.note("two")
        await link.quiet()
        self.assertEqual(self.asked(), 1)
        await self.feed.read(CREATED, DONE)
        self.assertEqual(self.asked(), 2)

    async def test_new_sound_needs_a_new_quiet(self):
        link = await self.start()
        await self.feed.read(CREATED)
        await link.note("news")
        await link.quiet()
        await self.feed.read(sound(), DONE)
        self.assertEqual(self.asked(), 0)
        await link.quiet()
        self.assertEqual(self.asked(), 1)

    async def test_owner_speaking(self):
        link = await self.start()
        await self.feed.read(STARTED)
        await link.note("news")
        await link.quiet()
        self.assertEqual(self.asked(), 0)
        await self.feed.read(STOPPED)
        await link.quiet()
        self.assertEqual(self.asked(), 0)       # the server answers by itself

    async def test_refused_because_a_response_is_active(self):
        link = await self.start()
        await link.note("news")
        await link.quiet()
        self.assertEqual(await self.feed.read(ACTIVE), [])
        self.assertEqual(self.asked(), 1)
        await self.feed.read(DONE)
        self.assertEqual(self.asked(), 2)

    async def test_another_error_does_not_block_the_next_question(self):
        link = await self.start()
        await link.note("one")
        await link.quiet()
        await self.feed.read({"type": "error", "error": {"code": "x"}})
        await link.note("two")
        await link.quiet()
        self.assertEqual(self.asked(), 2)

    async def test_renew_starts_afresh(self):
        second = FakeSocket()
        link = await self.start(FakeSocket(), second)
        await self.feed.read(CREATED, call("c1"))
        await link.note("news")
        await link.hear(b"\1\0\1\0")
        await link.renew()
        await link.answer("c1", "send", "nobody waits for this")
        await link.quiet()
        self.assertEqual(second.kinds(), ["session.update"])
        await link.hear(struct.pack("<3h", 0, 0, 0))
        self.assertEqual(second.sent[-1]["audio"], base64.b64encode(bytes(6)).decode())
        second.give(sound())
        self.assertEqual(await self.feed.next(), Sound(b"\1\0"))
