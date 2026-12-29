"""Debug mode: what is written down of a call, and what never is."""

import json
import os
import stat
import tempfile
import unittest
from unittest import mock

from backend import trace
from backend.privacy import Scrubber, saved_secrets
from backend.providers import link as links
from backend.providers import nova, wire
from backend.providers.gemini import GeminiLink
from backend.providers.grok import GrokLink
from backend.providers.openai import OpenAILink
from backend.settings import Settings
from backend.trace import Recorder
from tests.call_fakes import KEY as SAVED_KEY
from tests.call_fakes import PCM, CallCase, news
from tests.fakes import Dialer, FakeSocket, soon
from tests.test_nova import FakeStream

TOOLS = [{"name": "start_task", "description": "Start it", "parameters": {"type": "object", "properties": {"a": {}}}}]


def recorder_of(case, on=True):
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    settings = Settings(folder.name)
    settings.update_config({"debugMode": on})
    settings.set_key("gemini", SAVED_KEY)
    return Recorder(settings, Scrubber(saved_secrets(settings.all_keys)))


def rows(recorder, **options):
    return recorder.read(recorder.list()[0]["id"], **options)["events"]


def kinds(events):
    return [row.get("kind") for row in events[1:]]


def what(row):
    return [part["what"] for part in row["parts"]]


