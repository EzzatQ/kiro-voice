"""Every session's state, what just happened, one-click answers and cards on the screen."""
import tempfile
import unittest
from pathlib import Path

from backend import board as b
from backend.crew import CrewError
from backend.orchestrator import MAX_CARDS
from backend.slots import list_row

from tests.test_orchestrator import Base


def row(key="chat-1", title="iOS app", **more):
    return {"key": key, "title": title, "running": False, "pending_approval": False, "needs_input": False, "interrupted": False, "queue_len": 0,
            "last_message": "", "last_role": "assistant", "last_ts": 900.0, "bot": "", "bot_agent": "", "options": [], "step": "", "steps": "", "muted": False, **more}


class ChoiceTests(unittest.TestCase):
    def test_kiro_crews_own_choices(self):
        text = "Both fail.\n\nWhich one first?\n\n[OPTIONS: main | the release branch]"
        self.assertEqual(b.choices(text), ["main", "the release branch"])
        self.assertEqual(b.question(text), "Which one first?")
        self.assertTrue(b.asks(text))

    def test_sources_below_the_question_are_not_the_question(self):
        ask, options = "I found it.\n\nWhich one first?", "\n\n[OPTIONS: Main | Release]"
        link = "[Format](https://docs.example/a)"
        for sources in (f"Sources: {link}, {link}.", f"**Sources:** {link}", f"**Sources**: {link}", f"Source: {link}", f"## Sources\n- {link}\n- {link}", f"Sources:\n\n- {link}\n\n- {link}",
                        f"---\n\nReferences:\n1. {link}", f"Sources: {link}\n\n---"):
            with self.subTest(sources=sources):
                self.assertEqual(b.question(f"{ask}\n\n{sources}{options}"), "Which one first?")
                self.assertEqual(b.choices(f"{ask}\n\n{sources}{options}"), ["Main", "Release"])

    def test_what_only_looks_like_sources_stays(self):
        for last in ("Sources: should I read them all?", "Sources disagree on this.", "Resources: two hosts.", "- one\n- two"):
            with self.subTest(last=last):
                self.assertEqual(b.question(f"I found it.\n\n{last}\n\n[OPTIONS: Yes | No]"), last)
        self.assertEqual(b.question("Sources: a page\n\n[OPTIONS: Yes | No]"), "Sources: a page", "nothing else to show")

    def test_a_list_under_a_question_to_the_owner(self):
        text = "I looked at it.\n\nWhich should I use?\n1. **Postgres**\n2. SQLite: small, but one writer at a time and no network access at all"
        self.assertEqual(b.choices(text), ["Postgres", "SQLite"])
        self.assertTrue(b.asks(text))

    def test_yes_or_no_only_when_that_answers_it(self):
        self.assertEqual(b.choices("All green. Should I merge it?"), ["Yes", "No"])
        self.assertEqual(b.choices("Should I use main or the release branch?"), [])
        self.assertEqual(b.choices("How long should it run?"), [])

    def test_no_buttons_when_one_choice_would_be_missing(self):
        long = "x" * 80
        self.assertEqual(b.choices(f"Which should I take?\n- short\n- {long}"), [])
        self.assertIn(long, b.question(f"Which should I take?\n- short\n- {long}"))
        self.assertEqual(b.choices("Which should I take?\n" + "\n".join(f"- option {i}" for i in range(6))), [])

    def test_a_result_with_a_list_is_not_a_question(self):
        self.assertFalse(b.asks("What changed?\n- the login page\n- two tests"))
        self.assertFalse(b.asks("Done:\n- one\n- two"))


