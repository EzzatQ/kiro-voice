"""Full replies from the gateway's event stream: what is kept, what is not, and when it is used."""
import asyncio
import contextlib
import json
import unittest

from backend import live
from backend.crew import Crew, CrewError
from backend.live import LiveReplies, same_reply
from backend.slots import list_row, state_of


def frame(slot, content, role="assistant", kind="chat_message"):
    return json.dumps({"type": kind, "data": {"slot": slot, "role": role, "content": content, "ts": "x"}})


async def token():
    return "app-token"


class FeedTests(unittest.TestCase):
    def setUp(self):
        self.r = LiveReplies("http://gw", token, None)

    def test_only_the_latest_agent_message_of_a_session_is_kept(self):
        for f in (frame("a", "one"), frame("a", "two"), frame("a", "typed by the owner", "user"), frame("b", " "),
                  frame("c", "x", kind="chat_chunk"), "not json", '{"type": "chat_message", broken', '{"type":"chat_message","data":[]}'):
            self.r.feed(f)
        self.assertEqual([self.r.latest(k) for k in "abc"], ["two", "", ""])

    def test_memory_is_bounded(self):
        for i in range(live.MAX_SESSIONS + 5):
            self.r.feed(frame(f"s{i}", "x" * (live.MAX_ANSWER + 5)))
        self.assertEqual(self.r.latest("s0"), "")
        self.assertEqual(len(self.r.latest(f"s{live.MAX_SESSIONS}")), live.MAX_ANSWER)

    def test_a_preview_matches_its_message_despite_markdown(self):
        self.assertTrue(same_reply("Fixed the login test, all green…", "**Fixed** the `login` test, all green.\n\nDetails"))
        self.assertTrue(same_reply("The check runs now: CR-12 and CR-3…", "The check runs now:\n- [CR-12](https://code.example/reviews/CR-12) and [CR-34](https://code.example/CR-34)"),
                        "the preview shows a link without its address")
        self.assertTrue(same_reply("Nothing new. Two things stand: The parcel: no movement since…", "Nothing new. Two things stand:\n\n1. **The parcel:** no movement since Friday.\n2. **The bill:** due on Monday."),
                        "the preview shows a list without its numbers")
        self.assertTrue(same_reply("Left to do: call the bank", "Left to do:\n- [ ] call the bank\n- [x] pay"))
        self.assertTrue(same_reply("1. First the parcel", "1. First the parcel"))
        self.assertFalse(same_reply("There are 3 left", "There are 5 left"), "a number that says something counts")
        self.assertFalse(same_reply("Something newer", "Fixed the login test"))
        self.assertFalse(same_reply("", "Fixed"))


class ConnectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_replies_are_dropped_with_the_connection_and_the_token_is_never_logged(self):
        seen, waits, gate = [], [], asyncio.Event()

        @contextlib.asynccontextmanager
        async def connect(url, tok):
            seen.append((url, tok))
            if len(seen) > 1:
                raise RuntimeError(f"cannot reach {url}?token={tok}")

            async def frames():
                yield frame("a", "hello")
                await gate.wait()
            yield frames()

        async def sleep(d):
            waits.append(d)
            await (asyncio.sleep(0) if len(waits) < 8 else asyncio.Event().wait())
        r = LiveReplies("http://gw/", token, connect, sleep)
        with self.assertLogs("kiro-voice", level="INFO") as logs:
            r.start()
            await asyncio.sleep(0.01)
            self.assertEqual((seen[0], r.latest("a")), (("http://gw/api/ws", "app-token"), "hello"))
            gate.set()
            await asyncio.sleep(0.02)
        self.assertEqual(r.latest("a"), "")
        self.assertEqual(waits[:3] + waits[-1:], [2.0, 4.0, 8.0, live.RETRY_MAX])
        self.assertNotIn("app-token", "\n".join(logs.output))
        self.assertLessEqual(len(logs.output), 3, "the same failure is logged once")
        await r.close()


class SessionRowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.rows = [
            {"key": "chat-1", "title": "Login", "running": False, "waiting_for_input": True, "last_conv_role": "assistant",
             "last_message": "Fixed the login test…", "last_activity_ts": "2026-12-23T10:00:00+00:00", "messages": 4},
            {"key": "member-research.memory-member-research-1a2b", "title": "Prices", "mode": "member", "agent": "research", "running": True, "messages": 2,
             "last_conv_role": "user", "last_message": "Compare prices"}]
        self.send = (200, {"ok": True})

        async def transport(method, url, **_kw):
            if url.endswith("/token"):
                return 200, {"token": "t", "expires_in": 300}
            return self.send if method == "POST" else (200, {"slots": self.rows})
        self.g = Crew(base="http://gw", app_name="kiro-voice", secret="s", transport=transport)
        self.g.live = LiveReplies("http://gw", token, None)

    async def test_a_finished_session_is_idle_not_a_question(self):
        a, b = await self.g.list_slots()
        self.assertEqual((state_of(a), a["bot"]), ("idle", ""))
        self.assertGreater(a["last_ts"], 1.7e9)
        self.assertEqual((state_of(b), b["bot"], b["bot_agent"]), ("working", "Prices", "research"))
        self.rows[0]["needs_input"] = True
        self.assertEqual(state_of((await self.g.list_slots())[0]), "asked the owner a question")

    async def test_only_a_chat_with_a_private_memory_is_a_bot(self):
        def row(key, title, agent, mode="member"):
            return list_row({"key": key, "title": title, "agent": agent, "mode": mode})
        bot = row("member-docs-helper.memory-member-docs-helper-a545", "Docs Helper", "docs-helper")
        self.assertEqual((bot["bot"], bot["bot_agent"]), ("Docs Helper", "docs-helper"))
        for title in ("", "Bot", "New Session", "member-mate.memory-member-mate-feab"):
            self.assertEqual(row("member-mate.memory-member-mate-feab", title, "mate")["bot"], "mate")
        for key, mode in (("member-oncall", "member"), ("member-oncall.memory-x", ""), ("chat-1.memory-x", "member")):
            agent = row(key, "Open Tickets Query", "oncall", mode)
            self.assertEqual((agent["bot"], agent["bot_agent"]), ("", ""), "an agent's chat is an ordinary session")

    async def test_the_full_reply_is_used_only_when_it_is_the_current_one(self):
        self.g.live.feed(frame("chat-1", "Fixed the **login** test.\n\nIt was a race in the setup."))
        self.assertIn("race in the setup", (await self.g.get_slot("dashboard:chat-1"))["last_assistant"])
        self.rows[0]["last_message"] = "Now on the release branch"
        self.assertEqual((await self.g.get_slot("chat-1"))["last_assistant"], "Now on the release branch")

    async def test_the_owners_own_words_are_never_taken_for_the_answer(self):
        self.assertEqual((await self.g.get_slot("member-research.memory-member-research-1a2b"))["last_assistant"], "")

    async def test_a_closed_bot_chat_says_what_the_owner_must_do(self):
        self.send = (404, {"code": "slot_not_found"})
        with self.assertRaises(CrewError) as cm:
            await self.g.send_chat("dashboard:member-research", "hi")
        self.assertEqual(cm.exception.code, "bot_chat_closed")
        self.assertIn("page in Apps", cm.exception.brief())
        with self.assertRaises(CrewError) as cm:
            await self.g.send_chat("chat-1", "hi")
        self.assertEqual(cm.exception.code, "slot_not_found")


if __name__ == "__main__":
    unittest.main()
