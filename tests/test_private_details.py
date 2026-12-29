"""The check that keeps keys and personal details out of this repository. What it must find is put together here, so that it does not find this file."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import private_details as check  # noqa: E402

KEY = "AKIA" + "Q7RSTUVW" * 2
MAIL = "maria" + "@" + "somewhere.org"


def kinds(line, words=(), links=True):
    return list(check.details(line, list(words), links))


class Lines(unittest.TestCase):
    def test_what_is_found(self):
        for line, what in (
                (f"key = {KEY}", "an AWS key"),
                (f"write to {MAIL}", "an e-mail address"),
                ("cd /Us" + "ers/maria/work", "a home folder with a user name"),
                ("C:\\Us" + "ers\\maria", "a home folder with a user name"),
                ("account 4839" + "20175566", "12 digits, like an AWS account"),
                ("arn:aws:iam::4839" + "20175566:role/x", "12 digits, like an AWS account"),
                ("ssh 192.168" + ".1.20", "an address in a private network"),
                ("ssh 100.101" + ".7.8", "an address in a private network"),
                ("https://attic.tail1234.ts" + ".net/x", "the name of a computer in a private network"),
                ("http://attic" + ".local:8080", "the name of a computer in a private network"),
                ("see https://claude" + ".ai/code/abc", "a link or an id of a private chat"),
                ("message cmsg" + "_01abcDEF234567ghiJK", "a link or an id of a private chat")):
            with self.subTest(what=what, line=line[:12]):
                self.assertEqual(kinds(line), [what])

    def test_invented_examples_are_fine(self):
        for line in ("jo@example.com, ann@mail.example.org", "/Users/jo/app.py /home/runner/x ~/work", "111122223333 123456789012 999999999999",
                     "10.0.0.5:80 and 127.0.0.1", "aiohttp 3.14.5, icon@2x.png, actions/checkout@v7", "this.local.x = data.lan1", "1798538167646"):
            with self.subTest(line=line):
                self.assertEqual(kinds(line), [])

    def test_private_words(self):
        self.assertEqual(kinds("my Attic-Server is down", ["attic-server"]), ["a word from the list of private words"])
        self.assertEqual(kinds("atticism", ["attic"]), [])


class Repository(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "-q", "-b", "main")
        self.commit("a.txt", "hello\n", "Start")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        who = ["-c", "user.name=Jo", "-c", "user.email=jo@example.com", "-c", "commit.gpgsign=false"]
        return subprocess.run(["git", *who, *args], cwd=self.root, capture_output=True, text=True, check=True).stdout

    def commit(self, name, text, message):
        (self.root / name).write_text(text, encoding="utf-8")
        self.git("add", name)
        self.git("commit", "-qm", message)

    def run_it(self, *args, **env):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"GITHUB_EVENT_PATH": "", "GITHUB_ACTIONS": "", "PRIVATE_WORDS": "", **env}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = check.main(list(args) or ["--base", self.base], self.root)
        return code, out.getvalue()

    def test_clean(self):
        self.commit("a.txt", "hello jo@example.com\n", "More\n\nCo-Authored-By: Maria <" + MAIL + ">")
        self.assertEqual(self.run_it()[0], 0)

    def test_taken_out_later_it_is_still_in_the_history(self):
        self.commit("b.txt", f"one\nwrite to {MAIL}\n", "Add")
        self.commit("b.txt", "one\n", "Take it out")
        code, text = self.run_it()
        self.assertEqual(code, 1)
        self.assertRegex(text, r"commit \w{9}, b\.txt:2: an e-mail address")
        self.assertNotIn("\nb.txt", text)

    def test_never_shows_what_it_found(self):
        self.commit("b.txt", f"{KEY}\n{MAIL}\nattic-server\n", "Add")
        code, text = self.run_it(PRIVATE_WORDS="attic-server")
        self.assertEqual(code, 1)
        for private in (KEY, MAIL, "attic"):
            self.assertNotIn(private, text)

    def test_own_list_of_words(self):
        (self.root / ".private-words").write_text("# mine\nAttic\n", encoding="utf-8")
        self.commit("b.txt", "x\n", "Try it on the attic")
        code, text = self.run_it()
        self.assertEqual((code, "message:1: a word from the list" in text), (1, True))

    def test_the_text_of_a_pull_request(self):
        event = self.root / "event.json"
        event.write_text(json.dumps({"pull_request": {"title": "x", "body": f"ask {MAIL}, https://claude" + ".ai/code/abc", "head": {"ref": "b"}}}), encoding="utf-8")
        code, text = self.run_it(GITHUB_EVENT_PATH=str(event))
        self.assertEqual((code, text.count("the pull request's text:1:")), (1, 1))

    def test_what_can_not_be_read_does_not_pass(self):
        self.assertEqual(self.run_it("--base", "0" * 40)[0], 2)
        self.assertEqual(self.run_it("--base", "")[0], 2)

    def test_pictures_are_for_a_person(self):
        self.commit("shot.png", "x", "A picture")
        self.assertIn("shot.png", self.run_it()[1])


if __name__ == "__main__":
    unittest.main()
