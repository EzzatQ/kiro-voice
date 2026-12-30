import asyncio
import unittest
from unittest import mock

from backend.providers import link as links
from backend.providers.link import Trace
from backend.providers.nova import NovaLink
from tests.call_fakes import LOUD, PCM, SILENCE, CallCase, settle


class SoundUp(CallCase):
    async def test_which_frames_are_passed_on(self):
        self.new()
        await self.call.audio(SILENCE)
        await self.say("start", sessionKey="s1")
        for frame in (b"", b"abc", bytes(16002), bytes(16000), SILENCE):
            await self.call.audio(frame)
        self.assertEqual([len(f) for f in self.link.heard], [16000, 3200])
        await self.call.close()
        await self.call.audio(SILENCE)
        self.assertEqual(len(self.link.heard), 2)

    async def test_the_microphone_stays_on_while_the_voice_plays(self):
        """With loudspeakers as well: the page holds the echo back, and sends silence in its place."""
        for output in ("speakers", "headset"):
            with self.subTest(output):
                self.settings.update_config({"audioOutput": output})
                await self.begin(halfDuplex=True)
                await self.happen(links.Sound(PCM))
                await self.call.audio(LOUD)
                self.assertEqual(self.link.heard, [LOUD])
                await self.call.close()

    async def test_a_gap_is_logged(self):
        await self.begin()
        await self.call.audio(SILENCE)
        self.time.now += 2.9
        with self.assertNoLogs("kiro-voice"):
            await self.call.audio(SILENCE)
        self.time.now += 3
        with self.assertLogs("kiro-voice"):
            await self.call.audio(SILENCE)

    async def test_a_failure_ends_the_call_once(self):
        await self.begin()
        self.link.failing["hear"] = ConnectionError("gone")
        await self.call.audio(SILENCE)
        await self.call.audio(SILENCE)
        self.assertEqual(self.page.of("error"), [{"t": "error", "code": "dropped",
                                                  "message": "voice connection failed: ConnectionError"}])
        self.assertEqual(self.page.of("closed"), [{"t": "closed", "reason": "provider_closed"}])
        self.assertEqual(self.call.chip()["detail"], "error: ConnectionError")


