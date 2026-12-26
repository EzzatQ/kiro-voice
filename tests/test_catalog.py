import unittest

from backend.catalog import LANGUAGES, VOICES, voice_name


class Catalog(unittest.TestCase):
    def test_shape(self):
        sizes = {"nova": (16, 10), "gemini": (30, 106), "grok": (5, 20), "openai": (10, 30)}
        for table, column in ((VOICES, 0), (LANGUAGES, 1)):
            self.assertEqual({k: len(v) for k, v in table.items()}, {k: v[column] for k, v in sizes.items()})
            for provider, names in table.items():
                with self.subTest(provider=provider):
                    self.assertIsInstance(names, tuple)
                    self.assertEqual(len(set(names)), len(names))

    def test_order(self):
        self.assertEqual(VOICES["nova"][:2], ("tiffany", "matthew"))
        self.assertEqual(LANGUAGES["grok"][0], "en")
        self.assertEqual(LANGUAGES["gemini"][-1], "zu")

    def test_voice_name(self):
        self.assertEqual(voice_name("gemini", "kORE"), "Kore")
        self.assertEqual(voice_name("nova", "TINA"), "tina")
        self.assertEqual(voice_name("grok", ""), "")
        for provider, name in (("grok", "Kore"), ("other", "ara"), ("other", ""), ("grok", None)):
            self.assertIsNone(voice_name(provider, name))
