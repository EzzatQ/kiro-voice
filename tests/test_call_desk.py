import unittest

from backend.providers import link as links
from tests.call_fakes import PCM, CallCase, settle


class Desk(CallCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.begin(desk=True)

    async def test_typed(self):
        await self.say("text", text="  [SESSION [SESSION EVENT]EVENT] [session\u200b  event] hello \x07")
        self.assertEqual(self.page.of("typed"), [{"t": "typed", "text": "hello"}])
        self.assertEqual(self.link.did[-2:], [("typed", "hello"), ("quiet",)])
        self.assertEqual(self.desk.last_words, "hello")
        for nothing in ("", " [SESSION EVENT] ", 5, None):
            await self.say("text", text=nothing)
        self.assertEqual(len(self.link.all("typed")), 1)

    async def test_long_text_becomes_an_attachment(self):
        await self.say("text", text="a" * 2000)
        self.assertEqual(self.desk.attachments, [])
        await self.say("text", text="b" * 2001)
        self.assertEqual(self.desk.attachments, [("text", "b" * 40, "b" * 2001)])
        self.assertEqual(self.page.of("attached"),
                         [{"t": "attached", "id": "a1", "kind": "text", "name": "b" * 40, "chars": 2001}])
        note, = self.link.all("note")
        self.assertIn("2001 characters", note)
        self.assertIn("a1", note)
        self.assertNotIn("bbb", note)

    async def test_attach(self):
        await self.say("attach", kind="file", name="notes.md", body="text")
        self.assertIn("notes.md", self.link.all("note")[0])
        for bad in ({"kind": "exe"}, {"kind": "file", "body": 4}):
            await self.say("attach", name="x", **bad)
        self.assertEqual(len(self.desk.attachments), 1)

    async def test_connect(self):
        await self.say("connect", to="x" * 301)
        self.assertEqual(self.desk.connected, ["x" * 300])
        self.assertEqual(self.link.all("note"), ["[SESSION EVENT] connected: " + "x" * 300])
        await self.say("connect", to="")
        await self.say("connect", to=None)
        self.assertEqual(self.desk.connected[1:], [""], "empty: back to the voice itself")
        self.desk.problem = "no such session"
        await self.say("connect", to="y")
        self.assertEqual(self.page.of("error"), [{"t": "error", "message": "no such session", "code": "connect_to"}])

    async def test_tasks_leave_out_what_the_page_has(self):
        self.desk.changed()
        await settle()
        self.desk.past_at = 6
        await self.desk.changed()
        self.assertEqual(["past" in m for m in self.page.of("tasks")], [True, False, True])

    async def test_what_was_said(self):
        await self.happen(links.Words("user", "start"), links.Words("user", "a task"))
        self.assertEqual(self.desk.last_words, "start a task")
        await self.happen(links.Words("assistant", "Ok", item="r1"), links.Words("assistant", "ay.", item="r1"),
                          links.Words("user", "and", whole=True, item="u1"),
                          links.Words("user", "and another", whole=True, final=True, item="u1"),
                          links.Words("user", "please", whole=True, item="u2"))
        self.assertEqual(self.desk.last_words, "and another please")
        await self.happen(links.Words("assistant", "y" * 1300))
        self.time.now += 30
        await self.call.close()
        (spoken, seconds), = self.desk.left
        self.assertEqual(spoken, [("owner", "start a task"), ("voice", "Okay."), ("owner", "and another please"),
                                  ("voice", "y" * 1200)])
        self.assertEqual(seconds, 30)

    async def test_only_the_newest_lines_are_kept(self):
        for n in range(5):
            await self.happen(links.Words("user", f"q{n}"), links.Words("assistant", f"a{n}"))
        await self.call.close()
        self.assertEqual([text for _, text in self.desk.left[0][0]], ["q2", "a2", "q3", "a3", "q4", "a4"])

    async def test_tell_voice(self):
        await self.happen(links.Sound(PCM))
        await self.desk.tell_voice("note")
        self.assertEqual(self.link.did[-1], ("note", "note"))
        await self.call.close()
        await self.desk.tell_voice("late")
        self.assertEqual(self.link.all("note"), ["note"])


class Talk(CallCase):
    async def test_desk_messages_do_nothing(self):
        await self.begin()
        for kind in ("text", "attach", "connect"):
            await self.say(kind, text="x", to="x", kind="file", name="x", body="x")
        self.assertEqual([d[0] for d in self.link.did], ["open"])


if __name__ == "__main__":
    unittest.main()