class Events(CallCase):
    async def test_words(self):
        await self.begin()
        await self.happen(links.Words("user", "fix it", final=True, whole=True, item="i1"))
        self.assertEqual(self.page.of("transcript"), [{"t": "transcript", "role": "user", "text": "fix it",
                                                       "final": True, "cumulative": True, "itemId": "i1"}])
        self.assertTrue(self.call.chip()["tooltip"].endswith("You: fix it"))
        await self.happen(links.Words("assistant", "x" * 150))
        self.assertTrue(self.call.chip()["tooltip"].endswith("Voice: " + "x" * 120))
        self.assertLessEqual(len(self.call.chip()["tooltip"]), 200)

    async def test_sound_cut_and_turn(self):
        await self.begin()
        await self.happen(links.Sound(PCM))
        self.assertEqual(self.page.sound, [PCM])
        self.assertEqual(self.call.chip()["voice"], "speaking")
        await self.happen(links.Cut())
        self.assertEqual(len(self.page.of("interrupted")), 1)
        self.assertEqual(self.call.chip()["voice"], "listening")
        await self.happen(links.TurnDone())
        self.assertEqual(len(self.page.of("turn_complete")), 1)

    async def test_talking_over_the_rest_of_a_complete_answer_stops_it(self):
        """A service that sent all of its answer says nothing of an interruption; the page may play on for a minute."""
        await self.begin()
        await self.happen(links.Sound(PCM), links.TurnDone())
        await self.time.advance(3)
        await self.call.audio(LOUD)
        await self.happen(links.Words("user", " "))
        self.assertEqual(self.page.of("interrupted"), [])
        await self.happen(links.Words("user", "stop"))
        self.assertEqual(len(self.page.of("interrupted")), 1)
        self.assertEqual(self.call.chip()["voice"], "hearing")
        await self.happen(links.Words("user", " please"))
        self.assertEqual(len(self.page.of("interrupted")), 1)

    async def over(self, frames=3):
        for _ in range(frames):
            await self.time.advance(0.1)
            await self.call.audio(LOUD)

    def hushes(self):
        return [m["on"] for m in self.page.of("hush")]

    async def test_the_voice_is_quiet_at_once_when_the_owner_talks(self):
        """A service can take seconds to say that it was interrupted."""
        await self.begin()
        await self.happen(links.Sound(PCM))
        await self.time.advance(3)
        await self.over(2)
        self.assertEqual(self.hushes(), [])
        await self.over(1)
        self.assertEqual(self.hushes(), [True])
        self.assertEqual(self.call.chip()["voice"], "hearing")
        await self.happen(links.Sound(PCM))
        await self.time.advance(2)
        await self.happen(links.Cut())
        self.assertEqual(len(self.page.of("interrupted")), 1)
        await self.time.advance(20)
        self.assertEqual(self.hushes(), [True])

    async def test_the_rest_of_the_sentence_does_not_hold_the_new_answer_back(self):
        for frames in (1, 2, 4, 20):
            with self.subTest(frames):
                await self.begin()
                self.page.sent.clear()
                await self.happen(links.Sound(PCM))
                await self.time.advance(3)
                await self.over()
                await self.happen(links.Cut())
                await self.over(frames)
                await self.happen(links.Sound(PCM))
                await self.over(2)
                self.assertEqual(self.hushes(), [True])
                await self.call.close()

    async def test_after_a_noise_the_voice_goes_on_where_it_was(self):
        await self.begin()
        await self.happen(links.Sound(PCM))
        await self.time.advance(3)
        await self.over()
        await self.time.advance(2)
        self.assertEqual(self.hushes(), [True])
        await self.time.advance(2)
        self.assertEqual(self.hushes(), [True, False])
        self.assertEqual(self.call.chip()["voice"], "speaking")
        self.assertEqual(self.page.of("interrupted"), [])

    async def test_steady_noise_does_not_silence_the_voice_for_good(self):
        await self.begin()
        await self.happen(links.Sound(PCM))
        await self.time.advance(3)
        await self.over(200)
        self.assertEqual(self.hushes(), [True, False])
        await self.time.advance(1.5)
        await self.call.audio(SILENCE)
        await self.over()
        self.assertEqual(self.hushes(), [True, False, True])

    async def test_nova_gets_more_time_to_notice(self):
        self.assertGreaterEqual(NovaLink.cut_within, 12)

    async def test_the_end_of_the_question_does_not_hush_the_answer(self):
        await self.begin()
        await self.over(5)
        await self.happen(links.Sound(PCM))
        await self.over(4)
        self.assertEqual(self.hushes(), [])

    async def test_an_answer_to_words_over_the_rest_does_not_wait_behind_it(self):
        """The new answer can come before the transcript of the question."""
        await self.begin()
        await self.happen(links.Sound(PCM), links.TurnDone())
        await self.time.advance(3)
        await self.over()
        await self.happen(links.Sound(PCM))
        self.assertEqual([m["t"] for m in self.page.sent if m["t"] in ("hush", "interrupted")], ["hush", "interrupted"])
        self.assertEqual(self.call.chip()["voice"], "speaking")

    async def test_the_log_tells_what_stopped_the_voice(self):
        with mock.patch.object(Trace, "add", autospec=True) as add:
            await self.begin()
            await self.happen(links.Sound(PCM))
            await self.say("over", level=2100, sound=900, echo=0.1, text="x", by=None)
            await self.happen(links.Cut(), links.Sound(PCM), links.TurnDone())
            await self.time.advance(3)
            await self.call.audio(LOUD)
            await self.happen(links.Words("user", "stop"))
        told = [(call.args[1], call.kwargs) for call in add.call_args_list if call.args[1] in ("over", "cut")]
        self.assertEqual(told, [("over", {"level": 2100, "sound": 900, "echo": 0.1}), ("cut", {"by": "service"}), ("cut", {"by": "app"})])

    async def test_a_late_transcript_of_the_question_stops_nothing(self):
        await self.begin()
        await self.call.audio(LOUD)
        await self.happen(links.Sound(PCM), links.TurnDone(), links.Words("user", "what time is it"))
        self.assertEqual(self.page.of("interrupted"), [])

    async def test_while_the_answer_still_comes_the_service_decides(self):
        await self.begin()
        await self.happen(links.Sound(PCM))
        await self.time.advance(3)
        await self.call.audio(LOUD)
        await self.happen(links.Words("user", "mhm"))
        self.assertEqual(self.page.of("interrupted"), [])

    async def test_playback_idle_lets_the_link_go_on(self):
        await self.begin()
        await self.happen(links.Sound(PCM), links.TurnDone())
        self.assertEqual(self.link.all("quiet"), [])
        await self.say("playback", idle=True)
        self.assertEqual(self.link.did.count(("quiet",)), 1)

    async def test_fault(self):
        await self.begin()
        await self.happen(links.Fault("connection ended: ExpiredToken"), links.Fault("ExpiredToken"))
        self.assertEqual(self.errors, ["aws_signin", ""])
        self.assertTrue(self.call.active)
        await self.happen(links.Ended())
        self.assertEqual(self.page.of("closed")[0]["reason"], "provider_closed")
        self.assertEqual(self.call.chip()["voice"], "error")

    async def test_a_broken_stream(self):
        await self.begin()
        await self.happen(RuntimeError("boom"))
        self.assertEqual(self.page.of("error")[0]["message"], "voice connection failed: RuntimeError")
        self.assertFalse(self.call.active)

    async def test_the_vendor_leaves(self):
        self.prepare = lambda link: setattr(link, "renewing", asyncio.Event())
        await self.begin(desk=True)
        await self.happen(links.Leaving("5s"), links.Leaving("4s"))
        self.assertEqual(self.link.did.count(("renew",)), 1)
        await self.say("text", text="meanwhile")
        await self.happen(links.Call("c1", "start_task", {}))
        self.assertEqual((self.link.all("typed"), self.link.all("answer")), ([], []))
        self.link.renewing.set()
        await settle()
        self.assertEqual([m["state"] for m in self.page.of("state")], ["listening", "reconnecting", "listening"])
        self.assertEqual(self.link.all("typed"), ["meanwhile"])
        self.assertEqual(len(self.link.all("answer")), 1)

    async def test_words_said_while_a_new_connection_opens_arrive_in_order(self):
        self.prepare = lambda link: setattr(link, "renewing", asyncio.Event())
        await self.begin()
        await self.happen(links.Leaving("5s"))
        frames = [bytes([n, 1]) * 1600 for n in range(12)]
        for frame in frames[:11]:
            await self.call.audio(frame)
        self.assertEqual(self.link.heard, [])
        self.link.renewing.set()
        await settle()
        await self.call.audio(frames[11])
        self.assertEqual(b"".join(self.link.heard), b"".join(frames))

    async def test_a_renewal_that_fails(self):
        await self.begin()
        self.link.failing["renew"] = OSError("network")
        await self.happen(links.Leaving(""))
        self.assertEqual(self.errors, ["offline"])
        self.assertFalse(self.call.active)