class Files(unittest.TestCase):
    def setUp(self):
        self.r = recorder_of(self)

    def test_off_writes_nothing(self):
        r = recorder_of(self, on=False)
        log = r.begin(type="orchestrator")
        log.add("typed", text="hello")
        log.end()
        self.assertFalse(r.folder.exists())
        self.assertEqual(r.list(), [])

    def test_only_the_owner_can_read_it_and_it_stays(self):
        log = self.r.begin(type="direct", target="bot", name="Research")
        log.add("typed", text="hello")
        path = next(self.r.folder.iterdir())
        log.settle()
        self.assertEqual((stat.S_IMODE(self.r.folder.stat().st_mode), stat.S_IMODE(path.stat().st_mode)), (0o700, 0o600))
        self.assertTrue(self.r.list()[0]["live"])
        log.end()
        log.settle()
        after_restart = Recorder(self.r._settings, self.r._scrubber)
        [row] = after_restart.list()
        self.assertEqual((row["type"], row["target"], row["name"], row["live"]), ("direct", "bot", "Research", False))
        self.assertEqual(kinds(rows(after_restart)), ["typed", "end"])

    def test_no_credential_is_written(self):
        log = self.r.begin()
        aws = "AKIA" + "ABCDEFGH12345678"
        log.add("typed", text=f"my key is {SAVED_KEY}", args={"nested": [f"Bearer {'q' * 30}", aws]})
        log.sent(1, {"realtimeInput": {"text": f"use {SAVED_KEY}"}})
        log.sent(1, {"setup": {"sessionResumption": {"handle": "h-secret"}}})
        log.connection(1, "refused", f"bad key {SAVED_KEY}")
        log.words(links.Words("user", SAVED_KEY, final=True, whole=True))
        log.words(links.Words("assistant", SAVED_KEY))
        log.add("tidied", before=SAVED_KEY, after=aws)
        self.r.to_session("s1", SAVED_KEY)
        log.end()
        log.settle()
        written = next(self.r.folder.iterdir()).read_text()
        for secret in (SAVED_KEY, aws, "q" * 30, "h-secret"):
            self.assertNotIn(secret, written)
        self.assertIn(wire.MASK, written)

    def test_the_shared_copy_leaves_out_more(self):
        log = self.r.begin()
        log.sent(1, {"realtimeInput": {"text": "mail ann@example.com from 10.1.2.3 in /home/ann/work, account 111122223333"}})
        log.end()
        self.assertIn("ann@example.com", json.dumps(rows(self.r)))
        shared = json.dumps(rows(self.r, share=True))
        for private in ("ann", "10.1.2.3", "111122223333"):
            self.assertNotIn(private, shared)
        self.assertNotIn("wire", rows(self.r, share=True)[1])
        self.assertIn("mail [email]", shared)

    def test_reading_goes_on_where_it_stopped(self):
        log = self.r.begin()
        log.add("typed", text="one")
        first = self.r.read(log.id)
        self.assertTrue(first["live"])
        log.add("typed", text="two")
        more = self.r.read(log.id, first["next"])
        self.assertEqual([row["text"] for row in more["events"]], ["two"])
        self.assertEqual(self.r.read(log.id, more["next"])["events"], [])
        with mock.patch.object(trace, "PAGE", 10):
            page = self.r.read(log.id)
            self.assertEqual((len(page["events"]), page["more"]), (1, True))

    def test_a_line_that_was_cut_off_is_not_read_for_ever(self):
        log = self.r.begin()
        log.end()
        with next(self.r.folder.iterdir()).open("ab") as file:
            file.write(b'{"n": 9, "ki')
        got = self.r.read(log.id)
        self.assertEqual((kinds(got["events"]), got["more"], got["live"]), (["end"], False, False))

    def test_delete(self):
        first, second = self.r.begin(), None
        first.end()
        second = self.r.begin()
        for bad in ("../config", "x", first.id + "/..", "20260101-000000-abcdef"):
            with self.assertRaises(KeyError):
                self.r.delete(bad)
        self.r.delete(first.id)
        self.assertEqual([row["id"] for row in self.r.list()], [second.id])
        self.r.delete_all()     # also the one that is being written
        second.add("typed", text="after")
        self.assertEqual((self.r.list(), list(self.r.folder.iterdir())), ([], []))

    def test_old_logs_go_only_when_the_owner_chose_a_time(self):
        now = [1_800_000_000.0]
        self.r._now = lambda: now[0]
        ids = []
        for days_ago in (31, 29):
            made = self.r.begin()
            made.end()
            made.settle()
            ended = now[0] - days_ago * trace.DAY
            head = json.dumps({"format": 1, "id": made.id, "at": ended - 60})
            self.r._path(made.id).write_text(head + "\n")
            os.utime(self.r._path(made.id), (ended, ended))
            ids.append(made.id)
        running = self.r.begin()
        running.settle()
        os.utime(self.r._path(running.id), (1, 1))
        self.r.expire()
        self.assertEqual(len(self.r.list()), 3)
        self.r._settings.update_config({"debugDays": 30})
        self.r.expire()
        self.assertEqual({row["id"] for row in self.r.list()}, {ids[1], running.id})

    def test_turned_off_during_a_call(self):
        log = self.r.begin()
        self.r._settings.update_config({"debugMode": False})
        self.r.settings_changed()
        log.add("typed", text="later")
        self.assertEqual(kinds(rows(self.r)), ["end"])

    def test_trouble_with_the_disk_never_reaches_the_call(self):
        log = self.r.begin()
        with mock.patch.object(log, "_file") as file, self.assertLogs("kiro-voice", "WARNING"):
            file.write.side_effect = OSError("full")
            log.add("typed", text="x")
            log.settle()
        log.add("typed", text="y")
        log.end()
        with mock.patch.object(os, "open", side_effect=OSError), self.assertLogs("kiro-voice", "WARNING"):
            self.r.begin().add("typed", text="z")

    def test_one_log_has_a_limit(self):
        with mock.patch.object(trace, "MAX_LOG", 700):
            log = self.r.begin()
            for _ in range(9):
                log.add("typed", text="x" * 90)
            log.settle()
        self.assertEqual(kinds(rows(self.r))[-1], "full")
        self.assertLess(self.r.list()[0]["bytes"], 800)
        self.assertFalse(self.r.list()[0]["live"])


