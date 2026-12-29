"""TRIAL: both ways of waiting act in a call to one session. The first run with the real voice measured nothing because one did not."""

from unittest import mock

from backend import unfinished
from backend.providers import link as links

from .call_fakes import LOUD, CallCase


class Waiting(CallCase):
    async def ask(self, words: str) -> None:
        self.new()
        await self.say("start", provider="openai", sessionKey="s1")
        await self.happen(links.Words("user", words, final=True, item="i"), links.Call("c", "relay_user_request", {}))

    async def test_an_open_sentence_waits_four_seconds(self):
        with mock.patch.object(unfinished, "HOLD", 4.0):
            await self.ask("make the button green and then")
            await self.time.advance(3)
            self.assertEqual(self.crew.chats, [])
            await self.time.advance(3)
            self.assertEqual(len(self.crew.chats), 1)

    async def test_the_owner_speaks_on(self):
        with mock.patch.object(unfinished, "HOLD", 4.0):
            await self.ask("make the button green and then")
            await self.time.advance(1)
            await self.call.audio(LOUD)
            await self.time.advance(6)
            self.assertEqual(self.crew.chats, [])

    async def test_a_whole_sentence_goes_out(self):
        with mock.patch.object(unfinished, "HOLD", 4.0):
            await self.ask("make the button green")
            await self.time.advance(1)
            self.assertEqual(len(self.crew.chats), 1)

    async def test_switched_off_nothing_waits(self):
        await self.ask("make the button green and then")
        await self.time.advance(1)
        self.assertEqual(len(self.crew.chats), 1)

    async def test_the_voice_has_the_tool_that_waits(self):
        with mock.patch.object(unfinished, "LISTEN", 6.0):
            self.new()
            await self.say("start", provider="openai", sessionKey="s1")
            self.assertIn("wait_for_more", [tool["name"] for tool in self.link.setup.tools])
            self.assertIn("wait_for_more", self.link.setup.instructions("en-US"))
            await self.happen(links.Call("w", "wait_for_more", {}))
            await self.time.advance(3)
            self.assertEqual(self.link.all("answer"), [])
            await self.call.audio(LOUD)
            await self.time.advance(1)
            self.assertIn("speaking on", str(self.link.all("answer")))
