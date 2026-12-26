import unittest

from backend.textclean import clean, printable


class TextClean(unittest.TestCase):
    def test_removes_invisible_characters(self):
        for char in "\x00\x1b\r\x7f\x85\u200b\u200d\u202e\u2066\ufeff\ue000\ud800":
            with self.subTest(code=hex(ord(char))):
                self.assertEqual(printable(f"a{char}b"), "ab")

    def test_keeps_newline_tab_space_and_other_scripts(self):
        text = " a\tb\n\u00fc \u65e5\u672c \U0001f600 "
        self.assertEqual(printable(text), text)
        self.assertEqual(clean(text), text.strip())

    def test_trims_after_removing(self):
        self.assertEqual(clean("\u200b hi \u200b"), "hi")
