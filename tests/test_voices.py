"""Which voice each Bot and session speaks with."""
import unittest

from backend import voices
from backend.catalog import VOICES
from backend.providers import link
from backend.settings import SettingsError
from tests.call_fakes import CallCase
from tests.test_line import Persona as Base

BOTS = [f"bot-{n}" for n in range(4)]


def config(**changes):
    return {"voiceName": {}, "ownVoices": True, "lineVoices": {}, "language": "en-US", "transcriptionLanguages": [], **changes}


class Picking(unittest.TestCase):
    def test_everybody_sounds_different(self):
        for provider in VOICES:
            with self.subTest(provider):
                heard = [voices.voice_of(config(), provider, BOTS, key) for key in BOTS]
                self.assertEqual(len({voices.USUAL[provider], *heard}), 5)
                self.assertIn(voices.voice_of(config(), provider, BOTS, "a session"), VOICES[provider])
                self.assertNotEqual(voices.voice_of(config(), provider, BOTS, "a session"), voices.USUAL[provider])
                self.assertEqual(voices.voice_of(config(), provider, BOTS, ""), "", "Kiro Voice itself")

    def test_a_session_does_not_sound_like_a_bot_while_there_are_others(self):
        bots = {voices.voice_of(config(), "gemini", BOTS, key) for key in BOTS}
        self.assertFalse(bots & {voices.voice_of(config(), "gemini", BOTS, f"s{n}") for n in range(50)})

    def test_it_stays_from_call_to_call(self):
        self.assertEqual([voices.voice_of(config(), "gemini", BOTS, k) for k in BOTS], [voices.voice_of(config(), "gemini", BOTS[::-1], k) for k in BOTS])

    def test_the_owners_choice_wins_and_nobody_else_gets_it(self):
        mine = config(lineVoices={"gemini": {"bot-0": "Charon"}, "nova": {"bot-0": "amy"}}, voiceName={"gemini": "Puck"})
        self.assertEqual(voices.voice_of(mine, "gemini", BOTS, "bot-0"), "Charon")
        self.assertFalse({voices.voice_of(mine, "gemini", BOTS, k) for k in BOTS[1:]} & {"Charon", "Puck"})
        self.assertEqual(voices.voice_of({**mine, "ownVoices": False}, "gemini", BOTS, "bot-0"), "Puck")

    def test_a_voice_that_speaks_the_language(self):
        for languages, fits in ((["en-US"], 6), (["de"], 4), (["en-US", "de"], 2), (["hi", "en-IN"], 4)):
            self.assertEqual(len(voices.fitting("nova", languages)), fits, languages)
        self.assertEqual(voices.voice_of(config(transcriptionLanguages=["de"]), "nova", BOTS, "bot-0"), "matthew")


class OnTheLine(CallCase):
    async def test_the_voice_changes_with_the_line_and_back(self):
        await self.begin(desk=True)
        self.assertEqual(self.link.setup.voice, "")
        self.desk.direct = "bot"
        await self.happen(link.Call("p", "put_through", {"target": "bot"}))
        self.assertEqual(self.link.setup.voice, "gemini-bot")
        self.desk.direct = ""
        await self.happen(link.Call("b", "put_through", {"target": "back"}))
        self.assertEqual(self.link.setup.voice, "")


class ForSettings(Base):
    async def test_the_list(self):
        view = await self.o.voices_view()
        self.assertEqual([(b["key"], b["name"]) for b in view["bots"]], [("research", "Research")])
        self.assertEqual([(s["key"], s["name"]) for s in view["sessions"]], [("mine", "Login page")])
        self.assertNotEqual(view["bots"][0]["voice"], view["sessions"][0]["voice"])
        self.o.bots[0]["thread"] = "its-chat"
        self.assertEqual(self.o.voice("nova", "its-chat"), self.o.voice("nova", "research"), "one Bot, one voice")

    async def test_what_can_be_saved(self):
        settings = self.o._settings
        saved = settings.update_config({"lineVoices": {"gemini": {"research": "charon", "mine": ""}}})["lineVoices"]
        self.assertEqual(saved, {"nova": {}, "gemini": {"research": "Charon"}, "grok": {}, "openai": {}})
        for bad in ({"gemini": {"x": "nobody"}}, {"other": {}}, {"gemini": {"": "Kore"}}, {"gemini": {"a\nb": "Kore"}}, {"gemini": []}, {"gemini": {str(n): "Kore" for n in range(301)}}):
            with self.subTest(bad), self.assertRaises(SettingsError):
                settings.update_config({"lineVoices": bad})


for name in [n for n in dir(Base) if n.startswith("test_")]:     # only its helpers
    setattr(ForSettings, name, None)