class BoardTests(unittest.TestCase):
    def test_the_list_row_carries_choices_and_steps(self):
        raw = {"key": "chat-1", "has_options": True, "options": ["Yes", "No"], "todo": {"current": "Run the tests", "completed": 2, "total": 5}}
        got = list_row(raw)
        self.assertEqual((got["options"], got["step"], got["steps"]), (["Yes", "No"], "Run the tests", "2 of 5"))
        self.assertEqual(list_row({**raw, "has_options": False})["options"], [], "answered or out of date")
        self.assertEqual(list_row({"key": "x", "todo": None, "options": "?"})["options"], [])

    def test_waiting_comes_first_and_bots_are_elsewhere(self):
        board = b.Board()
        board.update([row("a", last_ts=50), row("b", running=True), row("c", options=["Yes", "No"]), row("d", bot="Research"), row("e", pending_approval=True)], 1000)
        view = board.view({"a"})
        self.assertEqual([(s["key"], s["state"]) for s in view["sessions"]], [("c", "choice"), ("e", "approval"), ("b", "working")])
        self.assertEqual([s["choices"] for s in view["sessions"]], [["Yes", "No"], [], []])

    def test_an_approval_never_gets_buttons(self):
        board = b.Board()
        board.update([row(pending_approval=True, options=["Yes", "No"])], 1000)
        self.assertEqual(board.view(set())["sessions"][0]["choices"], [])

    def test_activity_outlives_a_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "activity.json"
            board = b.Board(path)
            board.update([row()], 1)
            board.update([row(running=True, step="Read the code")], 2)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            again = b.Board(path)
            self.assertEqual(list(again.events), list(board.events))
            again.update([row()], 3)
            again.update([row(running=True)], 4)
            self.assertEqual([e["id"] for e in again.events], [2, 1])
            path.write_text('{"events": [{"id": 1}]}')
            self.assertEqual(list(b.Board(path).events), [])

    def test_activity(self):
        board = b.Board()
        self.assertTrue(board.update([row()], 1))
        self.assertEqual(list(board.events), [], "the first look is not news")
        self.assertFalse(board.update([row()], 2))
        for at, more in enumerate(({"running": True, "step": "Read the code"}, {"running": True, "step": "Fix it"}, {"last_message": "Fixed."},
                                   {"last_message": "Also tested."}, {"last_message": "thanks", "last_role": "user"}, {"pending_approval": True}), 3):
            board.update([row(**more)], at)
        self.assertEqual([(e["what"], e["text"]) for e in reversed(board.events)],
                         [("Started working", "Read the code"), ("Next step", "Fix it"), ("Finished", "Fixed."), ("Answered", "Also tested."), ("Needs your approval", "")])
        board.update([row(muted=True, running=True)], 20)
        self.assertEqual(len(board.events), 5, "muted sessions stay quiet")
        for i in range(100):
            board.update([row(running=bool(i % 2))], 30 + i)
        self.assertEqual(len(board.events), b.MAX_EVENTS)


