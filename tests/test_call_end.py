import asyncio
import json
import unittest

from backend.providers import link as links
from tests.call_fakes import LOUD, PCM, SILENCE, CallCase, settle

GEMINI = {"promptTokensDetails": [{"modality": "AUDIO", "tokenCount": 10}], "note": "secret words"}


class Ending(CallCase):
    async def test_closed_once(self):
        await self.begin(desk=True)
        await self.call.close()
        await self.call.stop("stopped")
        self.assertEqual(self.page.of("closed"), [{"t": "closed", "reason": "page_closed"}])
        self.assertEqual([m["t"] for m in self.page.sent[-2:]], ["closed", "chip"])
        self.assertEqual((self.link.closed, len(self.desk.left)), (1, 1))
        self.assertEqual(self.call._tasks, set())
        self.assertFalse(self.call.active)

    async def test_what_goes_wrong_at_the_end_does_not_stop_the_end(self):
        await self.begin(desk=True)
        self.desk.leave = None
        self.settings.record = None
        await self.call.close()
        self.assertEqual(len(self.page.of("closed")), 1)

    async def test_minutes_are_booked(self):
        await self.begin()
        self.time.now += 90
        await self.call.close()
        self.assertEqual(self.settings.minutes_today(), 1.5)


class Timer(CallCase):
    async def test_meter(self):
        await self.begin()
        await self.time.advance(10)
        self.assertEqual(self.page.of("meter"), [{"t": "meter", "minutesToday": 0.17, "capMinutes": 60}])
        await self.time.advance(10)
        self.assertAlmostEqual(self.settings.minutes_today(), 1 / 3, places=3)

    async def test_cap(self):
        self.settings.update_config({"dailyCapMinutes": 1})
        await self.begin()
        await self.time.advance(50)
        self.assertTrue(self.call.active)
        await self.time.advance(10)
        self.assertEqual((self.errors, self.page.of("closed")[0]["reason"]), (["daily_cap"], "daily_cap"))
        self.assertEqual(self.call.chip()["voice"], "error")

    async def test_idle(self):
        await self.begin()
        await self.time.advance(60)
        await self.happen(links.Words("assistant", "hello"))
        await self.time.advance(170)
        self.assertTrue(self.call.active)
        await self.time.advance(10)
        self.assertEqual(self.page.of("closed")[0]["reason"], "idle")

    async def test_the_end_of_playing_is_no_sign_of_life(self):
        await self.begin()
        await self.time.advance(170)
        await self.say("playback", idle=True)
        await self.time.advance(10)
        self.assertEqual(self.page.of("closed")[0]["reason"], "idle")

    async def test_noise_does_not_keep_a_call_open_behind_a_locked_screen(self):
        self.settings.update_config({"idleMinutes": 2})
        await self.begin()
        await self.say("away", on=True)
        self.time.now += 100
        await self.speak()
        self.time.now += 30
        await self.call.tick()
        self.assertFalse(self.call.active)

    async def test_words_do(self):
        self.settings.update_config({"idleMinutes": 2})
        await self.begin()
        await self.say("away", on=True)
        self.time.now += 100
        await self.happen(links.Words("user", "still here", final=True))
        self.time.now += 100
        await self.call.tick()
        self.assertTrue(self.call.active)
        await self.say("away", on=False)
        await self.speak()
        self.time.now += 100
        await self.call.tick()
        self.assertTrue(self.call.active)

    async def test_idle_while_paused(self):
        self.settings.update_config({"idleMinutes": 2})
        await self.begin()
        await self.say("pause", on=True)
        await self.time.advance(29 * 60)
        self.assertTrue(self.call.active)
        await self.time.advance(60)
        self.assertEqual(self.page.of("closed")[0]["reason"], "idle")


