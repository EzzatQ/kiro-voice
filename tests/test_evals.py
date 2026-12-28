"""The evaluation set names only tests that exist, so nobody removes one without noticing what it stood for."""

import importlib
import unittest
from pathlib import Path

from tools import evals

HERE = Path(__file__).resolve().parent


def problem(check: str) -> str:
    file, title = evals.file_of(check)
    if file:
        path = HERE / file
        if not path.is_file():
            return "no such file"
        source = path.read_text(encoding="utf-8")
        # A title may be put together at run time: then its fixed beginning is looked for.
        words = title.split(" ")
        starts = [title, *(" ".join(words[:n]) + " ${" for n in range(len(words), 0, -1))] if file.startswith("ui/") else [title]
        return "" if any(quote + start in source for start in starts for quote in "'`") else "no such title"
    try:
        module, case, name = check.split(".")
        found = getattr(getattr(importlib.import_module(f"tests.{module}"), case), name)
    except (ValueError, ImportError, AttributeError) as e:
        return f"{type(e).__name__}: {e}"
    return "" if name.startswith("test_") and callable(found) else "not a test"


class TheList(unittest.TestCase):
    def setUp(self):
        self.entries = evals.read(evals.LIST.read_text(encoding="utf-8"))

    def test_every_entry_is_complete(self):
        names = [e.name for e in self.entries]
        self.assertGreater(len(names), 50)
        self.assertEqual(len(names), len(set(names)), "a name is used twice")
        for e in self.entries:
            with self.subTest(e.name):
                self.assertRegex(e.name, r"\A[a-z0-9]+(-[a-z0-9]+)*\Z")
                self.assertTrue(e.area and e.text)
                self.assertTrue(e.checks)
                self.assertEqual(len(e.checks), len(set(e.checks)))

    def test_every_check_exists(self):
        for check in {c for e in self.entries for c in e.checks}:
            with self.subTest(check):
                self.assertEqual(problem(check), "")

    def test_a_missing_check_is_noticed(self):
        for check in ("test_evals.TheList.test_gone", "test_gone.A.test_b", "TheList", "gone.test.mjs: x", "store.test.mjs: no such behaviour", "ui/call.shot.mjs: gone 390"):
            self.assertNotEqual(problem(check), "", check)

    def test_a_typo_is_an_error(self):
        for line in ("- test_a.B.test_c", "- Live: do it", "* `test_a.B.test_c`"):
            with self.assertRaises(ValueError, msg=line):
                evals.read(f"## A\n### b\nText.\n\n- `x.Y.test_z`\n{line}\n")


class Reporting(unittest.TestCase):
    ENTRY = evals.Behaviour("Area", "one", "Text.", ["a.B.test_c", "ui/x.spec.mjs: y"], [("call", "Say it.")], "Not yet.")

    def report(self, first, second):
        results = {"a.B.test_c": evals.Result(first, "why it broke"), "ui/x.spec.mjs: y": evals.Result(second)}
        return evals.state_of(self.ENTRY, results), evals.report([self.ENTRY], results)

    def test_the_worst_check_counts(self):
        self.assertEqual(self.report(evals.OK, evals.OK)[0], evals.OK)
        self.assertEqual(self.report(evals.OK, evals.KNOWN)[0], evals.KNOWN)
        self.assertEqual(self.report(evals.NOT_RUN, evals.KNOWN)[0], evals.NOT_RUN)
        state, text = self.report(evals.BROKEN, evals.KNOWN)
        self.assertEqual(state, evals.BROKEN)
        self.assertIn("a.B.test_c: why it broke", text)
        self.assertIn("1 BROKEN", text)
        self.assertIn("Not yet.", self.report(evals.OK, evals.KNOWN)[1])

    def test_a_test_that_did_not_run_is_not_ok(self):
        entry = evals.Behaviour("Area", "one", "Text.", ["ui/x.spec.mjs: y"])
        self.assertEqual(evals.run([entry], browser=False)["ui/x.spec.mjs: y"].state, evals.NOT_RUN)

    def test_steps_for_a_person(self):
        self.assertEqual(evals.live([self.ENTRY]), "In a real call\n- [ ] one: Say it.")


if __name__ == "__main__":
    unittest.main()
