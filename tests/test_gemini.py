import asyncio
import base64
import unittest

from backend.providers.gemini import GeminiLink
from backend.providers.link import Call, Cut, Dropped, Fault, Leaving, Sound, TurnDone, Used, Words
from tests.fakes import KEY, Dialer, FakeSocket, events, setup, soon

READY = {"setupComplete": {}}


class Gemini(unittest.IsolatedAsyncioTestCase):
    async def start(self, *sockets, **changes):
        self.socket = sockets[0] if sockets else FakeSocket(READY)
        self.dial = Dialer(*(sockets or (self.socket,)))
        link = GeminiLink(setup(**changes), self.dial)
        await soon(link.open())
        return link

    async def read(self, *messages):
        return await events(await self.start(), self.socket, *messages)

    async def test_first_message(self):
        await self.start(also_spoken=("pl-PL", "en-US", "de-DE", "fr-FR", "es-ES"))
        self.assertEqual(self.socket.sent, [{"setup": {
            "model": "models/gemini-4-live",
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Kore"}}, "languageCode": "en-US"}},
            "systemInstruction": {"parts": [{"text": "Speak en-US."}]},
            "tools": [{"functionDeclarations": [
                {"name": "send", "description": "Send it", "behavior": "BLOCKING",
                 "parameters": {"type": "object", "properties": {"text": {"type": "string"}}}},
                {"name": "status", "description": "Look", "behavior": "NON_BLOCKING"}]}],
            "inputAudioTranscription": {"languageCodes": ["en-US", "pl-PL", "de-DE", "fr-FR"]},
            "outputAudioTranscription": {},
            "sessionResumption": {},
            "contextWindowCompression": {"triggerTokens": "24000", "slidingWindow": {"targetTokens": "12000"}},
        }}])
        url, headers = self.dial.calls[0]
        self.assertTrue(url.endswith("v1beta.GenerativeService.BidiGenerateContent"))
        self.assertNotIn(KEY, url)
        self.assertEqual(headers, {"x-goog-api-key": KEY})

    async def test_voice_and_no_tools(self):
        await self.start(voice="Puck", tools=[])
        first = self.socket.sent[0]["setup"]
        self.assertNotIn("tools", first)
        self.assertEqual(first["generationConfig"]["speechConfig"]["voiceConfig"],
                         {"prebuiltVoiceConfig": {"voiceName": "Puck"}})

    async def test_setup_may_take_20_messages(self):
        await self.start(FakeSocket(*[{"other": 1}] * 19, READY))
        with self.assertRaisesRegex(ConnectionError, "Gemini"):
            await self.start(FakeSocket(*[{"other": 1}] * 20, READY))
        self.assertTrue(self.socket.closed)

    async def test_setup_refused(self):
        socket = FakeSocket(None)
        socket.close_code, socket.close_reason = 1007, "r" * 101
        with self.assertRaises(ConnectionError) as caught:
            await self.start(socket)
        self.assertTrue(str(caught.exception).endswith("1007 " + "r" * 100))
        socket = FakeSocket(None)
        socket.close_code, socket.close_reason = 1007, "x" * 95 + KEY
        with self.assertRaises(ConnectionError) as caught:
            await self.start(socket)
        self.assertNotIn(KEY[:4], str(caught.exception))

    async def test_setup_without_an_answer(self):
        link = GeminiLink(setup(), Dialer(FakeSocket()))
        self.assertEqual(link.setup_wait, 15)
        link.setup_wait = 0.01
        with self.assertRaisesRegex(ConnectionError, "no answer"):
            await soon(link.open())

    async def test_sending(self):
        link = await self.start()
        await link.hear(b"\x01\x02")
        await link.note("news")
        await link.answer("c1", "send", {"ok": True})
        await link.answer("c2", "status", "fine", when_idle=True)
        self.assertEqual(await link.speak("pl-PL"), "context_update")
        self.assertEqual(self.socket.sent[1:], [
            {"realtimeInput": {"audio": {"data": "AQI=", "mimeType": "audio/pcm;rate=16000"}}},
            {"realtimeInput": {"text": "news"}},
            {"toolResponse": {"functionResponses": [
                {"id": "c1", "name": "send", "response": {"result": {"ok": True}}}]}},
            {"toolResponse": {"functionResponses": [
                {"id": "c2", "name": "status", "response": {"result": "fine"}, "scheduling": "WHEN_IDLE"}]}},
            {"contextUpdate": {"systemInstruction": {"parts": [{"text": "Speak pl-PL."}]}}},
        ])

    async def test_nothing_is_sent_before_ready(self):
        link = GeminiLink(setup(), Dialer())
        await link.hear(b"\0\0")
        await link.note("news")
        with self.assertRaisesRegex(ConnectionError, "Gemini"):
            await link.answer("c", "send", "")

    async def test_one_message_in_order(self):
        sound = base64.b64encode(b"\1\0").decode()
        got = await self.read({
            "serverContent": {
                "turnComplete": True, "interrupted": True, "outputTranscription": {"text": "hello"},
                "inputTranscription": {"text": "hi"},
                "modelTurn": {"parts": [{"text": "thinking"}, {"inlineData": {"mimeType": "audio/pcm", "data": sound}},
                                        {"inlineData": {"mimeType": "image/png", "data": sound}}]}},
            "usageMetadata": {"totalTokenCount": 5}})
        self.assertEqual(got, [Used({"totalTokenCount": 5}), Sound(b"\1\0"), Words("user", "hi"),
                               Words("assistant", "hello"), Cut(), TurnDone()])

    async def test_bad_sound(self):
        for data in ("*", None):
            got = await self.read({"serverContent": {"modelTurn": {"parts": [
                {"inlineData": {"mimeType": "audio/pcm", "data": data}}]}}})
            self.assertIsInstance(got[0], Fault)

    async def test_tools_and_leaving(self):
        got = await self.read(
            {"toolCall": {"functionCalls": [{"id": "1", "name": "send", "args": {"text": "a"}},
                                            {"id": "2", "name": "status"}]}},
            {"toolCallCancellation": {"ids": ["1", "2"]}},
            {"goAway": {"timeLeft": "50s"}},
            {"serverContent": None, "toolCall": [], "goAwayy": 1})
        self.assertEqual(got, [Call("1", "send", {"text": "a"}), Call("2", "status", {}), Dropped(["1", "2"]),
                               Leaving("50s")])

    async def test_a_conversation_is_found_again_by_its_handle(self):
        sockets = [FakeSocket(READY) for _ in range(3)]
        link = await self.start(*sockets)
        stream = link.stream()
        for socket, handle, to in ((sockets[0], "h1", "bot"), (sockets[1], "h2", "")):
            socket.give({"sessionResumptionUpdate": {"resumable": True, "newHandle": handle}}, {"serverContent": {"turnComplete": True}})
            await soon(anext(stream))
            await soon(link.change(to))
        self.assertEqual([s.sent[0]["setup"]["sessionResumption"] for s in sockets], [{}, {}, {"handle": "h1"}])

    async def test_a_conversation_the_vendor_does_not_take_up_again_begins_anew(self):
        first, bot, refused, fresh = FakeSocket(READY), FakeSocket(READY), FakeSocket(None), FakeSocket(READY)
        link = await self.start(first, bot, refused, fresh)
        stream = link.stream()
        first.give({"sessionResumptionUpdate": {"resumable": True, "newHandle": "h1"}}, {"serverContent": {"turnComplete": True}})
        await soon(anext(stream))
        await soon(link.change("bot"))
        going_on = asyncio.create_task(anext(stream))
        await asyncio.sleep(0)
        await soon(link.change(""))
        self.assertEqual([s.sent[0]["setup"]["sessionResumption"] for s in (refused, fresh)], [{"handle": "h1"}, {}])
        fresh.give({"serverContent": {"turnComplete": True}})
        self.assertEqual(await soon(going_on), TurnDone(), "the call goes on, without a fault")

    async def test_renew_resumes_with_the_last_good_handle(self):
        first, second = FakeSocket(READY), FakeSocket(READY)
        link = await self.start(first, second)
        await link.speak("pl-PL")
        first.give({"sessionResumptionUpdate": {"resumable": True, "newHandle": "h1"}},
                   {"sessionResumptionUpdate": {"resumable": False, "newHandle": "h2"}},
                   {"sessionResumptionUpdate": {"resumable": True, "newHandle": ""}},
                   {"serverContent": {"turnComplete": True}})
        stream = link.stream()
        self.assertEqual(await soon(anext(stream)), TurnDone())
        await soon(link.renew())
        again = second.sent[0]["setup"]
        self.assertEqual(again["sessionResumption"], {"handle": "h1"})
        self.assertEqual(again["generationConfig"]["speechConfig"]["languageCode"], "pl-PL")
        second.give({"serverContent": {"interrupted": True}})
        self.assertEqual(await soon(anext(stream)), Cut())