class Pausing(CallCase):
    async def states(self):
        return [m["state"] for m in self.page.of("state")]

    async def test_a_pause_costs_nothing(self):
        await self.begin()
        await self.say("pause", on=True)
        await self.time.advance(20 * 60)
        self.assertEqual(self.link.did.count(("rest",)), 1)
        self.assertLess(self.settings.minutes_today(), 0.2)
        await self.call.audio(SILENCE)
        self.assertEqual(self.link.heard, [])
        await self.say("pause", on=False)
        self.assertEqual((self.link.did.count(("renew",)), await self.states()), (1, ["listening", "reconnecting", "listening"]))
        await self.call.audio(LOUD)
        self.assertEqual(self.link.heard, [LOUD])
        await self.time.advance(60)
        self.assertAlmostEqual(self.settings.minutes_today(), 1.1, delta=0.1)
        self.assertTrue(self.call.active)

    async def test_a_short_pause_keeps_the_connection(self):
        await self.begin()
        for _ in range(3):
            await self.say("pause", on=True)
            await self.time.advance(3)
            await self.say("pause", on=False)
            await self.time.advance(1)
        await self.time.advance(20)
        self.assertEqual([d for d in self.link.did if d[0] in ("rest", "renew")], [])

    async def test_an_answer_and_a_tool_are_waited_for_but_not_for_ever(self):
        await self.begin(desk=True)
        self.desk.gate = asyncio.Event()
        await self.happen(links.Sound(PCM), links.Call("c1", "start_task", {}))
        await self.say("pause", on=True)
        await self.time.advance(10)
        await self.happen(links.TurnDone())
        await self.time.advance(10)
        self.assertNotIn(("rest",), self.link.did)
        await self.time.advance(45)
        self.assertIn(("rest",), self.link.did)
        self.desk.gate.set()
        await settle()
        self.assertEqual(self.link.all("answer"), [])
        await self.say("pause", on=False)
        self.assertEqual(len(self.link.all("answer")), 1)

    async def test_what_is_typed_right_after_a_pause_arrives(self):
        await self.begin(desk=True)
        await self.say("pause", on=True)
        await self.time.advance(10)
        self.prepare(self.link)
        self.link.renewing = asyncio.Event()
        await self.say("pause", on=False)
        await self.say("text", text="hello")
        self.assertEqual(self.link.all("typed"), [])
        self.link.renewing.set()
        await settle()
        self.assertEqual(self.link.all("typed"), ["hello"])

    async def test_a_vendor_that_would_forget_stays_connected(self):
        self.prepare = lambda link: setattr(link, "can_rest", False)
        await self.begin()
        await self.say("pause", on=True)
        await self.time.advance(120)
        self.assertNotIn(("rest",), self.link.did)
        self.assertAlmostEqual(self.settings.minutes_today(), 2, places=2)
        self.link.can_rest = True       # Gemini names the conversation only after a while
        await self.time.advance(2)
        self.assertIn(("rest",), self.link.did)

    async def test_hanging_up_during_a_pause(self):
        await self.begin(desk=True)
        await self.say("pause", on=True)
        await self.time.advance(10)
        await self.call.close()
        self.assertEqual((self.link.closed, len(self.desk.left)), (1, 1))


class SavedDuringTheCall(CallCase):
    async def test_the_conversation_is_saved_while_the_call_runs(self):
        await self.begin(desk=True)
        await self.happen(links.Words("user", "find a flight", final=True))
        await self.time.advance(10)
        self.assertEqual(self.desk.kept, [([("owner", "find a flight")], 10.0)])

    async def test_a_disk_that_is_full_does_not_stop_the_limits(self):
        await self.begin(desk=True)
        self.desk.keep = None
        with self.assertLogs("kiro-voice", "WARNING"):
            await self.time.advance(180)
        self.assertFalse(self.call.active)


class Stall(CallCase):
    async def quiet_vendor(self, speech: float, after: float):
        await self.speak(speech)
        self.time.now += after
        await self.call.tick()
        await settle()
        return self.link.did.count(("renew",))

    async def test_recovers(self):
        await self.begin()
        self.assertEqual(await self.quiet_vendor(6.1, 9), 1)
        self.assertEqual([m["state"] for m in self.page.of("state")], ["listening", "reconnecting", "listening"])
        self.assertEqual(await self.quiet_vendor(7, 40), 1)
        self.assertEqual(await self.quiet_vendor(0, 14), 2)

    async def test_too_little_speech_or_time(self):
        await self.begin()
        self.assertEqual(await self.quiet_vendor(5.5, 30), 0)
        await self.happen(links.Used({}))       # not a sign of life
        self.assertEqual(await self.quiet_vendor(0.6, 8), 1)

    async def test_an_event_is_a_sign_of_life(self):
        await self.begin()
        await self.speak(7)
        await self.happen(links.Words("user", "hello"))
        self.assertEqual(await self.quiet_vendor(0, 20), 0)
        self.assertEqual(await self.quiet_vendor(7, 8), 1)

    async def test_a_long_sentence_is_not_a_dead_connection(self):
        await self.begin()
        for _ in range(8):
            self.assertEqual(await self.quiet_vendor(10, 0), 0)
        self.assertEqual(await self.quiet_vendor(0, 5), 0)
        await self.happen(links.Words("user", "a long story", final=True))
        self.assertEqual(await self.quiet_vendor(0, 30), 0)

    async def test_noise_without_an_end_does_not_hide_a_dead_connection(self):
        await self.begin()
        self.assertEqual(await self.quiet_vendor(91, 0), 1)

    async def test_statistics_once_a_minute(self):
        await self.begin()
        await self.call.audio(SILENCE)
        with self.assertLogs("kiro-voice") as logs:
            await self.time.advance(130)
        self.assertEqual(sum("frames=1" in line for line in logs.output), 2)


