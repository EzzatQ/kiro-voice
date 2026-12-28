"""The satellite demo: Wyoming framing, local sentences first, the hand-off into a call, the `home` tool."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any

from backend import home as home_mod
from backend import satellite as sat_mod
from backend.orchestrator import ORCHESTRATOR_TOOLS
from backend.satellite import HANDOFF_SPEECH, HANDOFF_TEXT, LISTEN_CUE, TURN_DONE, Config, Satellite, SatellitePage
from backend.wyoming import audio_format, read_event, write_event

SPEECH = (b"\x00\x40" * 800) * 4          # loud enough for is_speech
QUIET = b"\x00\x00" * 3200


class FakeParakeet:
    """A Wyoming STT server that answers with a fixed transcript."""

    def __init__(self, text: str) -> None:
        self.text, self.audio = text, 0
        self.server: asyncio.base_events.Server | None = None

    async def start(self) -> int:
        self.server = await asyncio.start_server(self._client, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        while (event := await read_event(reader)) is not None:
            if event.type == "audio-chunk":
                self.audio += len(event.payload or b"")
            if event.type == "audio-stop":
                await write_event(writer, "transcript", {"text": self.text})
        writer.close()

    async def close(self) -> None:
        assert self.server is not None
        self.server.close()
        await self.server.wait_closed()


class FakeTTS(FakeParakeet):
    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        event = await read_event(reader)
        assert event is not None and event.type == "synthesize"
        self.text = event.data["text"]
        fmt = audio_format(22050)
        await write_event(writer, "audio-start", fmt)
        await write_event(writer, "audio-chunk", fmt, b"\x01\x00" * 100)
        await write_event(writer, "audio-stop")
        writer.close()


class FakeHome:
    def __init__(self, local: bool) -> None:
        self.local, self.asked, self.services = local, [], []
        self.select = "Kiro Voice demo"

    async def local_match(self, text: str) -> bool:
        self.asked.append(text)
        return self.local

    async def state(self, entity: str) -> str:
        return self.select if entity == "select.dot" else "idle"

    async def call_service(self, domain: str, service: str, data: dict[str, Any]) -> None:
        self.services.append((domain, service, data))


class FakeCalls:
    """Stands for web.Calls: records what the page sends and lets the test speak as the voice."""

    def __init__(self) -> None:
        self.page: SatellitePage | None = None
        self.got: list[Any] = []

    async def run(self, page: SatellitePage, messages: Any) -> None:
        self.page = page
        async for item in messages:
            self.got.append(item if isinstance(item, bytes) else json.loads(item))
            if not isinstance(item, bytes) and json.loads(item).get("t") == "start":
                await page.send_json({"t": "state", "state": "listening"})
        await page.close(1000)


class Desk:
    room = ""


class Wyoming(unittest.IsolatedAsyncioTestCase):
    async def test_an_event_reads_back_as_written(self) -> None:
        server_got: list[Any] = []

        async def client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            server_got.append(await read_event(reader))
            writer.close()

        server = await asyncio.start_server(client, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        _r, w = await asyncio.open_connection("127.0.0.1", port)
        await write_event(w, "audio-chunk", audio_format(16000), b"\x01\x02")
        w.close()
        await asyncio.sleep(0.05)
        server.close()
        event = server_got[0]
        self.assertEqual((event.type, event.data["rate"], event.payload), ("audio-chunk", 16000, b"\x01\x02"))

    async def test_garbage_ends_the_stream(self) -> None:
        reader = asyncio.StreamReader()
        reader.feed_data(b'{"type": "x", "payload_length": -5}\n')
        reader.feed_eof()
        self.assertIsNone(await read_event(reader))


class Bridge(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.cleanup: list[Any] = []

    async def asyncTearDown(self) -> None:
        for thing in self.cleanup:
            await thing.close()

    async def make(self, *, transcript: str, local: bool) -> tuple[Satellite, FakeCalls, FakeHome, FakeTTS]:
        stt, tts = FakeParakeet(transcript), FakeTTS("")
        stt_port, tts_port = await stt.start(), await tts.start()
        self.cleanup += [stt, tts]
        cfg = Config(bind="127.0.0.1", port=0, allow=["127.0.0.1"], stt=("127.0.0.1", stt_port),
                     tts=("127.0.0.1", tts_port), tts_voice="michael", satellite="assist_satellite.dot",
                     room="kitchen", idle_hangup=0.2, satellite_select="select.dot")
        calls, fake_home = FakeCalls(), FakeHome(local)
        sat = Satellite(cfg, calls=calls, desk=Desk(), home=fake_home)
        await sat.start()
        self.cleanup.append(sat)
        assert sat._server is not None
        self.port = sat._server.sockets[0].getsockname()[1]
        return sat, calls, fake_home, tts

    async def hear(self, *chunks: bytes) -> str:
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        await write_event(writer, "transcribe", {"language": "en"})
        await write_event(writer, "audio-start", audio_format(16000))
        for chunk in chunks:
            await write_event(writer, "audio-chunk", audio_format(16000), chunk)
        await write_event(writer, "audio-stop")
        event = await read_event(reader)
        writer.close()
        assert event is not None and event.type == "transcript"
        return event.data["text"]

    async def speak(self, text: str) -> list[Any]:
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        await write_event(writer, "synthesize-start", {"voice": {"name": "kiro"}})
        await write_event(writer, "synthesize-chunk", {"text": text})
        await write_event(writer, "synthesize", {"text": text})       # HA also sends the whole text
        await write_event(writer, "synthesize-stop")
        out = []
        async with asyncio.timeout(5):
            while (event := await read_event(reader)) is not None:
                out.append(event)
                if event.type == "synthesize-stopped":
                    break
        writer.close()
        return out

    async def test_describe_offers_speech_to_text_and_streaming_text_to_speech(self) -> None:
        await self.make(transcript="", local=True)
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        await write_event(writer, "describe")
        info = await read_event(reader)
        writer.close()
        assert info is not None
        self.assertEqual(info.data["asr"][0]["name"], "kiro-satellite")
        self.assertTrue(info.data["tts"][0]["supports_synthesize_streaming"])

    async def test_a_local_sentence_never_opens_a_call(self) -> None:
        sat, calls, fake_home, tts = await self.make(transcript="turn on the lamp", local=True)
        self.assertEqual(await self.hear(SPEECH), "turn on the lamp")
        self.assertEqual(fake_home.asked, ["turn on the lamp"])
        self.assertIsNone(calls.page)
        events = await self.speak("Turned on the light")
        self.assertEqual(tts.text, "Turned on the light")       # today's voice answers
        self.assertEqual([e.type for e in events], ["audio-start", "audio-chunk", "audio-stop", "synthesize-stopped"])

    async def test_anything_else_goes_to_a_call_and_its_voice_is_the_answer(self) -> None:
        sat, calls, _home, _tts = await self.make(transcript="tell me a joke", local=False)
        self.assertEqual(await self.hear(SPEECH), HANDOFF_TEXT)
        for _ in range(50):
            if calls.page is not None and any(isinstance(g, bytes) for g in calls.got):
                break
            await asyncio.sleep(0.02)
        page = calls.page
        assert page is not None
        self.assertEqual(calls.got[0]["t"], "start")
        self.assertTrue(calls.got[0]["again"])
        self.assertEqual(b"".join(g for g in calls.got if isinstance(g, bytes))[:len(SPEECH)], SPEECH)
        await page.send_bytes(b"\x05\x00" * 2400)
        await page.send_json({"t": "turn_complete"})
        events = await self.speak(HANDOFF_SPEECH + " 1798.5?")
        chunks = [e for e in events if e.type == "audio-chunk"]
        self.assertEqual(chunks[0].payload, b"\x05\x00" * 2400)
        self.assertEqual(chunks[0].data["rate"], 24000)
        await asyncio.sleep(0.1)
        self.assertEqual(_home.services[0][1], "start_conversation")      # the Dot listens again
        self.assertEqual(_home.services[0][2]["start_message"], LISTEN_CUE)

    async def test_the_dot_is_not_woken_while_it_uses_another_assistant(self) -> None:
        sat, calls, fake_home, _tts = await self.make(transcript="tell me a joke", local=False)
        fake_home.select = "Another assistant"
        await self.hear(SPEECH)
        for _ in range(50):
            if calls.page is not None and sat.in_call:
                break
            await asyncio.sleep(0.02)
        assert calls.page is not None
        await calls.page.send_bytes(b"\x05\x00" * 100)
        await calls.page.send_json({"t": "turn_complete"})
        await self.speak(HANDOFF_SPEECH + " 3?")
        await asyncio.sleep(0.1)
        self.assertEqual(fake_home.services, [])

    async def test_in_a_call_the_next_turn_goes_live_and_silence_hangs_up(self) -> None:
        sat, calls, _home, _tts = await self.make(transcript="tell me a joke", local=False)
        await self.hear(SPEECH)
        for _ in range(50):
            if sat.in_call:
                break
            await asyncio.sleep(0.02)
        before = len(calls.got)
        self.assertEqual(await self.hear(SPEECH), HANDOFF_TEXT)
        self.assertGreater(len(calls.got), before)                 # sent live, no parakeet
        self.assertEqual(await self.hear(QUIET), "")
        await asyncio.sleep(0.1)
        self.assertFalse(sat.in_call)

    async def test_waking_the_dot_mid_answer_stops_the_old_answer(self) -> None:
        sat, calls, _home, _tts = await self.make(transcript="tell me a story", local=False)
        await self.hear(SPEECH)
        for _ in range(50):
            if sat.in_call:
                break
            await asyncio.sleep(0.02)
        page = calls.page
        assert page is not None
        await page.send_bytes(b"\x05\x00" * 100)
        speaking = asyncio.create_task(self.speak(HANDOFF_SPEECH + " 2?"))
        await asyncio.sleep(0.2)
        self.assertTrue(sat._replying)
        await self.hear(SPEECH)                                    # the wake word, then the owner
        events = await speaking
        self.assertEqual(events[-1].type, "synthesize-stopped")
        self.assertFalse(sat._replying)

    async def test_a_stranger_is_refused(self) -> None:
        sat, *_ = await self.make(transcript="", local=True)
        sat.cfg.allow = ["192.0.2.1"]
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        await write_event(writer, "describe")
        self.assertIsNone(await read_event(reader))
        writer.close()


class FakeSocket:
    def __init__(self, answers: dict[str, dict[str, Any]], log: list[dict[str, Any]]) -> None:
        self._out = [{"type": "auth_required"}]
        self.answers, self.log = answers, log

    async def send(self, message: dict[str, Any]) -> None:
        self.log.append(message)
        if message["type"] == "auth":
            self._out.append({"type": "auth_ok"})
        else:
            self._out.append({"id": 1, "type": "result", "success": True,
                              "result": self.answers[message.get("agent_id", message["type"])]})

    async def receive(self) -> dict[str, Any]:
        return self._out.pop(0)

    async def close(self) -> None:
        pass


def _said(text: str, error: bool = False) -> dict[str, Any]:
    return {"response": {"speech": {"plain": {"speech": text}}, "response_type": "error" if error else "action_done",
                         "data": {"code": "no_intent_match"} if error else {}}}


class HomeTool(unittest.IsolatedAsyncioTestCase):
    def home(self, answers: dict[str, Any]) -> tuple[home_mod.Home, list[dict[str, Any]]]:
        sent: list[dict[str, Any]] = []

        async def connect() -> FakeSocket:
            return FakeSocket(answers, sent)

        return home_mod.Home("http://ha:8123", "tok", device_id="dot", agent="conversation.assistant",
                             connect=connect), sent

    async def test_a_local_sentence_is_answered_by_ha_alone(self) -> None:
        h, sent = self.home({"conversation.home_assistant": _said("Turned on the light")})
        self.assertEqual(await h.ask("turn on the lamp"), {"answer": "Turned on the light", "by": "local", "ok": True})
        self.assertEqual([m.get("agent_id") for m in sent if m["type"] == "conversation/process"],
                         ["conversation.home_assistant"])
        self.assertEqual(sent[-1]["device_id"], "dot")

    async def test_otherwise_the_second_agent_answers(self) -> None:
        h, _ = self.home({"conversation.home_assistant": _said("Sorry", error=True),
                          "conversation.assistant": _said("The car is home.")})
        self.assertEqual((await h.ask("where is my car"))["by"], "agent")

    async def test_local_match_only_asks(self) -> None:
        h, sent = self.home({"conversation/agent/homeassistant/debug": {"results": [{"match": True}]}})
        self.assertTrue(await h.local_match("turn on the lamp"))
        self.assertEqual(sent[-1]["type"], "conversation/agent/homeassistant/debug")

    def test_the_token_file_must_be_private(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            path = home_mod.write_secret(Path(root), {"url": "http://ha:8123", "token": "tok"})
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertIsNotNone(home_mod.load(Path(root)))
            os.chmod(path, 0o644)
            self.assertIsNone(home_mod.load(Path(root)))

    async def test_home_runs_only_on_a_room_speaker_call(self) -> None:
        from backend.orchestrator import Orchestrator
        desk = Orchestrator.__new__(Orchestrator)
        desk.home, desk.room = self.home({"conversation.home_assistant": _said("ok")})[0], ""
        self.assertIn("error", await desk._t_home({"request": "turn on the lamp"}))
        desk.room = "kitchen"
        self.assertEqual((await desk._t_home({"request": "turn on the lamp"}))["by"], "local")

    def test_the_voice_has_the_home_tool(self) -> None:
        self.assertIn("home", {t["name"] for t in ORCHESTRATOR_TOOLS})
        self.assertNotIn("tok", repr(home_mod.Home("http://ha:8123", "tok")))


class Pieces(unittest.TestCase):
    def test_config_is_off_without_its_file(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(Config.load(Path(root)))
            (Path(root) / "satellite.json").write_text(json.dumps({"enabled": False}))
            self.assertIsNone(Config.load(Path(root)))

    def test_turn_done_is_a_mark(self) -> None:
        self.assertIs(sat_mod.TURN_DONE, TURN_DONE)


if __name__ == "__main__":
    unittest.main()
