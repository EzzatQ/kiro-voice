import asyncio
import unittest
from unittest import mock

from backend.call_news import NewsQueue
from backend import aws
from backend.providers import link as links
from backend.talk_tools import TOOLS
from tests.call_fakes import KEY, CallCase, news, settle


class Refusals(CallCase):
    def refused(self, code: str) -> str:
        self.assertEqual([m.get("code", "") for m in self.page.of("error")], [code])
        self.assertEqual(self.providers, [])
        self.assertFalse(self.call.active)
        return self.page.of("error")[0]["message"]

    async def test_session_key(self):
        for bad in ("a b", "x" * 201, "a\n", 7, ["a"], "dashboard:"):
            with self.subTest(bad=bad):
                self.page.sent.clear()
                await self.begin(sessionKey=bad)
                self.assertEqual(self.refused(""), "invalid session key")
        await self.begin(sessionKey="x" * 200)
        self.assertTrue(self.call.active)

    async def test_unknown_provider(self):
        for bad in ("siri", ["gemini"]):
            self.page.sent.clear()
            await self.begin(provider=bad)
            self.refused("")

    async def test_no_key(self):
        self.settings.delete_key("grok")
        await self.begin(provider="grok")
        self.refused("no_key")

    async def test_daily_cap(self):
        self.settings.update_config({"dailyCapMinutes": 2})
        self.settings.add_seconds(119, "gemini/x")
        await self.begin()
        self.assertTrue(self.call.active)
        await self.call.close()
        self.settings.add_seconds(1, "gemini/x")
        self.providers.clear()
        await self.begin()
        message = self.refused("daily_cap")
        for part in ("2 minutes", "Daily cap", "Settings", "tomorrow"):
            self.assertIn(part, message)

    async def test_already_started(self):
        await self.begin()
        await self.say("start")
        self.assertEqual(len(self.page.of("error")), 1)
        self.assertEqual(len(self.providers), 1)

    async def test_a_refused_call_can_start_afterwards(self):
        await self.begin(provider="siri")
        await self.say("stop")
        await self.say("start", sessionKey="s1")
        self.assertTrue(self.call.active)

    async def test_nothing_starts_after_the_page_has_gone(self):
        self.new()
        await self.call.close()
        await self.say("start", sessionKey="s1")
        self.assertEqual(self.providers, [])


