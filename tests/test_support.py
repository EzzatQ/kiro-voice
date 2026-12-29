import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from backend import support
from backend.privacy import Scrubber
from backend.support import Quota, app_version, host_version, identity, page_line, report, ui_build

GOOGLE = "AIza" + "b" * 30


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")
        return path


class Versions(Folder):
    def test_identity(self):
        self.assertEqual(identity(self.root), "v=? build=?")
        self.write("app.json", '{"version": "0.2.0"}')
        self.write("ui/dist/build.mjs", "// x\nexport const BUILD = '0.2.0-1a2b3c4d5e';\n")
        self.assertEqual(identity(self.root), "v=0.2.0 build=0.2.0-1a2b3c4d5e")

    def test_limits_and_damage(self):
        self.write("app.json", json.dumps({"version": "1" * 30}))
        self.write("ui/dist/build.mjs", f"export const BUILD = '{'b' * 50}'")
        self.assertEqual((app_version(self.root), ui_build(self.root)), ("1" * 20, "b" * 40))
        for text in ("{", "[]", '{"version": 2}', "{}"):
            self.write("app.json", text)
            self.assertEqual(app_version(self.root), "?")

    def test_host_version(self):
        path = self.write("kiro_crew/__init__.py", 'raise SystemExit\n__version__ = "1.2.3"\n')
        with mock.patch("importlib.util.find_spec", return_value=SimpleNamespace(origin=str(path))):
            self.assertEqual(host_version(), "1.2.3")
            path.write_text("x = 1")
            self.assertEqual(host_version(), "unknown")
        for found in ({"return_value": None}, {"side_effect": ValueError}):
            with mock.patch("importlib.util.find_spec", **found):
                self.assertEqual(host_version(), "unknown")


class PageLine(unittest.TestCase):
    def test_missing(self):
        empty = "client: build=? page=? module=? event=? storeBuild=-"
        for data in ({}, None, [], {"build": 3, "stack": "x", "keys": [], "msg": ""}):
            self.assertEqual(page_line(data), empty)

    def test_limits(self):
        line = page_line(
            {
                "build": "b" * 50,
                "page": "p" * 50,
                "module": "m" * 50,
                "event": "e" * 50,
                "storeBuild": "s" * 50,
                "msg": "g" * 300,
                "stack": ["f" * 200] * 4,
                "keys": [1] + ["k" * 40] * 50,
                "other": "dropped",
            }
        )
        self.assertEqual(
            line,
            f"client: build={'b' * 40} page={'p' * 16} module={'m' * 32} event={'e' * 24} "
            f'storeBuild={"s" * 40} msg="{"g" * 200}" stack={json.dumps(["f" * 160] * 3)} '
            f"keys={','.join(['k' * 32] * 40)}",
        )

    def test_no_forged_line_and_no_credentials(self):
        line = page_line({"page": "a\nb", "msg": f"x\r\n\u2028y {GOOGLE}", "stack": [GOOGLE], "keys": [GOOGLE]})
        self.assertEqual(len(line.splitlines()), 1)
        self.assertIn("page=a b ", line)
        self.assertNotIn("AIza", line)

    def test_credential_across_the_cut(self):
        self.assertNotIn("AIza", page_line({"msg": "x" * 185 + " " + GOOGLE}))


class QuotaTest(unittest.TestCase):
    def test_window(self):
        now = [0.0]
        quota = Quota(limit=2, window=60, clock=lambda: now[0])
        self.assertTrue(quota.allow())
        now[0] = 30
        self.assertTrue(quota.allow())
        now[0] = 59.9
        self.assertFalse(quota.allow())
        now[0] = 60
        self.assertTrue(quota.allow())
        self.assertFalse(quota.allow())
        self.assertEqual(quota.dropped, 2)


class Report(Folder):
    def settings(self, **config):
        return SimpleNamespace(
            root=self.root,
            get_config=lambda: {"provider": "gemini", "voiceName": "Kore", **config},
            public_view=lambda: {
                "gemini": {"set": True, "last4": "zq9w"},
                "grok": {"set": False, "last4": ""},
            },
        )

    def test_contents(self):
        self.write("logs/backend.log", "all good\napp ERROR failed for jo@example.com\n")
        settings = self.settings(outputDeviceId="device-77", privateThing="hidden-88")
        result = report(settings, Scrubber())
        text = result["text"]
        for part in ("gemini: yes", "grok: no", 'voiceName: "Kore"', "output device chosen: yes", "Python: 3."):
            self.assertIn(part, text)
        for part in ("zq9w", "device-77", "hidden-88", "jo@example.com"):
            self.assertNotIn(part, text)
        self.assertEqual(text.count("app ERROR failed for [email]"), 2)
        self.assertEqual(text.count("all good"), 1)
        self.assertEqual(result["logPath"], str(self.root / "logs" / "backend.log"))

    def test_the_computer_without_its_name(self):
        self.write("debug/20261229-101010-abcdef.jsonl", "x" * 1_500_000)
        with mock.patch("platform.node", return_value="my-own-machine"), mock.patch("os.getloadavg", side_effect=OSError):
            text = report(self.settings(patience="quick"), Scrubber())["text"]
        for part in ("App: v=", "Kiro Crew: ", "Python: 3.", "  memory: ", " GB free of ", "  debug logs: 1, 1.5 MB", "  aiohttp: 3.",
                     '  patience: "quick"', "  load: unknown", "  clock: 20"):
            self.assertIn(part, text)
        self.assertNotIn("my-own-machine", text)

    def test_updated_but_not_restarted(self):
        self.assertNotIn("not restarted", report(self.settings(), Scrubber())["text"])
        with mock.patch.object(support, "started_as", return_value={"app": "v=0.0.9 build=old"}):
            self.assertIn("not restarted since the update: v=0.0.9 build=old", report(self.settings(), Scrubber())["text"])

    def test_every_line_is_scrubbed(self):
        self.write("logs/backend.log", "one\ntwo")
        scrubber = mock.Mock(scrub=mock.Mock(return_value="S"))
        self.assertEqual(set(report(self.settings(), scrubber)["text"].split("\n")), {"S"})

    def test_missing_log(self):
        text = report(self.settings(), Scrubber())["text"]
        self.assertIn("output device chosen: no", text)
        self.assertTrue(text.endswith("Notable log lines:\n\nLast log lines:"))

    def test_line_limits(self):
        lines = [f"WARNING n{i}." for i in range(100)] + ["y " * 700]
        self.write("logs/backend.log", "\n".join(lines))
        text = report(self.settings(), Scrubber(), tail=3)["text"]
        notable, last = text.split("Notable log lines:\n")[1].split("\n\nLast log lines:\n")
        self.assertEqual(notable.split("\n"), lines[20:100])
        self.assertEqual(last.split("\n"), [*lines[98:100], lines[100][:1000]])
        self.assertTrue(report(self.settings(), Scrubber(), tail=0)["text"].endswith("Last log lines:"))

    def test_large_log_starts_at_a_whole_line(self):
        self.write("logs/backend.log", "first ERROR line\nsecond ERROR line")
        with mock.patch.object(support, "MAX_LOG_BYTES", 25):
            text = report(self.settings(), Scrubber())["text"]
        self.assertEqual(text.count("second ERROR line"), 2)
        self.assertNotIn("line\nsecond", text.replace("lines:\nsecond", ""))
