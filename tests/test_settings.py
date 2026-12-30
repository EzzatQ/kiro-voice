import json
import os
import stat
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from backend.settings import Settings, SettingsError, data_dir, write_private

KEY = "sk-abcdefgh_1234.XYZ9"


def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "data"
        self.s = Settings(self.root)

    def save(self, data, name="config.json"):
        self.root.mkdir(exist_ok=True)
        (self.root / name).write_text(data if isinstance(data, str) else json.dumps(data))


class Files(Case):
    def test_data_dir(self):
        with mock.patch.dict(os.environ, {"KIRO_VOICE_DATA_DIR": "/x/y", "KIROCREW_HOME": "/crew"}):
            self.assertEqual(data_dir(), Path("/x/y"))
            self.assertEqual(Settings().root, Path("/x/y"))
            del os.environ["KIRO_VOICE_DATA_DIR"]
            self.assertEqual(data_dir(), Path("/crew/apps/kiro-voice/data"))
            del os.environ["KIROCREW_HOME"]
            self.assertEqual(data_dir(), Path.home() / ".kiro/crew/apps/kiro-voice/data")

    def test_write_private(self):
        path = self.root / "a" / "b.json"
        write_private(path, "one")
        path.chmod(0o644)
        write_private(path, "dwa ą")
        self.assertEqual((path.read_text("utf-8"), mode(path)), ("dwa ą", 0o600))
        self.assertEqual(list(path.parent.iterdir()), [path])

    def test_temporary_file_is_private_and_in_the_same_folder(self):
        seen = []

        def replace(source, target):
            seen.append((Path(source).parent, mode(Path(source))))
            raise OSError("no")
        path = self.root / "keys.json"
        write_private(path, "old")
        with mock.patch("backend.settings.os.replace", replace), self.assertRaises(OSError):
            write_private(path, "new")
        self.assertEqual(seen, [(self.root, 0o600)])
        self.assertEqual((list(self.root.iterdir()), path.read_text()), ([path], "old"))

    def test_modes_of_all_files(self):
        self.s.update_config({"language": "pl"})
        self.s.set_key("gemini", KEY)
        self.s.add_seconds(60)
        for name in ("config.json", "usage.json", "secrets/keys.json"):
            self.assertEqual(mode(self.root / name), 0o600)
        self.assertEqual(mode(self.root / "secrets"), 0o700)
        (self.root / "secrets").chmod(0o755)
        self.s.set_key("grok", KEY)
        self.assertEqual(mode(self.root / "secrets"), 0o700)