class Nova(CallCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        patcher = mock.patch("backend.call.model_key", lambda name: f"{name}/m")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.settings.update_config({"patience": "quick", "awsRegion": "us-west-2"})
        self.account = "123456789012"

    async def start(self, account):
        self.new(aws_account=account)
        await self.say("start", provider="nova", sessionKey="s1")
        for _ in range(100):
            if self.providers or self.page.of("error"):
                break
            await asyncio.sleep(0.001)
        await settle()

    async def test_no_confirmed_account(self):
        await self.start(lambda p, r: self.account)
        self.assertEqual(self.errors, ["aws_setup"])

    async def test_right_account(self):
        self.settings.confirm_aws("work", "us-west-2", self.account)
        asked = []
        await self.start(lambda p, r: asked.append((p, r)) or self.account)
        self.assertEqual(asked, [("work", "us-west-2")])
        setup = self.link.setup
        self.assertEqual((setup.aws_profile, setup.aws_region, setup.patience, setup.key),
                         ("work", "us-west-2", "quick", ""))

    async def test_other_account(self):
        self.settings.confirm_aws("work", "us-west-2", self.account)
        await self.start(lambda p, r: "999999999999")
        self.assertEqual((self.errors, self.providers), (["aws_account"], []))
        message = self.page.of("error")[0]["message"]
        self.assertIn("work", message)
        self.assertIn("999999999999", message)
        self.assertEqual(self.call.chip()["voice"], "error")

    async def test_account_check_fails(self):
        self.settings.confirm_aws("work", "us-west-2", self.account)

        def signed_out(profile, region):
            raise aws.AwsError("sign in again", "aws_signin")
        await self.start(signed_out)
        self.assertEqual(self.errors, ["aws_signin"])
        self.assertEqual(self.page.of("error")[0]["message"], "sign in again")


class Connecting(CallCase):
    async def test_talk_setup(self):
        self.settings.update_config({"language": "pl-PL", "transcriptionLanguages": ["pl-PL", "en-US"],
                                     "voiceName": {"gemini": "Puck"}})
        await self.begin()
        setup = self.link.setup
        self.assertEqual((setup.language, setup.voice, setup.also_spoken, setup.key),
                         ("pl-PL", "Puck", ("en-US",), KEY))
        self.assertIs(setup.tools, TOOLS)
        self.assertIn("pl-PL", setup.instructions("pl-PL"))
        self.assertIn("Allow other sessions", setup.instructions("pl-PL"))
        self.assertEqual(self.call.focus, "s1")
        self.assertIsNotNone(self.call.talk)
        self.assertTrue(self.call.talk.locked)
        self.assertEqual(self.page.of("state"), [{"t": "state", "state": "listening", "provider": "gemini"}])
        self.assertEqual([m["state"] for m in self.page.of("chip")], ["connecting", "listening"])
        self.assertEqual(self.settings.meter().data["days"].popitem()[1]["gemini/gemini-4-live"]["sessions"], 1)

    async def test_desk_setup(self):
        self.desk.waiting = [news()]
        await self.begin(desk=True, timeZone="America/New_York")
        self.assertIsNone(self.call.talk)
        self.assertEqual(self.link.setup.instructions("en-US"), "desk in en-US")
        self.assertIs(self.link.setup.tools, self.desk.tools)
        self.assertEqual((self.desk.zone, self.desk.follow_language, self.desk.other_languages, self.desk.last_words),
                         ("America/New_York", True, (), ""))
        self.assertEqual(self.page.of("tasks"), [{"t": "tasks", "tasks": [], "past": {"at": 5, "lines": []}}])
        self.assertEqual(self.link.all("note"), ["[SESSION EVENT] news of t1 done"])

    async def test_time_zone_is_checked(self):
        for zone, kept in (("UTC", "UTC"), ("A/B/C", "A/B/C"), ("A/B/C/D", ""), ("a b", ""), ("x" * 41, ""), (3, ""),
                           ("UTC\n", "")):
            with self.subTest(zone=zone):
                await self.begin(desk=True, timeZone=zone)
                self.assertEqual(self.desk.zone, kept)
                await self.call.close()

    async def test_a_session_key_makes_a_talk_call_also_with_a_desk(self):
        await self.begin(desk=True, sessionKey="s1")
        self.assertIsNotNone(self.call.talk)
        self.assertIsNone(self.desk.listener)

    async def test_failure(self):
        def broken(link):
            link.failing["open"] = OSError("no route, key sk-" + "a" * 30)
        self.prepare = broken
        await self.begin()
        self.assertEqual(self.errors, ["connect"])
        message = self.page.of("error")[0]["message"]
        self.assertTrue(message.startswith("could not connect to gemini: OSError"))
        self.assertNotIn("sk-aaa", message)
        self.assertEqual(self.link.closed, 1)
        chip = self.call.chip()
        self.assertEqual((chip["voice"], chip["state"]), ("error", "warn"))
        self.assertLessEqual(len(chip["detail"]), 40)
        self.assertTrue(chip["detail"].startswith("error: OSError"))
        self.time.now += 120
        self.assertEqual(self.call.chip()["voice"], "idle")
        self.assertEqual(self.page.of("state"), [])

    async def test_failure_codes(self):
        for exc, code in ((aws.AwsError("x", "no_nova"), "no_nova"), (OSError("ExpiredToken"), "aws_signin")):
            self.page.sent.clear()
            self.prepare = lambda link, exc=exc: link.failing.update(open=exc)
            await self.begin()
            self.assertEqual(self.errors, [code])

    async def test_stopped_while_connecting(self):
        self.prepare = lambda link: setattr(link, "opening", asyncio.Event())
        await self.begin()
        self.assertEqual(self.call.chip()["voice"], "connecting")
        await self.call.audio(b"\0\0")
        self.assertEqual(self.link.heard, [])
        await self.say("stop")
        self.link.opening.set()
        await settle()
        self.assertGreaterEqual(self.link.closed, 1)
        self.assertEqual((self.page.of("state"), self.page.of("error")), ([], []))
        self.assertEqual(self.page.of("closed"), [{"t": "closed", "reason": "stopped"}])
        self.assertEqual(self.settings.minutes_today(), 0)


class Greeting(CallCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.settings.update_config({"greeting": True})

    async def test_said_once_and_before_news(self):
        self.desk.on_going = True
        self.desk.waiting = [news()]
        await self.begin(desk=True)
        notes = self.link.all("note")
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].startswith("[SESSION START]"))
        self.assertIn("welcome", notes[0])
        await self.answer("Hello again")
        await self.time.advance(1)
        self.assertIn("news of t1", self.link.all("note")[1])

    async def test_not_after_a_broken_call(self):
        await self.begin(again=True)
        self.assertEqual(self.link.all("note"), [])

    async def test_not_when_the_owner_spoke_first(self):
        self.prepare = lambda link: link.events.put_nowait(links.Words("user", "hi there"))
        self.new()
        ready, late = NewsQueue._ready, self.time.now + 0.25
        with mock.patch.object(NewsQueue, "_ready", lambda q, now: ready(q, now) if now >= late else None):
            await self.say("start", sessionKey="s1")
            await self.time.advance(1)
        self.assertEqual(self.link.all("note"), [])


class TestMode(CallCase):
    async def test_echo_and_tone(self):
        await self.begin(provider="test")
        self.assertEqual(self.providers, [])
        self.assertEqual(self.page.of("state")[0]["provider"], "test")
        for _ in range(20):
            await self.call.audio(bytes(100))
        self.assertEqual(self.page.of("echo"), [{"t": "echo", "bytes": 1000, "frames": 10},
                                                {"t": "echo", "bytes": 2000, "frames": 20}])
        await self.say("tone")
        self.assertEqual([len(p) for p in self.page.sound], [4800] * 15)
        self.time.now += 60
        await self.call.tick()
        self.assertEqual(self.settings.minutes_today(), 0)
        await self.call.close()
        self.assertEqual(self.settings.meter().data["days"], {})

    async def test_no_tone_in_a_real_call(self):
        await self.begin()
        await self.say("tone")
        self.assertEqual(self.page.sound, [])


if __name__ == "__main__":
    unittest.main()
