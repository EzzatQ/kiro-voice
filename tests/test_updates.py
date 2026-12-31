import json
import unittest
from pathlib import Path

from backend import orchestrator as o
from backend.orchestrator import Orchestrator
from backend.settings import Settings
from backend.updates import KEEP, Updates
from tests.test_orchestrator import Base


class Records(unittest.TestCase):
    def setUp(self):
        self.u = Updates()

    def add(self, key, kind, at=0.0, text="text"):
        return self.u.add(key, key.upper(), kind, text, at).id

    def test_the_order(self):
        for key, kind, at in (("a", "done", 1), ("b", "question", 2), ("c", "failed", 3), ("d", "approval", 4), ("a", "failed", 5), ("e", "question", 1)):
            self.add(key, kind, at)
        self.assertEqual([(u.key, u.kind) for u in self.u.waiting()],
                         [("d", "approval"), ("e", "question"), ("b", "question"), ("c", "failed"), ("a", "done"), ("a", "failed")])

    def test_told_twice_without_a_sign_is_not_confirmed(self):
        one = self.add("a", "done")
        self.u.given([one])
        self.assertTrue(self.u.doubted([one]))
        self.u.given([one])
        self.assertFalse(self.u.doubted([one]))
        self.assertEqual((self.u.waiting(), [how for _u, how in self.u.shown()]), ([], ["unsure"]))
        self.u.seen("a")
        self.assertEqual(self.u.shown(), [])

    def test_put_off_does_not_count(self):
        one = self.add("a", "done")
        for _ in range(4):
            self.u.given([one])
            self.u.spared([one])
        self.assertEqual((self.u.waiting()[0].given, self.u.waiting()[0].id), (0, one))

    def test_an_answer_settles_the_question_and_not_the_result(self):
        self.add("a", "done", 1)
        two = self.add("a", "question", 2)
        self.u.heard([two])
        self.assertEqual([how for _u, how in self.u.shown()], ["new", "open"])
        self.u.settle("a", "Thursday")
        self.assertEqual([u.kind for u in self.u.waiting()], ["done"])
        self.assertEqual((self.u.all[1].state, self.u.all[1].decided), ("settled", "Thursday"))

    def test_an_answer_to_a_question_is_not_for_the_news_after_it(self):
        ask = self.add("a", "question", 1)
        self.u.given([ask])
        self.u.heard([ask])
        news = self.add("a", "done", 2)
        self.u.given([news])        # the voice had begun to tell it when the answer came
        self.u.answered("a", "Thursday")
        self.assertEqual([u.id for u in self.u.waiting()], [news])
        self.u.answered("a", "And in blue")
        self.assertEqual(self.u.waiting(), [], "the next words are for the news")

    def test_a_dismissed_question_is_not_told_and_a_dismissed_approval_still_counts(self):
        for key, kind in (("a", "question"), ("b", "approval"), ("c", "done")):
            self.add(key, kind)
            self.u.dismiss(key)
        self.assertEqual([u.key for u in self.u.waiting()], ["c"], "a result is not a question")
        self.assertEqual([(u.key, how) for u, how in self.u.shown()], [("c", "new"), ("b", "open")])
        self.u.dismiss("a", False)
        self.assertEqual([(u.key, how) for u, how in self.u.shown()], [("c", "new"), ("a", "open"), ("b", "open")])
        self.u.settle("a", "Yes")
        self.u.dismiss("a")
        self.assertEqual(self.u.all[0].state, "settled", "an answered one stays answered")

    def test_the_file_stays_small(self):
        for n in range(KEEP + 50):
            self.u.heard([self.add(f"k{n}", "done", n, "x" * 9000)])
        waits, asks = self.add("w", "done"), self.add("q", "question")
        self.u.heard([asks])
        rows = self.u.rows()
        self.assertEqual(len(rows), KEEP + 2)
        self.assertLessEqual({waits, asks}, {r["id"] for r in rows})
        self.assertLess(max(len(r["text"]) for r in rows), 1000)