class OrchestratorBoardTests(Base):
    def rows(self, *rows):
        async def list_slots():
            return [dict(r) for r in rows]

        async def get_slot(key, limit=3):
            found = next((r for r in rows if r["key"] == key), None)
            if found is None:
                raise CrewError("gone", 404)
            return {**found, "total": 4, "last_assistant": found["last_message"], "latest_reply": "", "last_error": ""}
        self.gw.list_slots, self.gw.get_slot = list_slots, get_slot
        for r in rows:
            self.gw.sessions.setdefault(r["key"], {"running": False, "total": 4})

    async def test_an_offered_answer_reaches_the_session_and_is_followed(self):
        self.rows(row(options=["Yes", "No"]))
        await self.o.fresh_view()
        self.assertEqual((await self.o.reply_session("chat-1", "Yes"))["status"], "sent")
        self.assertEqual(self.gw.sent, [("chat-1", "Yes")])
        self.assertEqual(self.task("t1").kind, "chat")
        self.assertEqual(self.o.view()["sessions"], [], "it has a task card now")

    async def test_only_an_offered_answer_is_sent(self):
        self.rows(row(options=["Yes", "No"]))
        await self.o.fresh_view()
        self.assertIn("error", await self.o.reply_session("chat-1", "Delete everything"))
        self.assertIn("error", await self.o.reply_session("other", "Yes"))
        self.rows(row(options=[]))  # answered in the dashboard meanwhile
        self.assertIn("error", await self.o.reply_session("chat-1", "Yes"))
        self.assertEqual(self.gw.sent, [])

    async def test_an_answer_never_reaches_a_question_the_owner_did_not_see(self):
        self.rows(row(options=["Yes", "No"]))
        await self.o.fresh_view()
        self.rows(row(options=["Yes", "No"], last_message="Delete the branch?", last_ts=950.0))
        self.assertEqual((await self.o.reply_session("chat-1", "Yes", 900.0))["code"], "stale")
        self.assertEqual(self.gw.sent, [])
        self.assertEqual((await self.o.reply_session("chat-1", "Yes", 950.0))["status"], "sent")

    async def test_a_card_is_taken_away(self):
        def hide(**args):
            return self.o.execute("hide_card", args)
        self.assertIn("error", await hide())
        for title in ("Flights", "Backup command", "Shopping list"):
            await self.o.execute("show_card", {"title": title, "text": "x"})
        self.assertEqual((await hide(title="the flights card"))["cards_left"], ["Backup command", "Shopping list"])
        self.assertEqual((await hide(title="Recipe"))["cards"], ["Backup command", "Shopping list"])
        self.assertEqual([c.title for c in self.o.cards], ["Backup command", "Shopping list"])
        self.assertEqual((await hide())["cards_left"], [])
        self.assertEqual(self.o.view()["cards"], [])

    async def test_a_dismissed_question_of_a_session_comes_back_when_it_says_something_newer(self):
        ask = lambda at, **more: row(options=["Yes", "No"], last_ts=at, last_message="Shall I?", **more)
        shown = lambda: [(s["key"], s["dismissed"]) for s in self.o.view()["sessions"]]

        async def look(*rows):
            self.rows(*rows)
            self.o._board_at = 0.0
            self.now[0] += 60
            await self.o.refresh_board()
        await look(ask(5))
        self.assertEqual((await self.o.dismiss("", "chat-1", 4))["code"], "stale")
        self.assertEqual((await self.o.dismiss("", "gone", 5))["code"], "stale")
        await self.o.dismiss("", "chat-1", 5)
        self.assertEqual(shown(), [("chat-1", True)])
        await look(ask(5))
        self.assertEqual(shown(), [("chat-1", True)])
        await self.o.dismiss("", "chat-1", 5, False)
        self.assertEqual(shown(), [("chat-1", False)])
        await self.o.dismiss("", "chat-1", 5)
        await look(ask(6))
        self.assertEqual((shown(), self.o.ledger.dismissed), ([("chat-1", False)], {}))
        await self.o.dismiss("", "chat-1", 6)
        await look(row(running=True, last_ts=6))
        self.assertEqual(self.o.ledger.dismissed, {}, "it went on")

    async def test_a_session_past_the_first_forty_is_found(self):
        self.rows(*[row(f"chat-{i}", f"Session {i}", last_ts=1000.0 - i) for i in range(60)], row("old", "Login test", last_ts=1.0),
                  row("said", "Other", last_message="the LOGIN page works", last_ts=5.0), row("bot", "x", bot="Login Bot"))
        await self.o.fresh_view()
        self.assertNotIn("old", [s["key"] for s in self.o.view()["sessions"]])
        self.assertEqual(self.o.view()["sessionTotal"], 62)
        self.assertEqual([s["key"] for s in (await self.o.search("login"))["sessions"]], ["old", "said"])
        self.assertEqual([s["key"] for s in (await self.o.search("test login"))["sessions"]], ["old"])
        self.assertEqual(len((await self.o.search(""))["sessions"]), 40)

    async def test_a_question_shows_its_choices_and_a_result_its_whole_text(self):
        await self.call()
        await self.start()
        key = self.task("t1").target
        self.gw.finish(key, "Long story.\n\nShould I book it?")
        await self.o.poll()
        card = self.o.view()["tasks"][0]
        self.assertEqual((card["detail"], card["choices"]), ("Should I book it?", ["Yes", "No"]))
        await self.o.reply("t1", "Yes")
        self.gw.finish(key, "Booked.\n" + "Seat 12A. " * 60)
        await self.o.poll()
        card = self.o.view()["tasks"][0]
        self.assertGreater(len(card["detail"]), 500)
        self.assertEqual(card["choices"], [])

    async def test_cards(self):
        fake = "AKIA" + "ABCDEFGHIJKLMNOP"  # split: the repository check looks for key shapes
        await self.call()
        await self.start()
        self.gw.finish(self.task("t1").target, "All 12 flights.")
        await self.o.poll()
        await self.o.execute("show_card", {"title": "Flights", "task_id": "t1"})
        await self.o.execute("show_card", {"title": "Bad link", "kind": "link", "text": "javascript:alert(1)"})
        await self.o.execute("show_card", {"title": "Key", "kind": "code", "text": "export K=" + fake})
        cards = self.o.view()["cards"]
        self.assertEqual([(c["title"], c["kind"]) for c in cards], [("Key", "code"), ("Bad link", "text"), ("Flights", "text")])
        self.assertEqual(cards[2]["text"], "All 12 flights.")
        self.assertNotIn(fake, cards[0]["text"])
        self.assertIn("error", await self.o.execute("show_card", {"title": "Empty"}))
        for i in range(9):
            await self.o.execute("show_card", {"title": str(i), "text": "x"})
        self.assertEqual(len(self.o.cards), MAX_CARDS)
        await self.call()
        self.assertEqual(self.o.view()["cards"], [], "a new call starts with an empty screen")

    async def test_a_stand_in_is_no_card(self):
        await self.call()
        for text in ("[Image of a red bridge at sunset]", "[A bright red picture]", " **[Your drawing goes here]** ", "[the finished report]", "[Bild einer Brücke]"):
            out = await self.o.execute("show_card", {"title": "Bridge", "text": text})
            self.assertIn("nothing was put on the screen", out.get("error", ""), text)
            self.assertIn("you do not have it yet", out["say"])
        self.assertEqual(self.o.view()["cards"], [])
        for text in ("[Bridge](https://example.com/bridge)", "![photo](https://example.com/a.png)", "[OPTIONS: Yes | No]", '["red", "blue"]', "[1, 2]", "[x] Paint it", "[video]\ncodec = 1",
                     "[main]", '<video src="a.mp4"></video>', "Here are the notes [draft]"):
            self.assertNotIn("error", await self.o.execute("show_card", {"title": "Real", "text": text}), text)

    async def test_the_list_is_not_read_more_often_than_needed(self):
        self.rows(row())
        self.assertTrue(await self.o.refresh_board())
        self.assertFalse(await self.o.refresh_board())
        self.now[0] += 5
        self.assertFalse(await self.o.refresh_board(), "nothing changed")
        self.rows(row(running=True))
        self.now[0] += 5
        self.assertTrue(await self.o.refresh_board())


if __name__ == "__main__":
    unittest.main()