class Lines(unittest.TestCase):
    def setUp(self):
        self.r = recorder_of(self)
        self.log = self.r.begin()

    def said(self):
        return [(row["kind"], row["text"]) for row in rows(self.r) if row.get("kind") in ("heard", "said")]

    def test_pieces_become_one_line(self):
        for role, text in (("user", "What "), ("user", "now? "), ("assistant", "Two "), ("assistant", "things.")):
            self.log.words(links.Words(role, text))
        self.log.turn()
        self.assertEqual(self.said(), [("heard", "What now?"), ("said", "Two things.")])

    def test_a_line_that_is_corrected_is_written_once(self):
        self.log.words(links.Words("user", "Whit", whole=True, item="1"))
        self.log.add("cut")
        self.log.words(links.Words("user", "What now?", whole=True, final=True, item="1"))
        self.log.words(links.Words("user", "never finished", whole=True, item="2"))
        self.log.turn()
        self.assertEqual(self.said(), [("heard", "What now?"), ("heard", "never finished")])

    def test_sound_is_counted_and_not_kept(self):
        self.log.sent(1, b"\x01\x02" * 16_000)
        self.log.heard(b"\x01\x02" * 48_000)
        self.log.turn()
        [turn] = [row for row in rows(self.r) if row.get("kind") == "turn"]
        self.assertEqual((turn["microphone"], turn["voice"]), (1.0, 2.0))

    def test_causes(self):
        first = self.log.add("tool")
        other = recorder_of(self).begin()
        with self.log.because(first):
            self.log.add("line")
            self.assertEqual(other.cause(), 0)
        self.log.add("cut")
        self.assertEqual([row.get("because") for row in rows(self.r)[1:]], [None, 1, None])