class Desk(Base):
    async def finished(self, text="Found one.", **more):
        await self.call()
        await self.start()
        self.gw.finish(self.task("t1").target, text, **more)
        await self.o.poll()
        return self.task("t1").target

    async def test_what_was_read_in_the_dashboard_is_not_told(self):
        key = await self.finished()
        self.gw.sessions[key].update(running=True, last_role="user")
        self.now[0] += o.FOLLOW_EVERY
        await self.o.poll()
        self.assertEqual(self.o.untold(), [])

    async def test_a_spoken_message_leaves_an_unheard_result(self):
        await self.finished()
        await self.o.execute("send_to_task", {"task_id": "t1", "text": "Also check trains"})
        self.assertEqual([u.kind for u in self.o.untold()], ["done"])
        text, _ids = self.o.news_text(self.task("t1").target, moves=False, others=0)
        self.assertIn("has answered", text)
        self.assertIn("Found one.", text)

    async def test_everything_new_is_told_together(self):
        key = await self.finished("The first half is done.")
        self.gw.finish(key, "Which colour?")
        self.now[0] += o.FOLLOW_EVERY
        await self.o.poll()
        text, ids = self.o.news_text(key, moves=True, others=2)
        self.assertEqual(len(ids), 2)
        for part in ("Updates on 3 subjects wait", "Which colour?", "not told either", "The first half is done."):
            self.assertIn(part, text)
        await self.o.heard(ids)
        self.assertTrue(self.task("t1").told)
        self.assertIn("Which colour?", self.o.still_open()["still_open"])
        self.assertEqual(self.o.updates_view()["waiting"], [{"id": "u2", "task": "t1", "key": key, "title": "Flight", "kind": "question", "state": "open"}])

    async def test_the_second_telling_says_so(self):
        key = await self.finished()
        _text, ids = self.o.news_text(key, moves=True, others=0)
        self.assertTrue(self.o.doubted(ids))
        self.assertIn("once more in one short sentence", self.o.news_text(key, moves=False, others=0)[0])
        self.assertFalse(self.o.doubted(ids))
        self.assertFalse(self.task("t1").told, "the card stays until it was read")

    async def test_whom_a_tool_was_about(self):
        key = await self.finished()
        await self.o.execute("read_result", {"task_id": "t1"})
        self.assertEqual(self.o.about(), (key, "Flight"))
        await self.o.execute("read_result", {"task_id": "t9"})
        self.assertIsNone(self.o.about())
        await self.o.execute("put_through", {"target": "Research"})
        self.assertEqual(self.o.about(), ("research", "Research"))
        self.assertEqual(self.o.line_topic(), ("research", "Research"))

    async def test_a_waiting_update_is_found_by_name(self):
        key = await self.finished()
        for name in ("Flight", "the flight", "t1"):
            self.assertEqual(self.o.waits_about(name), key)
        self.assertIsNone(self.o.waits_about("weather"))

    async def test_records_survive_a_restart_and_an_older_file(self):
        await self.finished()
        again = Orchestrator(self.gw, Settings(self.dir.name))
        self.assertEqual([(u.id, u.task) for u in again.untold()], [("u1", "t1")])
        path = Path(self.dir.name) / "tasks.json"
        raw = json.loads(path.read_text())
        del raw["updates"], raw["updateCounter"]
        path.write_text(json.dumps(raw))
        again = Orchestrator(self.gw, Settings(self.dir.name))
        self.assertEqual([(u.task, u.text) for u in again.untold()], [("t1", "Found one.")])


class OtherSessions(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.row = {"key": "mine", "title": "Garden plan", "running": True, "pending_approval": False, "needs_input": False, "last_message": "", "last_role": "assistant"}

        async def rows():
            return [dict(self.row)]

        async def get_slot(_key, _limit=3):
            return {**self.row, "latest_reply": self.row["last_message"] + " Here is why."}
        self.gw.list_slots, self.gw.get_slot = rows, get_slot

        async def news(update):
            self.news.append((update.key, update.kind))
        self.told_news = news

    async def call(self):
        async def push(): ...
        await self.o.attach(self.told_news, push)

    async def becomes(self, **row):
        self.row.update({"running": False, "needs_input": False, "pending_approval": False, **row})
        self.now[0] += o.BOARD_FRESH_SECONDS
        await self.o.refresh_board()
        await self.o._others()

    async def test_a_question_is_told_and_a_finished_answer_is_not(self):
        await self.call()
        await self.becomes(last_message="The beds are drawn.")
        self.assertEqual(self.news, [])
        await self.becomes(last_message="Roses or tulips?", needs_input=True)
        await self.becomes(last_message="Roses or tulips?", needs_input=True)
        self.assertEqual(self.news, [("mine", "question")])
        text, _ids = self.o.news_text("mine", moves=True, others=0)
        for part in ("Garden plan", "which you did not start", "Here is why.", "send_to_task and its name"):
            self.assertIn(part, text)
        await self.becomes(pending_approval=True)
        self.assertEqual(self.news[1:], [("mine", "approval")])
        self.assertEqual(self.o.updates_view()["approval"], {"title": "Garden plan", "count": 1})

    async def test_an_approval_says_what_it_is_for(self):
        await self.call()
        await self.becomes(pending_approval=True, last_message="The beds are drawn.", approval={"tool": "Delete the folder old drafts", "purpose": "", "mark": "m"})
        text, _ids = self.o.news_text("mine", moves=True, others=0)
        self.assertIn("What it wants to run: Delete the folder old drafts.", text)
        self.assertNotIn("beds", text)

    async def test_what_waited_before_the_call_is_not_read_out(self):
        self.row.update(running=False, needs_input=True, last_message="Roses or tulips?")
        await self.call()
        await self.becomes(last_message="Roses or tulips?", needs_input=True)
        self.assertEqual((self.news, self.o.untold()), ([], []))

    async def test_answered_in_the_dashboard_it_is_settled(self):
        await self.call()
        await self.becomes(last_message="Roses or tulips?", needs_input=True)
        await self.becomes(running=True, last_role="user", last_message="Roses")
        self.assertEqual(self.o.untold(), [])

    async def test_a_followed_session_is_not_told_twice(self):
        await self.call()
        task = self.o._new("Garden plan", "chat", "mine")
        await self.becomes(last_message="Roses or tulips?", needs_input=True)
        self.assertEqual(self.news, [])
        task.status, task.followed = "done", False
        await self.becomes(last_message="And which soil?", needs_input=True)
        self.assertEqual(self.news, [("mine", "question")])


if __name__ == "__main__":
    unittest.main()
