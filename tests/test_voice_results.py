"""The check that a change of the voice carries the results of its real voice cases."""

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
sys.path.insert(0, str(ROOT))

from tools import voice_evals, voice_results as check  # noqa: E402
from tools.voice_cases import CASES  # noqa: E402

CASE = '@case("x", reader="")\nasync def {}(c):\n    await c.says("{}")\n'
OLD = CASE.format("old_one", "hello")


class ThisRepository(unittest.TestCase):
    def test_the_files_of_the_voice_exist(self):
        for name in check.VOICE:
            self.assertTrue((ROOT / name).exists(), name)

    def test_every_case_is_found(self):
        self.assertEqual(set(check.cases_in((ROOT / check.CASES).read_text(encoding="utf-8"))), {c.name for c in CASES})

    def test_what_the_tool_prints_can_be_read(self):
        def run(n, ok):
            return voice_evals.Run(CASES[0], n, checks=[("says a | b", ok)], usd=0.01)
        runs = [run(1, True), run(2, False), run(3, True)]
        text = check.block("nova", "a" * 40, "2026-12-29 13:40", voice_evals.summary(runs), voice_evals.table(runs))
        (found,) = check.read("Before\n\n" + text.replace("\n", "\r\n") + "\nAfter")
        self.assertEqual((found.provider, found.commit, found.uncommitted, found.rows), ("nova", "a" * 40, False, {CASES[0].name: (2, 3)}))


class PullRequest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "-q", "-b", "main")
        self.commit({"backend/prompts.py": "a = 1\n", "ui/dist/x.mjs": "1\n", check.CASES: OLD, check.ENTRIES: "### one\n"})
        self.git("checkout", "-qb", "work")

    def git(self, *args):
        who = ["-c", "user.name=Jo", "-c", "user.email=jo@example.com", "-c", "commit.gpgsign=false"]
        return subprocess.run(["git", *who, *args], cwd=self.root, capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, files):
        for name, text in files.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        return self.git("rev-parse", "HEAD")

    def results(self, commit, *rows):
        return check.block("nova", commit, "2026-12-29 13:40", "", [f"| {name} | {passed} of {tried} |  |" for name, passed, tried in rows])

    def missing(self, text=""):
        return check.judge(text, "main", self.root)[0]

    def test_a_change_elsewhere_needs_nothing(self):
        self.commit({"ui/dist/x.mjs": "2\n"})
        self.assertEqual(self.missing(), [])

    def test_a_change_of_the_voice_needs_a_result(self):
        at = self.commit({"backend/prompts.py": "a = 2\n"})
        self.assertEqual(len(self.missing("I ran it, all fine")), 1)
        self.assertEqual(self.missing(self.results(at, ("old-one", 3, 3))), [])

    def test_a_case_that_does_not_exist_is_no_result(self):
        at = self.commit({"backend/prompts.py": "a = 2\n"})
        self.assertTrue(self.missing(self.results(at, ("made-up", 3, 3))))

    def test_new_and_changed_cases_must_run(self):
        at = self.commit({check.CASES: OLD.replace("hello", "bye") + CASE.format("new_one", "hi")})
        self.assertEqual(len(self.missing()), 2)
        self.assertIn("new-one", self.missing(self.results(at, ("old-one", 3, 3)))[0])
        self.assertEqual(self.missing(self.results(at, ("old-one", 3, 3)) + self.results(at, ("new-one", 3, 3))), [])

    def test_a_case_linked_to_a_behaviour_must_run(self):
        self.commit({check.ENTRIES: "### one\n- Real voice: `old-one`\n"})
        self.assertIn("old-one", self.missing()[0])

    def test_one_or_two_runs_are_not_enough(self):
        at = self.commit({"backend/prompts.py": "a = 2\n"})
        self.assertTrue(self.missing(self.results(at, ("old-one", 2, 2))))

    def test_a_failed_run_is_for_the_reviewer(self):
        at = self.commit({"backend/prompts.py": "a = 2\n"})
        self.assertEqual(check.judge(self.results(at, ("old-one", 2, 3)), "main", self.root), ([], ["old-one passed only 2 of 3."]))

    def test_results_from_before_a_later_change_do_not_count(self):
        at = self.commit({"backend/prompts.py": "a = 2\n"})
        self.commit({"ui/dist/x.mjs": "2\n"})
        self.assertEqual(self.missing(self.results(at, ("old-one", 3, 3))), [])
        self.commit({"backend/prompts.py": "a = 3\n"})
        self.assertIn("the voice changed after them", self.missing(self.results(at, ("old-one", 3, 3)))[1])

    def test_a_case_that_changed_after_its_run(self):
        at = self.commit({"backend/prompts.py": "a = 2\n"})
        self.commit({check.CASES: OLD.replace("hello", "bye")})
        self.assertIn("the case changed after it", self.missing(self.results(at, ("old-one", 3, 3)))[1])

    def test_merging_main_does_not_cost_another_run(self):
        at = self.commit({"backend/prompts.py": "a = 2\n"})
        self.git("checkout", "-q", "main")
        self.commit({"backend/line.py": "b = 1\n"})
        self.git("checkout", "-q", "work")
        self.git("merge", "-q", "--no-edit", "main")
        self.assertEqual(self.missing(self.results(at, ("old-one", 3, 3))), [])

    def test_code_that_nobody_else_has(self):
        at = self.commit({"backend/prompts.py": "a = 2\n"})
        for commit in ("b" * 40, at + ", with changes that are not committed"):
            self.assertTrue(self.missing(self.results(commit, ("old-one", 3, 3))))

    def test_the_tool_names_the_code(self):
        at = self.git("rev-parse", "HEAD")
        self.assertEqual(check.code_now(self.root), at)
        (self.root / "backend/prompts.py").write_text("a = 9\n", encoding="utf-8")
        self.assertEqual(check.code_now(self.root), at + ", with changes that are not committed")

    def test_not_needed_takes_a_reason_and_is_shown(self):
        self.commit({"backend/prompts.py": "a = 1  # one\n"})
        self.assertTrue(self.missing("Real voice: not needed, because no"))
        self.assertTrue(self.missing("<!-- Real voice: not needed, because it is only an example -->"))
        missing, notes = check.judge("Real voice: not needed, because only a comment changed.", "main", self.root)
        self.assertEqual((missing, "only a comment changed" in notes[0]), ([], True))

    def test_the_text_comes_from_the_event(self):
        at = self.commit({"backend/prompts.py": "a = 2\n"})
        event = self.root / "event.json"
        for body, code in ((None, 1), (self.results(at, ("old-one", 3, 3)), 0)):
            event.write_text(json.dumps({"pull_request": {"body": body}}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"GITHUB_EVENT_PATH": str(event)}), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(check.main(["--base", "main"], self.root), code)

    def test_a_base_that_is_not_there_does_not_pass(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(check.main(["--base", "0" * 40], self.root), 2)


if __name__ == "__main__":
    unittest.main()