class Config(Case):
    def test_defaults(self):
        self.assertEqual(self.s.get_config(), {
            "provider": "nova", "awsProfile": "", "awsRegion": "us-east-1", "awsAccount": "", "patience": "patient",
            "workAgent": "", "geminiTier": "free", "language": "en-US", "transcriptionLanguages": [],
            "followSpokenLanguage": True, "soundCues": True, "heldTick": True, "greeting": True, "improvePrompts": True,
            "confirmBeforeSending": False, "onlyMyVoice": False, "voiceMatch": 46, "voiceShort": 35, "allowOtherSessions": False, "audioOutput": "headset", "voice": "",
            "voiceName": {"nova": "", "gemini": "", "grok": "", "openai": ""}, "ownVoices": True, "lineVoices": {"nova": {}, "gemini": {}, "grok": {}, "openai": {}}, "outputDeviceId": "",
            "idleMinutes": 3, "dailyCapMinutes": 60, "debugMode": False, "debugDays": 0})
        self.s.get_config()["transcriptionLanguages"].append("x")
        self.s.get_config()["voiceName"]["nova"] = "x"
        self.assertEqual(self.s.get_config()["transcriptionLanguages"], [])
        self.assertEqual(self.s.get_config()["voiceName"]["nova"], "")

    def test_good_values(self):
        for name, values in {
            "provider": ["nova", "gemini", "grok", "openai", "test"], "awsProfile": ["", "my profile/a@b"],
            "awsRegion": ["us-west-2", "eu-north-1"], "patience": ["patient", "balanced", "quick"],
            "workAgent": ["", "a.b_c-1", "x" * 120], "geminiTier": ["paid", "free"],
            "language": ["pl", "ceb", "zh-Hans-CN", "es-419"],
            "transcriptionLanguages": [[], ["pl", "en-US", "de", "fr"]], "greeting": [False, True],
            "audioOutput": ["speakers", "speakers-only", "headset"], "voice": ["", "x" * 64],
            "outputDeviceId": ["", "aB9+/=_.-", "x" * 256], "idleMinutes": [1, 30], "dailyCapMinutes": [1, 600], "voiceMatch": [20, 70], "voiceShort": [20, 70],
        }.items():
            for value in values:
                with self.subTest(name=name, value=value):
                    self.assertEqual(self.s.update_config({name: value})[name], value)
                    self.assertEqual(Settings(self.root).get_config()[name], value)

    BAD = {
        "provider": ["", "Nova", None, 1, ["nova"]], "awsProfile": ["-x", "a" * 129, "a\n", None],
        "awsRegion": ["", "eu-west-1", "us-east-1\n"], "patience": ["slow"], "workAgent": ["a b", "x" * 121, "a\n", "ą"],
        "geminiTier": ["", True], "language": ["", "e", "engl", "en_US", "en-US-x", "en-US-aa-bb", "en-US\n", None],
        "transcriptionLanguages": ["pl", ["pl", ""], [1], ["pl", "en", "de", "fr", "it"], None],
        "followSpokenLanguage": [1], "soundCues": [0], "heldTick": ["no"], "greeting": ["true"], "improvePrompts": [None],
        "confirmBeforeSending": [1], "allowOtherSessions": [1], "audioOutput": ["phone"],
        "voice": ["x" * 65, "a b", "a\n"], "voiceName": ["Puck", {"nova": "Puck"}, {"other": ""}, {"gemini": 1}, None],
        "outputDeviceId": ["x" * 257, "a b", "a\n"], "idleMinutes": [0, 31, 3.0, True, "3"],
        "dailyCapMinutes": [0, 601, True, 5.5], "voiceMatch": [19, 71, 0.46, True], "voiceShort": [19, 71, "40"],
    }

    def test_bad_values(self):
        for name, values in self.BAD.items():
            for value in values:
                with self.subTest(name=name, value=value):
                    with self.assertRaisesRegex(SettingsError, name):
                        self.s.update_config({"dailyCapMinutes": 7, name: value})
        self.assertFalse((self.root / "config.json").exists())

    def test_bad_saved_values_are_ignored(self):
        defaults = Settings(self.root / "none").get_config()
        for name, values in self.BAD.items():
            for value in values:
                with self.subTest(name=name, value=value):
                    self.save({name: value, "patience": "quick"} if name != "patience" else {name: value})
                    self.assertEqual(self.s.get_config()[name], defaults[name])

    def test_unreadable_file(self):
        for text in ("", "{", "[]", "null", "[" * 100_000):
            self.save(text)
            self.assertEqual(self.s.get_config()["provider"], "nova")
        (self.root / "config.json").write_bytes(b"\xff\xfe")
        self.assertEqual(self.s.get_config()["provider"], "nova")

    def test_unknown_names(self):
        self.save({"other": 1})
        self.assertNotIn("other", self.s.get_config())
        for patch in ({"other": 1}, {5: 1}, [], None, "x"):
            with self.assertRaises(SettingsError):
                self.s.update_config(patch)
        with self.assertRaises(SettingsError) as caught:
            self.s.update_config({KEY: 1})
        self.assertNotIn(KEY, str(caught.exception))

    def test_duplicate_languages(self):
        out = self.s.update_config({"transcriptionLanguages": ["pl", "en", "pl", "de", "en", "fr"]})
        self.assertEqual(out["transcriptionLanguages"], ["pl", "en", "de", "fr"])

    def test_voice_names(self):
        out = self.s.update_config({"voiceName": {"gemini": "puck"}})
        self.assertEqual(out["voiceName"], {"nova": "", "gemini": "Puck", "grok": "", "openai": ""})

    def test_old_voice(self):
        self.save({"voice": "leo"})
        self.assertEqual(self.s.get_config()["voiceName"], {"nova": "leo", "gemini": "", "grok": "leo", "openai": ""})
        self.save({"voice": "leo", "voiceName": {"nova": "amy"}})
        self.assertEqual(self.s.get_config()["voiceName"], {"nova": "amy", "gemini": "", "grok": "", "openai": ""})

    def test_file_is_indented(self):
        self.s.update_config({"patience": "quick"})
        self.assertIn('\n  "patience": "quick"', (self.root / "config.json").read_text())


class Aws(Case):
    def confirm(self):
        return self.s.confirm_aws("work", "us-west-2", "123456789012")

    def test_confirm(self):
        self.assertFalse(self.s.ready("nova"))
        out = self.confirm()
        self.assertEqual((out["awsProfile"], out["awsRegion"], out["awsAccount"]), ("work", "us-west-2", "123456789012"))
        self.assertTrue(self.s.ready("nova"))

    def test_confirm_refuses(self):
        for args in (("", "us-east-1", "123456789012"), ("work", "us-east-1", ""), ("work", "", "123456789012"),
                     ("work", "us-east-1", "12345678901"), ("work", "us-east-1", "123456789012\n"),
                     ("work", "us-east-1", 123456789012), (None, "us-east-1", "123456789012")):
            with self.subTest(args=args), self.assertRaises(SettingsError):
                self.s.confirm_aws(*args)
        self.assertFalse(self.s.ready("nova"))

    def test_account_only_by_confirming(self):
        self.confirm()
        for account in ("", "123456789012", "210987654321"):
            with self.assertRaises(SettingsError):
                self.s.update_config({"awsAccount": account})
        self.assertTrue(self.s.ready("nova"))

    def test_another_profile_or_region_needs_a_new_yes(self):
        for patch in ({"awsProfile": "home"}, {"awsRegion": "us-east-1"}, {"awsProfile": ""}):
            self.confirm()
            self.assertEqual(self.s.update_config(patch)["awsAccount"], "")
        self.confirm()
        out = self.s.update_config({"awsProfile": "work", "awsRegion": "us-west-2", "patience": "quick"})
        self.assertEqual(out["awsAccount"], "123456789012")

    def test_saved_account_without_its_profile_confirms_nothing(self):
        for saved in ({}, {"awsProfile": "-bad"}, {"awsProfile": "work", "awsRegion": "gone-1"}):
            self.save(saved | {"awsAccount": "123456789012"})
            self.assertFalse(self.s.ready("nova"))


