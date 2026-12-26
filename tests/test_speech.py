import unittest

from backend.speech import MAX_REQUEST, Utterances, problem, with_own_words


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.t = 0.0
        self.u = Utterances(clock=lambda: self.t)

    async def sleep(self, seconds):
        self.t += seconds


class Heard(Case):
    def test_pieces_join_as_they_are(self):
        first = self.u.heard("fix the")
        self.t = 2.5
        self.assertIs(self.u.heard(" build"), first)
        self.assertEqual((first.id, first.text, first.at), (1, "fix the build", 2.5))

    def test_pause_starts_a_new_one(self):
        self.u.heard("one")
        self.t = 2.51
        self.assertEqual(self.u.heard("two").id, 2)

    def test_cut_done_and_sent_start_a_new_one(self):
        self.u.cut()  # nothing there yet
        self.u.heard("a")
        self.u.cut()
        self.assertTrue(self.u.items[0].cut)
        self.assertEqual(self.u.heard("b", done=True).id, 2)
        third = self.u.heard("c")
        third.sent = True
        self.assertEqual((third.id, self.u.heard("d").id), (3, 4))

    def test_whole_replaces(self):
        self.u.heard("fix teh")
        self.assertEqual(self.u.heard("fix the", whole=True).text, "fix the")

    def test_repeated_sentence(self):
        self.u.heard("fix the buil")          # 12 characters
        self.assertEqual(self.u.heard("fix the build now").text, "fix the build now")
        self.assertEqual(self.u.heard("the build now").text, "fix the build now")
        self.assertEqual(self.u.heard(" build now").text, "fix the build now build now")

    def test_short_repeats_are_joined(self):
        self.u.heard("fix the bui")           # 11 characters
        self.assertEqual(self.u.heard("fix the build").text, "fix the buifix the build")

    def test_item_keeps_its_utterance(self):
        first = self.u.heard("fix", item="a")
        second = self.u.heard("other", item="b")
        self.u.cut()
        self.t = 50
        self.assertIs(self.u.heard("fix it", item="a"), first)
        self.assertEqual((first.text, first.at, first.item), ("fix it", 50, "a"))
        self.assertIs(self.u.heard("other one", item="b"), second)
        self.assertEqual(len(self.u.items), 2)

    def test_item_after_done(self):
        first = self.u.heard("final", item="a", done=True)
        self.t = 1
        self.u.heard("fin", item="a")
        self.assertEqual((first.text, first.at, first.done), ("final", 0, True))
        self.u.heard("final!", item="a", done=True)
        self.assertEqual(first.text, "final!")

    def test_item_after_sent(self):
        first = self.u.heard("go on", item="a")
        first.sent = True
        self.t = 1
        self.assertIs(self.u.heard("go on then", item="a", done=True), first)
        self.assertEqual((first.text, first.at), ("go on", 0))
        self.assertEqual(len(self.u.items), 1)

    def test_keeps_twenty(self):
        for i in range(21):
            self.u.heard("x", item=str(i))
        self.assertEqual([self.u.items[0].id, self.u.items[-1].id, len(self.u.items)], [2, 21, 20])
        self.u.heard("late", item="0")
        self.assertEqual((len(self.u.items), self.u.items[-1].id), (20, 21))


class PickAndParts(Case):
    def fill(self, *times):
        for i, at in enumerate(times):
            self.t = at
            self.u.heard(f"part {i}", item=str(i))
        return self.u.items

    def test_pick(self):
        self.assertIsNone(self.u.pick())
        a, b, c = self.fill(0, 1, 2)
        c.text = "  "
        self.assertIs(self.u.pick(), b)
        b.sent = True
        self.assertIs(self.u.pick(), a)
        a.sent = True
        self.assertIs(self.u.pick(), c)
        self.assertIs(self.u.pick(1), a)
        for id in (True, "1", 1.0, 9, 0):
            self.assertIsNone(self.u.pick(id))

    def test_parts_go_back_to_what_was_sent(self):
        a, b, c, d = self.fill(0, 1, 2, 3)
        a.sent = True
        self.assertEqual(self.u.parts(c, unbroken=False), [b, c])

    def test_parts_stop_at_120_seconds(self):
        a, b, c = self.fill(0, 0.5, 120.5)
        self.assertEqual(self.u.parts(c, unbroken=False), [b, c])

    def test_parts_unbroken(self):
        a, b, c = self.fill(0, 1, 2)
        a.cut = c.cut = True
        self.assertEqual(self.u.parts(c, unbroken=True), [b, c])
        self.assertEqual(self.u.parts(c, unbroken=False), [a, b, c])


class Settle(Case):
    async def test_done_at_once(self):
        u = self.u.heard(" fix\u200b it ", done=True)
        self.assertEqual(await self.u.settle(u, sleep=self.sleep), "fix it")
        self.assertEqual(self.t, 0)

    async def test_waits_for_quiet(self):
        u = self.u.heard("fix")

        async def sleep(seconds):
            self.t += seconds
            if self.t < 0.45:
                self.u.heard(".")
        self.assertEqual(await self.u.settle(u, sleep=sleep), "fix....")
        self.assertAlmostEqual(self.t, 1.0, delta=0.11)

    async def test_no_text_waits_for_the_timeout(self):
        u = self.u.heard("")
        self.assertEqual(await self.u.settle(u, sleep=self.sleep), "")
        self.assertAlmostEqual(self.t, 3.0)

    async def test_timeout_while_talking(self):
        u = self.u.heard("a")

        async def sleep(seconds):
            self.t += seconds
            self.u.heard("a")
        await self.u.settle(u, timeout=1.0, sleep=sleep)
        self.assertAlmostEqual(self.t, 1.0)


class Problem(unittest.TestCase):
    def test_codes(self):
        for text, code in (
            ("", "empty"), (" \u200b\n", "empty"), ("x" * MAX_REQUEST, None), ("x" * (MAX_REQUEST + 1), "too_long"),
            ("fix", "too_short"), ("hi", "too_short"), ("fix!", None), ("a, b", "noise"), ("?!...", "noise"),
            ("um, uh... hmm", "noise"), ("Yeah.", "noise"), ("hello, right, so well", "noise"), ("ummmm", "noise"),
            ("hello, fix the tests", None), ("Yes.", None), ("OK", None), ("no", None), ("Tak!", None), ("nie", None),
            ("go", None), ("yep", None), ("nope", None), ("okay", None), ("continue", None), ("proceed", None),
            ("修复测试", None), ("исправь", None), ("ठीक करो", None), ("好的", "too_short"),
        ):
            with self.subTest(text=text[:30]):
                self.assertEqual(problem(text), code)


class OwnWords(unittest.TestCase):
    def test_only_the_message(self):
        self.assertEqual(with_own_words("Fix it", ""), "Fix it")
        self.assertEqual(with_own_words("Fix it", " \n"), "Fix it")
        self.assertEqual(with_own_words("Fix it", " fix   IT "), "Fix it")

    def test_note(self):
        out = with_own_words("Fix the login test", "um fix the logging test")
        self.assertTrue(out.startswith("Fix the login test\n"))
        self.assertTrue(out.endswith("um fix the logging test]"))
        self.assertIn("voice call", out)

    def test_long_words_keep_the_end(self):
        self.assertIn(": " + "b" * 1500 + "]", with_own_words("m", "b" * 1500))
        out = with_own_words("m", "a" + "b" * 1500)
        self.assertIn(": …" + "b" * 1500 + "]", out)
