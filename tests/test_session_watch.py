import asyncio
import unittest

from backend.session_watch import News, SessionWatch

IDLE = {"title": "Build", "running": False, "pending_approval": False, "queue_len": 0, "total": 10,
        "last_assistant": "Old reply", "last_error": ""}


class FakeCrew:
    def __init__(self):
        self.row = dict(IDLE)
        self.error = None
        self.keys = []
        self.during = None

    async def get_slot(self, key, limit):
        self.keys.append(key)
        row = dict(self.row)
        if self.during:
            self.during()
        if self.error:
            raise self.error
        return row


class Case(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.crew, self.news, self.t = FakeCrew(), [], 0.0
        self.sleeping = []
        self.on_tell = None
        self.watch = SessionWatch(self.crew, tell=self.tell, sleep=self.sleep, clock=lambda: self.t)
        self.addAsyncCleanup(self.finish)

    async def finish(self):
        self.watch.stop()
        await self.settle()

    async def tell(self, news):
        self.news.append(news)
        if self.on_tell:
            await self.on_tell(news)

    async def sleep(self, seconds):
        self.assertEqual(seconds, 2.5)
        gate = asyncio.Event()
        self.sleeping.append(gate)
        await gate.wait()

    async def settle(self):
        for _ in range(12):
            await asyncio.sleep(0)

    async def look(self, **row):
        """One look at a session whose row changed by *row*; returns what was told."""
        self.crew.row.update(row)
        await self.settle()
        before = len(self.news)
        self.t += 2.5
        waiting, self.sleeping = self.sleeping, []
        for gate in waiting:
            gate.set()
        await self.settle()
        return self.news[before:]

    def kinds(self, news):
        return [n.kind for n in news]


class Following(Case):
    async def test_sleeps_first_and_counts(self):
        self.assertFalse(self.watch.active)
        self.watch.follow("s")
        await self.settle()
        self.assertEqual((self.watch.active, self.watch.polls), (True, 0))
        await self.look()
        self.watch.follow("s")
        await self.look()
        self.assertEqual((self.watch.polls, self.crew.keys), (2, ["s", "s"]))

    async def test_first_look_is_not_news(self):
        self.watch.follow("s")
        self.assertEqual(await self.look(last_error="old", pending_approval=True), [])
        self.assertEqual(await self.look(pending_approval=False), [])

    async def test_new_reply_is_told_once(self):
        self.watch.follow("s")
        await self.look()
        self.assertEqual(await self.look(last_assistant="New"), [News("done", "Build", "New")])
        self.assertEqual(await self.look(), [])

    async def test_running_at_first_is_told_when_finished(self):
        self.watch.follow("s")
        self.assertEqual(await self.look(running=True), [])
        self.assertTrue(self.watch.working)
        self.assertEqual(self.kinds(await self.look(running=False)), ["done"])
        self.assertFalse(self.watch.working)
        self.assertEqual(await self.look(), [])

    async def test_same_text_again_counts_when_it_ran_and_grew(self):
        self.watch.follow("s")
        await self.look()
        self.assertEqual(await self.look(total=12), [])     # not seen running
        await self.look(running=True)
        self.assertEqual(self.kinds(await self.look(running=False, total=14)), ["done"])
        await self.look(running=True)
        self.assertEqual(await self.look(running=False), [])

    async def test_waits_for_queue_and_approval(self):
        self.watch.follow("s")
        await self.look()
        self.assertEqual(await self.look(last_assistant="New", queue_len=1), [])
        self.assertEqual(self.kinds(await self.look(queue_len=0, pending_approval=True)), ["approval"])
        self.assertEqual(self.kinds(await self.look(pending_approval=False)), ["done"])

    async def test_preview_and_full_text_are_one_reply(self):
        self.watch.follow("s")
        await self.look(last_assistant="The build is green")
        self.assertEqual(await self.look(last_assistant="The **build** is green. All tests pass."), [])
        self.assertEqual(await self.look(last_assistant="The build is"), [])

    async def test_approval_each_time(self):
        self.watch.follow("s")
        await self.look()
        self.assertEqual(self.kinds(await self.look(pending_approval=True)), ["approval"])
        self.assertEqual(await self.look(), [])
        await self.look(pending_approval=False)
        self.assertEqual(self.kinds(await self.look(pending_approval=True)), ["approval"])

    async def test_error_each_time_it_changes(self):
        self.watch.follow("s")
        await self.look()
        self.assertEqual(await self.look(last_error="boom"), [News("error", "Build", "boom")])
        self.assertEqual(await self.look(), [])
        self.assertEqual(self.kinds(await self.look(last_error="bang")), ["error"])
        await self.look(last_error="")
        self.assertEqual(self.kinds(await self.look(last_error="bang")), ["error"])

    async def test_reads_that_fail_never_end_it(self):
        self.watch.follow("s")
        for error in (OSError(), ValueError(), asyncio.CancelledError(), TimeoutError(), OSError()):
            self.crew.error = error
            self.assertEqual(await self.look(), [])
        self.crew.error = None
        await self.look()
        self.assertEqual(self.kinds(await self.look(last_assistant="New")), ["done"])

    async def test_another_session(self):
        self.watch.follow("a")
        await self.look()
        self.watch.follow("b")
        self.assertEqual(await self.look(last_assistant="Of b"), [])
        self.assertEqual(self.crew.keys, ["a", "b"])


class Expecting(Case):
    async def test_starts_watching(self):
        self.watch.expect("s", 10)
        self.assertTrue(self.watch.active and self.watch.working)

    async def test_seen_running(self):
        self.watch.expect("s", None)
        await self.look(running=True, total=None)
        self.assertEqual(self.kinds(await self.look(running=False)), ["done"])
        self.assertFalse(self.watch.working)
        self.assertEqual(await self.look(), [])

    async def test_grew_by_two(self):
        self.watch.expect("s", 10)
        self.assertEqual(await self.look(total=11), [])
        self.assertEqual(self.kinds(await self.look(total=12)), ["done"])
        self.assertEqual(await self.look(), [])

    async def test_old_reply_is_not_the_result(self):
        self.watch.expect("s", 10)
        self.assertEqual(await self.look(), [])
        self.assertTrue(self.watch.working)
        self.assertEqual(self.kinds(await self.look(last_assistant="New")), ["done"])
        self.assertFalse(self.watch.working)

    async def test_running_before_the_prompt_is_no_sign(self):
        self.watch.follow("s")
        await self.look(running=True)
        await self.look(running=False)
        await self.look(running=True)
        self.watch.expect("s", 10)
        self.assertEqual(await self.look(running=False, total=11), [])
        self.assertTrue(self.watch.working)

    async def test_second_prompt_changes_nothing(self):
        self.watch.expect("s", 10)
        self.watch.expect("s", 12)
        self.assertEqual(await self.look(total=12, queue_len=1), [])
        self.assertEqual(self.kinds(await self.look(total=14, queue_len=0)), ["done"])

    async def test_error_settles_it(self):
        self.watch.expect("s", 10)
        self.assertEqual(self.kinds(await self.look(total=12, last_error="boom")), ["error"])
        self.assertFalse(self.watch.working)
        self.assertEqual(await self.look(), [])

    async def test_error_and_approval_in_one_look(self):
        self.watch.expect("s", 10)
        self.assertEqual(self.kinds(await self.look(last_error="boom", pending_approval=True)), ["error", "approval"])

    async def test_three_failed_reads(self):
        self.watch.expect("s", 10)
        self.crew.error = OSError()
        self.assertEqual(await self.look() + await self.look(), [])
        self.crew.error = None
        await self.look()
        self.crew.error = OSError()
        self.assertEqual(await self.look() + await self.look(), [])
        self.assertEqual(self.kinds(await self.look()), ["error"])
        self.assertFalse(self.watch.working)
        self.assertEqual(await self.look() + await self.look() + await self.look(), [])
        self.assertTrue(self.watch.active)

    async def test_failures_before_the_prompt_do_not_count(self):
        self.watch.follow("s")
        self.crew.error = OSError()
        for _ in range(4):
            await self.look()
        self.watch.expect("s", 10)
        self.assertEqual(await self.look() + await self.look(), [])
        self.assertEqual(self.kinds(await self.look()), ["error"])

    async def test_an_answer_that_is_no_row_is_a_failed_read(self):
        self.watch.expect("s", 10)
        self.crew.get_slot = self.nothing
        await self.look()
        await self.look()
        self.assertEqual(self.kinds(await self.look()), ["error"])

    async def nothing(self, key, limit):
        return None

    async def test_not_picked_up(self):
        self.watch.expect("s", 10)
        for _ in range(17):                 # 42.5 s
            await self.look()
        self.assertTrue(self.watch.working)
        self.assertEqual(await self.look(), [])
        self.assertFalse(self.watch.working)
        self.assertTrue(self.watch.active)
        self.assertEqual(self.kinds(await self.look(last_assistant="Late")), ["done"])

    async def test_queued_or_running_prompts_are_waited_for(self):
        self.watch.expect("s", 10)
        for _ in range(20):
            await self.look(queue_len=1)
        self.assertTrue(self.watch.working)
        for _ in range(20):
            await self.look(queue_len=0, running=True)
        self.assertEqual(self.kinds(await self.look(running=False)), ["done"])

    async def test_a_read_that_began_before_the_prompt_is_ignored(self):
        self.watch.follow("s")
        await self.look()
        self.crew.during = lambda: self.watch.expect("s", 10)
        await self.look(running=True)
        self.crew.during = None
        self.assertEqual(await self.look(running=False), [])
        self.assertTrue(self.watch.working)


class Stopping(Case):
    async def test_stop(self):
        self.watch.follow("s")
        await self.look()
        self.watch.stop()
        self.watch.stop()
        self.assertEqual(await self.look(last_assistant="New"), [])
        self.assertEqual((self.watch.active, self.watch.working, self.watch.polls), (False, False, 1))

    async def test_stop_while_reading(self):
        self.watch.follow("s")
        await self.look()
        self.crew.during = self.watch.stop
        self.assertEqual(await self.look(last_assistant="New"), [])

    async def test_stop_inside_tell(self):
        finished = []

        async def on_tell(news):
            self.watch.stop()
            await asyncio.sleep(0)
            finished.append(news.kind)
        self.on_tell = on_tell
        self.watch.expect("s", 10)
        await self.look(last_error="boom", pending_approval=True)
        self.assertEqual((finished, self.kinds(self.news)), (["error"], ["error"]))
        await self.look()
        self.assertEqual(self.watch.polls, 1)

    async def test_expect_inside_tell(self):
        async def on_tell(news):
            self.watch.expect("s", 12)
        self.on_tell = on_tell
        self.watch.expect("s", 10)
        await self.look(total=12)
        self.assertTrue(self.watch.working)
        self.assertEqual(self.kinds(await self.look(total=14)), ["done"])

    async def test_a_teller_that_fails_does_not_end_it(self):
        async def on_tell(news):
            raise RuntimeError
        self.on_tell = on_tell
        self.watch.expect("s", 10)
        with self.assertLogs("kiro-voice", "WARNING"):
            await self.look(total=12)
        self.on_tell = None
        self.assertEqual(self.kinds(await self.look(last_assistant="New")), ["done"])