class Keys(Case):
    def test_set_and_delete(self):
        self.assertIsNone(self.s.keys_file_mode())
        self.assertFalse(self.s.ready("gemini"))
        self.s.set_key("gemini", f"  {KEY}\n")
        self.s.set_key("anthropic", "b" * 16)
        self.assertEqual(self.s.all_keys(), {"gemini": KEY, "anthropic": "b" * 16})
        self.assertEqual(json.loads((self.root / "secrets/keys.json").read_text()), self.s.all_keys())
        self.assertEqual((self.s.get_key("gemini"), self.s.get_key("grok"), self.s.get_key("x")), (KEY, None, None))
        self.assertTrue(self.s.ready("gemini"))
        self.assertFalse(self.s.ready("openai"))
        self.assertEqual(self.s.keys_file_mode(), 0o600)
        self.s.delete_key("gemini")
        self.s.delete_key("gemini")
        self.assertEqual(self.s.all_keys(), {"anthropic": "b" * 16})

    def test_public_view(self):
        self.s.set_key("gemini", KEY)
        view = self.s.public_view()
        self.assertEqual(view, {"gemini": {"set": True, "last4": "XYZ9"}} | {
            n: {"set": False, "last4": ""} for n in ("grok", "openai", "anthropic")})

    def test_length_limits(self):
        for size in (16, 400):
            self.s.set_key("grok", "a" * size)
        for size in (0, 15, 401):
            with self.assertRaises(SettingsError):
                self.s.set_key("grok", "a" * size)

    def test_refusals_never_repeat_the_key(self):
        for name, key in (("gemini", KEY + " x"), ("gemini", KEY + "é"), (KEY, "gemini"), ("nova", KEY),
                          ("gemini", None), (None, KEY)):
            with self.subTest(name=name), self.assertRaises(SettingsError) as caught:
                self.s.set_key(name, key)
            self.assertNotIn(KEY, str(caught.exception))
        with self.assertRaises(SettingsError):
            self.s.delete_key("nova")

    def test_unreadable_file_is_empty(self):
        (self.root / "secrets").mkdir(parents=True)
        for text in ("", "{", "[]", '{"gemini": 5, "grok": "short", "other": "aaaaaaaaaaaaaaaaaaaa"}'):
            self.save(text, "secrets/keys.json")
            self.assertEqual(self.s.all_keys(), {})
        self.s.set_key("gemini", KEY)
        self.assertEqual(self.s.all_keys(), {"gemini": KEY})


class Counts(Case):
    def setUp(self):
        super().setUp()
        patch = mock.patch("backend.settings._today", lambda: self.day)
        self.day = "2026-12-20"
        patch.start()
        self.addCleanup(patch.stop)

    def test_record(self):
        self.s.record(lambda meter, day: meter.minutes(day, "grok/x", 2))
        self.s.add_seconds(30)
        self.assertEqual(self.s.minutes_today(), 2.5)
        text = (self.root / "usage.json").read_text()
        self.assertNotIn(" ", text)
        self.assertEqual(json.loads(text), self.s.meter().data)
        self.day = "2026-12-21"
        self.assertEqual(self.s.minutes_today(), 0)

    def test_old_file(self):
        self.save({"2026-12-20": 4}, "usage.json")
        self.s.add_seconds(60, "nova/x")
        self.assertEqual(self.s.minutes_today(), 5)

    def test_never_negative(self):
        for seconds in (-60, 0, float("nan"), float("inf")):
            self.s.add_seconds(seconds)
        self.assertEqual(self.s.minutes_today(), 0)

    def test_a_failed_change_saves_nothing(self):
        def change(meter, day):
            meter.minutes(day, "x", 5)
            raise RuntimeError
        with self.assertRaises(RuntimeError):
            self.s.record(change)
        self.assertEqual(self.s.minutes_today(), 0)

    def test_threads_lose_nothing(self):
        def work():
            for _ in range(10):
                self.s.add_seconds(60)
        threads = [threading.Thread(target=work) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(self.s.minutes_today(), 40)