class PageMessages(CallCase):
    async def test_wake_and_nonsense(self):
        self.new()
        await self.say("wake")
        for odd in (None, [], "x", {}, {"t": 4}, {"t": "execute", "name": "stop"}, {"t": ["wake"]}):
            await self.call.message(odd)
        self.assertEqual(self.page.sent, [{"t": "awake"}])

    async def test_diag(self):
        self.new()
        with self.assertLogs("kiro-voice") as logs:
            await self.say("diag", qc=True, host="yes", refreshes=True, err="a\nb" + "c" * 200)
        line = logs.records[0].getMessage()
        self.assertIn("qc=True host=False refreshes=0", line)
        self.assertNotIn("\n", line)
        self.assertLess(len(line.split("err=")[1]), 121)


class Chip(CallCase):
    async def test_hearing_ends_by_itself(self):
        await self.begin()
        await self.call.audio(LOUD)
        self.assertEqual(self.call.chip()["detail"], "● hears you")
        await self.time.advance(1.1)
        self.assertEqual([m["state"] for m in self.page.of("chip")][-2:], ["hearing", "listening"])

    async def test_working_and_order(self):
        self.crew.row["running"] = True
        await self.begin()
        await self.time.advance(2.5)
        self.assertEqual(self.call.chip()["detail"], "session at work")
        await self.call.audio(LOUD)
        self.assertEqual(self.call.chip()["voice"], "hearing")
        await self.happen(links.Sound(PCM))
        self.assertEqual(self.call.chip()["voice"], "speaking")
        await self.happen(links.Call("c", "send_instruction", {"text": "run the tests"}))
        chip = self.call.chip()
        self.assertEqual((chip["detail"], chip["state"]), ("needs your click", "warn"))

    async def test_idle(self):
        self.new()
        chip = self.call.chip()
        self.assertEqual((chip["state"], chip["detail"], chip["voice"]), ("none", "", "idle"))


