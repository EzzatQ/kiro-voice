"""A long answer, part by part."""
import unittest

from backend.live import MAX_ANSWER
from backend.reading import PART, Reading, part_number, parts

KEY = "ghp_" + "a1B2" * 8


class Parts(unittest.TestCase):
    def test_nothing_is_lost_and_no_part_is_too_long(self):
        for text in ("word " * 3000, "x" * 9000, "One sentence here. " * 900, "line\n" * 4000, "a\n\n" + "b" * 5000):
            found = parts(text)
            self.assertTrue(all(0 < len(p) <= PART for p in found))
            self.assertEqual("".join("".join(found).split()), "".join(text.split()))
        self.assertEqual(parts(""), [""])
        self.assertEqual(parts("short"), ["short"])

    def test_it_cuts_between_paragraphs_when_it_can(self):
        self.assertEqual(parts("a" * 3000 + "\n\n" + "b" * 3000), ["a" * 3000, "b" * 3000])

    def test_a_key_across_a_cut_stays_hidden(self):
        for before in range(PART - 40, PART + 1, 5):
            self.assertNotIn("a1B2a1B2", " ".join(parts("x" * before + " " + KEY + " " + "y" * PART)))

    def test_numbers_as_voice_models_send_them(self):
        self.assertEqual([part_number(x) for x in (2, 2.0, "2", None, "two", True, -1, 0, float("nan"), float("inf"), [])],
                         [2, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1])


class Notes(unittest.TestCase):
    def test_what_the_voice_is_told_about_each_part(self):
        reading, text = Reading(), "word " * 1500
        self.assertEqual(reading.give("a", "short")[1], "")
        self.assertIn("part 1 of 3", reading.give("a", text)[1])
        self.assertIn("part 2 of 3", reading.give("a", text, 2)[1])
        self.assertIn("the last one", reading.give("a", text, 3)[1])
        self.assertEqual(reading.give("a", text, 4)[0], "")

    def test_the_app_knows_where_the_voice_stopped(self):
        reading, text = Reading(), " ".join(f"w{i}" for i in range(2500))
        heard = [reading.give("a", text)[0], reading.give("a", text, 1, True)[0], reading.give("a", text, None, "true")[0]]
        reading.give("b", text)
        heard.append(reading.give("a", text, 1, True)[0])
        words = [w for t in heard for w in t.split() if w.startswith("w")]
        self.assertEqual(words, text.split()[:len(words)])
        for _ in range(3):
            text_, note = Reading().give("c", "short", 9)
            self.assertEqual((text_, "this was all" in note), ("", True))
        self.assertIn("w0 ", reading.give("new", text, 1, True)[0], "nothing read yet: the start")
        self.assertIn("newer answer", reading.give("a", "New. " + text, 1, True)[1])

    def test_an_answer_longer_than_what_is_kept_does_not_pass_for_whole(self):
        text = ("word " * MAX_ANSWER)[:MAX_ANSWER]
        self.assertIn("goes on", Reading().give("a", text, len(parts(text)))[1])
