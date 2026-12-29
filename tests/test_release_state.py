"""This repository as it stands: do stamp, versions and changelog agree?"""

import re
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import release  # noqa: E402
import stamp_build  # noqa: E402

DIST = ROOT / "ui/dist"
# Wider than the tool's own patterns, so that an import it overlooks shows up here.
RELATIVE_IMPORT = re.compile(r"""\b(?:from|import)\s*\(?\s*(?:/\*.*?\*/\s*)?(['"`])(\.{1,2}/[^'"`]*)\1""")
STAMPED_URL = re.compile(r"""\bURL\(\s*(['"`])(\./[^'"`?]*\?v=[^'"`]*)\1""")


class Stamp(unittest.TestCase):
    def setUp(self):
        if not DIST.is_dir():
            self.skipTest("ui/ is not here")
        self.stamp = stamp_build.read_stamp(ROOT)

    def test_hash_is_current(self):
        self.assertEqual(
            self.stamp["UI_HASH"], stamp_build.ui_hash(ROOT), "the UI changed: run tools/stamp_build.py --dev"
        )

    def test_versions_agree(self):
        version = stamp_build.app_version(ROOT)
        self.assertEqual(self.stamp["VERSION"], version)
        build = stamp_build.parse_build(self.stamp["BUILD"])
        self.assertIsNotNone(build, f"not a build: {self.stamp['BUILD']!r}")
        self.assertEqual(build.version, version)

    def test_imports_carry_the_build_and_exist(self):
        for path in stamp_build.ui_files(ROOT):
            source = path.read_text(encoding="utf-8")
            for m in [*RELATIVE_IMPORT.finditer(source), *STAMPED_URL.finditer(source)]:
                if m[2] == "./voice/ort.mjs":        # somebody else's file: another version of it gets another name for the model
                    continue
                with self.subTest(file=path.name, address=m[2]):
                    name, _, query = m[2].partition("?")
                    self.assertEqual(query, f"v={self.stamp['BUILD']}")
                    self.assertTrue((DIST / name).is_file(), "no such file")


class Changelog(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.headings = re.findall(r"^## (.*)$", self.text, re.MULTILINE)

    def test_headings(self):
        self.assertEqual(self.headings[0], "[Unreleased]")
        versions, days = [], []
        for heading in self.headings[1:]:
            m = re.fullmatch(r"\[(\d+)\.(\d+)\.(\d+)\] [-–—] (\d{4}-\d{2}-\d{2})", heading)
            self.assertIsNotNone(m, f"not `[X.Y.Z] - YYYY-MM-DD`: {heading}")
            versions.append(tuple(map(int, m.groups()[:3])))
            days.append(date.fromisoformat(m[4]))
        self.assertEqual(versions, sorted(set(versions), reverse=True), "versions must fall")
        self.assertEqual(days, sorted(days, reverse=True), "dates must fall")

    def test_current_version_has_a_finished_section(self):
        self.assertIsNone(release.unfinished(self.text, stamp_build.app_version(ROOT)))


if __name__ == "__main__":
    unittest.main()