if __name__ == "__main__":
    unittest.main()


class VoiceFilter(CallCase):
    """"Answer only my voice" runs in the page. The backend refuses a page without it, and hears that somebody speaks before it is known who."""

    async def test_a_page_without_the_filter_cannot_start(self):
        self.settings.update_config({"onlyMyVoice": True})
        await self.begin(desk=True)
        self.assertEqual([e["code"] for e in self.page.of("error")], ["reload"])
        await self.begin(desk=True, filter=True)
        self.assertEqual((len(self.page.of("error")), self.call.active), (1, True))
        self.settings.update_config({"onlyMyVoice": False})
        await self.begin(desk=True)
        self.assertTrue(self.call.active)

    async def test_nothing_starts_while_somebody_speaks_who_is_not_known_yet(self):
        await self.begin(desk=True)
        await self.time.advance(30)
        active, quiet = self.call._floor.active_at, self.call._floor.quiet_for
        await self.say("near", on=True)
        self.assertLess(self.call._floor.quiet_for, quiet)
        self.assertEqual(self.call._floor.active_at, active, "somebody else must not keep the call open")

    async def test_the_voice_goes_quiet_only_for_somebody_like_the_owner(self):
        await self.begin(desk=True)
        await self.happen(links.Sound(PCM))
        await self.say("near", on=True)
        self.assertIsNone(self.call._hushed_at)
        await self.say("near", on=True, like=True)
        self.assertIsNotNone(self.call._hushed_at)

    async def test_the_log_says_what_was_decided_and_nothing_strange(self):
        await self.begin(desk=True)
        with mock.patch.object(self.call._trace, "add") as add:
            await self.say("judged", verdict="other", score=0.123, seconds=2.4, id=5)
            for bad in ({"verdict": "x"}, {}, {"verdict": ["other"]}):
                await self.say("judged", **bad)
            await self.say("judged", verdict="you", score=float("nan"), seconds="long", rule="mine", looks="many", learned="yes")
            await self.say("judged", verdict="you", score=0.5, seconds=2, rule="sentence", limit=0.46, looks=[[1.2, 0.512], [1.6, "x"], [2, 0.5, 1], 7] + [[2, 0.5]] * 60,
                           learned=True)
        self.assertEqual([c for c in add.call_args_list if c.args == ("judged",)],
                         [mock.call("judged", verdict="other", score=0.12, seconds=2.4), mock.call("judged", verdict="you"),
                          mock.call("judged", verdict="you", score=0.5, seconds=2, rule="sentence", limit=0.46, looks=[[1.2, 0.51]] + [[2, 0.5]] * 36, learned=True)])