class Vendors(unittest.IsolatedAsyncioTestCase):
    """Read back from the messages that really went out."""

    def setUp(self):
        self.r = recorder_of(self)
        self.setup = links.Setup(lambda tag: f"Speak {tag}.", TOOLS, key="k" * 20, trace=self.r.begin())

    def sent(self):
        return [row for row in rows(self.r) if row.get("kind") == "sent"]

    async def nova(self, **more):
        self.streams = []

        async def opener():
            self.streams.append(FakeStream())
            return self.streams[-1]
        link = nova.NovaLink(self.setup, opener=opener, tick=0.005)
        self.addAsyncCleanup(link.close)
        patcher = mock.patch.object(nova, "VERDICT_SECONDS", 0.01)
        patcher.start()
        self.addCleanup(patcher.stop)
        await link.open()
        return link

    async def test_nova(self):
        link = await self.nova()
        await link.note("[SESSION EVENT] done")
        link._open_calls["c1"] = link._conn
        await link.answer("c1", "start_task", {"ok": True})
        await link.renew()
        await link.close()
        got = self.sent()
        self.assertEqual([what(row) for row in got], [
            ["settings", "tools"], ["instructions"], ["microphone"], ["note"], ["result"],
            ["settings", "tools"], ["instructions"], ["history"], ["microphone"], ["goodbye"], ["goodbye"]])
        self.assertEqual([row["conn"] for row in got], [1] * 5 + [2] * 4 + [1, 2])
        self.assertEqual(got[0]["parts"][1]["tools"], [{**TOOLS[0]}])
        self.assertEqual(got[1]["parts"][0]["text"], "Speak en-US.")
        self.assertEqual(got[4]["parts"][0], {"what": "result", "id": "c1", "text": '{"ok": true}'})
        self.assertIn("[SESSION EVENT] done", got[7]["parts"][0]["text"])
        # word for word what the stream was given, without the sound
        given = [e for e in self.streams[0].sent if "audioInput" not in e]
        self.assertEqual([m for row in got if row["conn"] == 1 for m in row["wire"]], given)
        states = [(row["conn"], row["state"]) for row in rows(self.r) if row.get("kind") == "connection"]
        self.assertEqual(states, [(1, "opening"), (1, "ready"), (2, "opening"), (2, "ready"), (1, "closed"), (2, "closed")])

    async def test_nova_refuses_the_first_opening(self):
        """Each attempt is a connection of its own, so the context is that of the one Nova took."""
        class Filtering(FakeStream):
            async def send(self, event):
                await super().send(event)
                if "Badword" in event.get("textInput", {}).get("content", ""):
                    self.q.put_nowait(ValueError("blocked by our content filters"))

        async def opener():
            return Filtering()
        self.setup.instructions = lambda _tag: "Be kind.\n<<<SESSION_DATA\nBadword.\nEND_SESSION_DATA>>>"
        link = nova.NovaLink(self.setup, opener=opener)
        self.addAsyncCleanup(link.close)
        with mock.patch.object(nova, "VERDICT_SECONDS", 0.05):
            await link.open()
        states = [(row["conn"], row["state"]) for row in rows(self.r) if row.get("kind") == "connection"]
        self.assertEqual(states, [(1, "opening"), (1, "refused"), (2, "opening"), (2, "ready")])
        told = [(row["conn"], part["text"]) for row in self.sent() for part in row["parts"] if part["what"] == "instructions"]
        self.assertIn("Badword", told[0][1])
        self.assertEqual(told[1], (2, "Be kind.\n(left out)"))

    async def test_gemini(self):
        first, second = FakeSocket({"setupComplete": {}}), FakeSocket({"setupComplete": {}})
        link = GeminiLink(self.setup, Dialer(first, second))
        await soon(link.open())
        await link.note("news")
        await link.answer("c1", "start_task", {"ok": True})
        await link.speak("de-DE")
        link._handle = "h1"
        await soon(link.renew())
        await link.close()
        got = self.sent()
        self.assertEqual([what(row) for row in got], [["instructions", "tools", "settings"], ["note"], ["result"],
                                                     ["instructions"], ["instructions", "tools", "settings"]])
        self.assertEqual(got[2]["parts"][0]["name"], "start_task")
        self.assertEqual(got[4]["wire"][0]["setup"]["sessionResumption"], {"handle": wire.MASK})
        self.assertEqual(second.sent[0]["setup"]["sessionResumption"], {"handle": "h1"})      # the real one still goes out
        opened = [row["resumed"] for row in rows(self.r) if row.get("state") == "opening"]
        self.assertEqual(opened, [False, True])

    async def test_openai_and_grok(self):
        for made in (OpenAILink, GrokLink):
            with self.subTest(made.name):
                self.setup.trace = self.r.begin()
                link = made(self.setup, Dialer(FakeSocket(None)))
                await soon(link.open())
                await link.hear(b"\x00" * 3200)
                await link.note("news")
                await link.answer("c1", "start_task", {"ok": True})
                await link.quiet()
                await link.close()
                log = self.r.current.id
                got = [row for row in self.r.read(log)["events"] if row.get("kind") == "sent"]
                self.assertEqual([what(row) for row in got],
                                 [["instructions", "tools", "settings"], ["note"], ["result"], ["ask"]])

    async def test_a_refused_connection(self):
        async def refuse(_url, _headers):
            raise OSError("no route")
        with self.assertRaises(ConnectionError):
            await GeminiLink(self.setup, refuse).open()
        last = rows(self.r)[-1]
        self.assertEqual((last["state"], last["reason"]), ("refused", "OSError: no route"))

    def test_a_message_that_is_not_known_is_still_there(self):
        self.setup.trace.sent(1, {"brandNew": {"a": 1}})
        [row] = self.sent()
        self.assertEqual((row["parts"], row["wire"]), ([], [{"brandNew": {"a": 1}}]))


