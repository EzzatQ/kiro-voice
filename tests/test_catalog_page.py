"""The voices and languages the page offers are the ones the backend accepts."""

import json
import shutil
import unittest

from backend.catalog import LANGUAGES, VOICES
from tests.run_node import ROOT, node

PRINT = "import { VOICES, LANGUAGES } from '%s'; console.log(JSON.stringify([VOICES, LANGUAGES]))"


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class CatalogOfThePage(unittest.TestCase):
    def test_same(self):
        page = (ROOT / "ui/dist/languages.mjs").as_uri()
        voices, languages = json.loads(node("--input-type=module", "-e", PRINT % page).stdout)
        for name, shown, accepted in (("voices", voices, VOICES), ("languages", languages, LANGUAGES)):
            with self.subTest(name):
                self.assertEqual({k: sorted(v) for k, v in shown.items()}, {k: sorted(v) for k, v in accepted.items()})