class Counting(CallCase):
    def booked(self, model):
        return next(iter(self.settings.meter().data["days"].values()))[model]

    async def test_gemini_books_the_last_report_of_a_turn(self):
        await self.begin()
        with self.assertLogs("kiro-voice") as logs:
            await self.happen(*[links.Used({**GEMINI, "promptTokensDetails": [{"modality": "AUDIO", "tokenCount": n}]})
                                for n in (10, 20, 30)])
        self.assertEqual(len(logs.output), 2)
        self.assertNotIn("secret", str(logs.output))
        await self.happen(links.TurnDone(), links.TurnDone())
        self.assertEqual(self.booked("gemini/gemini-4-live")["tokens"]["input"], {"AUDIO": 30})
        await self.happen(links.Used(GEMINI), links.Leaving(""))
        await self.happen(links.Used(GEMINI))
        await self.call.close()
        day = self.booked("gemini/gemini-4-live")
        self.assertEqual((day["tokens"]["input"], day["turns"]), ({"AUDIO": 50}, 3))

    async def test_openai_books_each(self):
        await self.begin(provider="openai")
        report = {"input_token_details": {"text_tokens": 5}, "input_tokens": 5}
        await self.happen(links.Used(report), links.Used(report))
        self.assertEqual(self.booked("openai/gpt-realtime-2.1")["tokens"]["input"], {"TEXT": 10})

    async def test_grok_is_only_reported(self):
        await self.begin(provider="grok")
        await self.happen(links.Used({"a": {"b": 2}}))
        self.assertEqual(self.booked("grok/grok-voice-3.0")["reported"], {"a.b": 2})


class Tidying(CallCase):
    async def test_the_request_is_rewritten_and_booked(self):
        asked = []

        async def http(method, url, headers, body, timeout):
            asked.append((url, headers, json.dumps(body)))
            return 200, {"content": [{"type": "text", "text": "Run all tests."}],
                         "usage": {"input_tokens": 7, "output_tokens": 3}}
        self.settings.set_key("anthropic", "a" * 20)
        self.settings.update_config({"improvePrompts": True})
        self.new(tidy_http=http)
        await self.say("start", provider="openai", sessionKey="s1")
        with self.assertLogs("kiro-voice") as logs:
            await self.happen(links.Words("user", "um run like all tests", final=True, item="i"),
                              links.Call("c", "relay_user_request", {}))
        self.assertEqual(self.crew.chats, [("s1", "Run all tests.")])
        self.assertEqual(asked[0][1]["x-api-key"], "a" * 20)
        self.assertNotIn("tests", str(logs.output))
        day = next(iter(self.settings.meter().data["days"].values()))
        self.assertEqual(day["anthropic/claude-haiku-5-5"]["tokens"]["input"], {"TEXT": 7})

    async def test_switched_off(self):
        await self.begin()
        await self.happen(links.Words("user", "run all tests", final=True, item="i"),
                          links.Call("c", "relay_user_request", {}))
        self.assertFalse(self.page.of("relayed")[0]["asSpoken"])


class NoiseInTheRoom(CallCase):
    async def test_sound_keeps_the_call_open(self):
        await self.begin()
        for _ in range(5):
            await self.time.advance(100)
            await self.call.audio(LOUD)
        await self.happen(links.Sound(PCM))
        self.assertTrue(self.call.active)


if __name__ == "__main__":
    unittest.main()