class InACall(CallCase):
    async def start(self, **more):
        self.settings.update_config({"debugMode": True})
        self.recorder = Recorder(self.settings, Scrubber(), clock=self.time)
        self.new(desk=True, record=self.recorder.begin)
        await self.say("start", **more)

    def events(self, *wanted):
        return [row for row in rows(self.recorder) if row.get("kind") in wanted]

    async def test_the_header(self):
        await self.start()
        head = rows(self.recorder)[0]
        self.assertEqual((head["type"], head["target"], head["provider"], head["model"]),
                         ("orchestrator", "", "gemini", "gemini/gemini-4-live"))
        self.desk.view = lambda: {"sessions": [{"key": "s1", "title": "Build"}]}
        await self.call.close()
        await self.start(sessionKey="dashboard:s1")
        with mock.patch.object(self.recorder, "_live", return_value=False):
            heads = [row for row in self.recorder.list() if row["type"] == "direct"]
        self.assertEqual([(row["target"], row["key"], row["name"]) for row in heads], [("session", "s1", "Build")])

    async def test_the_header_names_the_browser_and_nothing_the_page_makes_up(self):
        await self.start(device={"browser": "Chrome/143\nforged", "touch": 5, "secret": "x", "microphone": "a" * 500})
        self.assertEqual(rows(self.recorder)[0]["device"], {"browser": "Chrome/143 forged", "microphone": "a" * 300})
        await self.call.close()
        await self.start(device="odd")
        with mock.patch.object(self.recorder, "_live", return_value=False):
            self.assertIn({}, [row["device"] for row in self.recorder.list()])

    async def test_the_page_is_told_which_log_it_is(self):
        await self.start()
        self.assertEqual(self.page.of("state")[-1]["debug"], self.recorder.list()[0]["id"])

    async def test_an_update_and_what_the_voice_was_told_belong_together(self):
        await self.start()
        told = []

        async def note(text):
            told.append(self.call._trace.cause())
        self.link.note = note
        self.desk.waiting.append(new := news("s1"))
        new.title, new.text = "Fix it", "It works."
        await self.desk.listener(new)
        await self.desk.listener(new)       # the same one again is one event
        await self.time.advance(1)
        [update] = self.events("update")
        self.assertEqual((update["name"], update["status"], update["text"]), ("Fix it", "done", "It works."))
        self.assertEqual(told[:1], [update["n"]])

    async def test_a_tool_its_effects_and_its_end(self):
        await self.start()

        async def execute(name, args):
            self.recorder.to_session("s1", "please build")
            return {"ok": True}
        self.desk.execute = execute
        await self.happen(links.Call("c1", "start_task", {"title": "Build"}))
        [tool], [sent], [done] = self.events("tool"), self.events("to_session"), self.events("tool_done")
        self.assertEqual((tool["name"], tool["args"]), ("start_task", {"title": "Build"}))
        self.assertEqual((sent["because"], done["because"], done["ok"]), (tool["n"], tool["n"], True))

    async def test_who_is_on_the_line(self):
        await self.start()
        self.desk.view = lambda: {"direct": "the Bot Research", "directKey": "research"}
        for _ in range(2):
            await self.call._desk_changed()
        self.assertEqual([(row["key"], row["name"]) for row in self.events("line")], [("research", "the Bot Research")])

    async def test_typed_choosing_renewing_and_the_end(self):
        await self.start()
        await self.say("text", text="hello")
        await self.say("connect", to="s1")
        await self.happen(links.Leaving("10s"))
        await self.happen(links.Sound(PCM), links.Words("assistant", "Hi."), links.TurnDone())
        await self.say("stop")
        got = kinds(rows(self.recorder))
        for kind in ("typed", "chosen", "renew", "said", "turn", "stop", "end"):
            self.assertIn(kind, got)
        self.assertEqual(got[-1], "end")

    async def test_a_call_that_cannot_connect_is_kept(self):
        def refuse(link):
            link.failing["open"] = ConnectionError("no answer")
        self.prepare = refuse
        await self.start()
        self.assertEqual(kinds(rows(self.recorder)), ["error", "end"])
        self.assertFalse(self.recorder.list()[0]["live"])


class Routes(unittest.TestCase):
    def test_the_bug_report_has_none_of_it(self):
        from backend import support
        r = recorder_of(self)
        r.begin().add("typed", text="a private sentence")
        report = support.report(r._settings, Scrubber())
        self.assertNotIn("a private sentence", report["text"])


if __name__ == "__main__":
    unittest.main()
