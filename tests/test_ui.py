"""Runs the browser modules' own tests (tests/*.test.mjs) with Node."""

import os
import unittest
from pathlib import Path

from tests.run_node import node

HERE = Path(__file__).resolve().parent
OLDEST_NODE = 22


def node_problem() -> str | None:
    try:
        version = node("--version").stdout.strip()
    except FileNotFoundError:
        return "Node is not installed"
    if int(version.removeprefix("v").split(".")[0]) < OLDEST_NODE:
        return f"Node {version} is older than {OLDEST_NODE}"
    return None


class BrowserModules(unittest.TestCase):
    def test_node_tests_pass(self):
        if problem := node_problem():
            if os.environ.get("CI"):
                self.fail(problem)
            self.skipTest(problem)
        files = sorted(HERE.glob("*.test.mjs"))
        if not files:
            # Without a file `node --test` would search the whole repository.
            self.skipTest("there is no tests/*.test.mjs")
        run = node("--test", *files, timeout=120)
        self.assertEqual(run.returncode, 0, f"\n{run.stdout}\n{run.stderr}")


if __name__ == "__main__":
    unittest.main()
