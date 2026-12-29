import json
import math
import stat
import tempfile
import unittest
from pathlib import Path

from backend.voiceprint import SIZE, VoicePrints
from tests.test_web import WebCase

PRINT = [1 / math.sqrt(SIZE)] * SIZE


class Kept(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.file = Path(self.dir.name) / "voice.json"
        self.v = VoicePrints(Path(self.dir.name))

    def test_one_for_each_kind_of_device_private_and_forgotten_at_once(self):
        self.assertEqual((self.v.all(), self.v.when()), ({}, {}))
        self.v.save("computer", "m-1", PRINT)
        self.v.save("phone", "m-1", PRINT)
        self.assertEqual(set(self.v.when()), {"computer", "phone"})
        self.assertEqual(self.v.all()["phone"]["print"], PRINT)
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)
        self.v.forget()
        self.v.forget()
        self.assertFalse(self.file.exists())

    def test_nothing_else_is_kept(self):
        for kind, model, numbers in (("tv", "m", PRINT), ("phone", "../x", PRINT), ("phone", 4, PRINT), ("phone", "m", PRINT[1:]), ("phone", "m", [0.0] * SIZE),
                                     ("phone", "m", [math.nan] * SIZE), ("phone", "m", [True] * SIZE), ("phone", "m", "text"), ("phone", "m", None)):
            with self.subTest(kind=kind, model=model), self.assertRaises(ValueError):
                self.v.save(kind, model, numbers)
        self.assertFalse(self.file.exists())

    def test_a_damaged_file_is_no_voice(self):
        for text in ("", "[]", "{", json.dumps({"phone": {"model": "m", "print": [1]}})):
            self.file.write_text(text)
            self.assertEqual(self.v.all(), {})


class Routes(WebCase):
    async def test_teach_turn_off_and_delete(self):
        await self.assert_code(400, "no_voice", "PUT", "/api/settings", {"onlyMyVoice": True})
        await self.assert_code(400, "invalid_voice", "PUT", "/api/voice", {"kind": "phone", "model": "m", "print": [1]})
        status, view = await self.ask("PUT", "/api/voice", {"kind": "computer", "model": "m", "print": PRINT})
        self.assertEqual((status, view["config"]["onlyMyVoice"], list(view["voice"])), (200, True, ["computer"]))
        self.assertNotIn("print", json.dumps(view), "the numbers go only to the page that asks for them")
        status, got = await self.ask("GET", "/api/voice")
        self.assertEqual((status, got["voices"]["computer"]["print"]), (200, PRINT))
        status, view = await self.ask("PUT", "/api/settings", {"onlyMyVoice": False})
        self.assertEqual((view["config"]["onlyMyVoice"], list(view["voice"])), (False, ["computer"]))
        await self.ask("PUT", "/api/settings", {"onlyMyVoice": True})
        status, view = await self.ask("DELETE", "/api/voice")
        self.assertEqual((status, view["config"]["onlyMyVoice"], view["voice"]), (200, False, {}))
