import unittest

from backend.providers.grok import GrokLink, language_hint
from backend.providers.link import Call, Cut, Fault, Sound, TurnDone, Used, Words
from tests.fakes import KEY, Dialer, FakeSocket, Feed, events, setup

USER = "conversation.item.input_audio_transcription."


def audio(hint=""):
    return {"input": {"format": {"type": "audio/pcm", "rate": 16000}, "transport": "binary",
                      "transcription": {"model": "grok-transcribe"} | ({"language_hint": hint} if hint else {})},
            "output": {"format": {"type": "audio/pcm", "rate": 24000}, "transport": "binary"}}


class Grok(unittest.IsolatedAsyncioTestCase):
    async def start(self, *sockets, **changes):
        self.socket = sockets[0] if sockets else FakeSocket()
        self.dial = Dialer(*(sockets or (self.socket,)))
        link = GrokLink(setup(**changes), self.dial)
        await link.open()
        return link

    async def read(self, *messages):
        return await events(await self.start(), self.socket, *messages)

    def test_language_hint(self):
        self.assertEqual([language_hint(tag) for tag in ("en-US", "pt-BR", "de", "pl-PL", "es-AR")],
                         ["en", "pt-BR", "de", "", ""])

    async def test_session(self):
        await self.start(tools=[])
        self.assertEqual(self.socket.sent, [{"type": "session.update", "session": {
            "instructions": "Speak en-US.", "voice": "eve", "turn_detection": {"type": "server_vad"}, "tools": [],
            "reasoning": {"effort": "none"}, "resumption": {"enabled": True}, "audio": audio("en")}}])
        self.assertEqual(self.dial.calls, [("wss://api.x.ai/v1/realtime?model=grok-voice-3.0",
                                            {"Authorization": f"Bearer {KEY}"})])

    async def test_sending(self):
        link = await self.start()
        await link.hear(b"\1\2")
        await link.note("news")
        await link.answer("c1", "send", {"ok": True})
        self.assertEqual(await link.speak("de-DE"), "hint+instructions")
        self.assertEqual(await link.speak("pl-PL"), "instructions")
        self.assertEqual(self.socket.sent[1:], [
            b"\1\2",
            {"type": "conversation.item.create", "item": {"type": "message", "role": "user", "content": [
                {"type": "input_text", "text": "news"}]}},
            {"type": "conversation.item.create", "item": {"type": "function_call_output", "call_id": "c1",
                                                          "output": '{"ok": true}'}},
            {"type": "session.update", "session": {"instructions": "Speak de-DE.", "audio": audio("de")}},
            {"type": "session.update", "session": {"instructions": "Speak pl-PL."}},
        ])

    async def test_events(self):
        done = {"type": "response.function_call_arguments.done", "name": "send"}
        got = await self.read(
            b"\1\0", b"",
            {"type": "input_audio_buffer.speech_started"},
            {"type": "response.output_audio_transcript.delta", "delta": "a", "item_id": "i"},
            {"type": "response.audio_transcript.delta", "delta": "b"},
            {"type": USER + "updated", "item_id": "u", "transcript": "hel"},
            {"type": USER + "completed", "item_id": "u", "transcript": "hello"},
            done | {"call_id": "1", "arguments": '{"text": "x"}'},
            done | {"call_id": "2", "arguments": "{"},
            done | {"call_id": "3", "arguments": {"text": "y"}},
            {"type": "response.done", "response": {"usage": {"total_tokens": 1}}},
            {"type": "response.done"},
            {"type": "error", "error": {"message": "m" * 201}},
            {"type": "error"})
        self.assertEqual(got[:-1], [
            Sound(b"\1\0"), Cut(), Words("assistant", "a"), Words("assistant", "b"),
            Words("user", "hel", whole=True, item="u"), Words("user", "hello", True, True, "u"),
            Call("1", "send", {"text": "x"}), Call("2", "send", {}), Call("3", "send", {"text": "y"}),
            Used({"total_tokens": 1}), TurnDone(), TurnDone(), Fault("m" * 200)])
        self.assertIsInstance(got[-1], Fault)

    async def test_asks_after_the_calls_and_the_quiet(self):
        link = await self.start()
        feed = Feed(link, self.socket)
        await feed.read({"type": "response.function_call_arguments.done", "call_id": "1", "name": "send"},
                        {"type": "response.done"})
        await link.note("news")
        await link.quiet()
        self.assertNotIn("response.create", self.socket.kinds())
        await link.answer("1", "send", "")
        self.assertNotIn("response.create", self.socket.kinds())
        await link.quiet()
        self.assertEqual(self.socket.kinds().count("response.create"), 1)

    async def test_a_conversation_is_found_again_by_its_id(self):
        first, second, third = FakeSocket(), FakeSocket(), FakeSocket()
        link = await self.start(first, second, third)
        await Feed(link, first).read({"type": "conversation.created", "conversation": {"id": "one"}})
        await link.change("bot")
        await link.change("")
        self.assertEqual(["conversation_id=one" in url for url, *_ in self.dial.calls], [False, False, True])

    async def test_renew_goes_on_with_the_conversation(self):
        first, second = FakeSocket(), FakeSocket()
        link = await self.start(first, second)
        feed = Feed(link, first)
        await feed.read({"type": "conversation.created", "conversation": {"id": "a b&c"}},
                        {"type": "response.created", "response": {"id": "r"}})
        await link.note("news")
        await link.quiet()
        await link.renew()
        self.assertEqual(self.dial.calls[1][0],
                         "wss://api.x.ai/v1/realtime?model=grok-voice-3.0&conversation_id=a%20b%26c")
        self.assertEqual(second.kinds(), ["session.update", "response.create"])
        second.give(b"\1\0")
        self.assertEqual(await feed.next(), Sound(b"\1\0"))
