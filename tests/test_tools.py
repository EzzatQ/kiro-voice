"""tools/stamp_build.py and tools/release.py on a small tree of their own."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import release  # noqa: E402
import stamp_build  # noqa: E402

DAY = date(2031, 4, 5)
NEXT_DAY = date(2031, 4, 6)

# Odd spacing and a nested version: only the top-level value may change.
APP_JSON = """{
  "name": "sample",
  "needs": {"version": "1.0.0"},
  "version":  "1.0.0",
  "tags": ["a",   "b"]
}
"""
BUILD_MJS = """// Written by a tool.
export const VERSION = '1.0.0';
export const BUILD = '1.0.0-20310404.3';
export const UI_HASH = 'pending';
export const label = () => `v${VERSION}`;
"""
INDEX_MJS = """import { h } from 'react';
import { BUILD } from './build.mjs?v=old';
import './side-effect.mjs';
import {
  a,
} from "./panel.mjs";
export { b } from './panel.mjs?v=1.0.0-20310404.3';
const later = () => import('./panel.mjs');
const worklet = new URL('./capture.js?v=old', import.meta.url);
const picture = new URL('./plain.js', import.meta.url);
const text = 'see ./panel.mjs?v=old';
"""
CHANGELOG = """# Changelog

Words about this file.

## [Unreleased]

### Added

- A new thing.

## [1.0.0] – 2031-04-04

First version.

- It works.

## [0.9.0] - 2031-01-01

- TODO describe
"""


class Tree(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.dist = self.root / "ui/dist"
        self.dist.mkdir(parents=True)
        self.put("app.json", APP_JSON)
        self.put("CHANGELOG.md", CHANGELOG)
        self.put("ui/dist/build.mjs", BUILD_MJS)
        self.put("ui/dist/index.mjs", INDEX_MJS)
        self.put("ui/dist/panel.mjs", "import { BUILD } from './build.mjs';\nexport const a = 1, b = 2;\n")
        self.put("ui/dist/side-effect.mjs", "globalThis.seen = true;\n")
        self.put("ui/dist/capture.js", "registerProcessor('capture', class {});\n")

    def put(self, name, text):
        (self.root / name).write_bytes(text.encode())

    def get(self, name):
        return (self.root / name).read_bytes().decode()

    def replace(self, name, old, new):
        text = self.get(name)
        self.assertIn(old, text)
        self.put(name, text.replace(old, new, 1))

    def files(self):
        return {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def run_tool(self, tool, *argv, today=DAY):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tool.main(list(argv), self.root, today)
        return code, out.getvalue(), err.getvalue()

    def stamp(self, *argv, today=DAY):
        code, _, err = self.run_tool(stamp_build, *argv, today=today)
        self.assertEqual((code, err), (0, ""))
        return stamp_build.read_stamp(self.root)["BUILD"]

    def assert_refused(self, tool, *argv, says):
        before = self.files()
        code, out, err = self.run_tool(tool, *argv)
        self.assertEqual((code, out), (2, ""))
        self.assertIn(says, err)
        self.assertEqual(self.files(), before)


class Stamp(Tree):
    def test_writes_every_place(self):
        code, out, err = self.run_tool(stamp_build, "1.1.0")
        digest = stamp_build.ui_hash(self.root)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(len(out.splitlines()), 1)
        self.assertIn("1.1.0-20310405.1", out)
        self.assertIn(digest, out)
        self.assertRegex(digest, r"\A[0-9a-f]{16}\Z")

        self.assertEqual(self.get("app.json"), APP_JSON.replace('"version":  "1.0.0"', '"version":  "1.1.0"'))
        self.assertEqual(
            self.get("ui/dist/build.mjs"),
            BUILD_MJS.replace("'1.0.0'", "'1.1.0'")
            .replace("1.0.0-20310404.3", "1.1.0-20310405.1")
            .replace("pending", digest),
        )
        tag = "?v=1.1.0-20310405.1"
        self.assertEqual(
            self.get("ui/dist/index.mjs"),
            INDEX_MJS.replace("build.mjs?v=old'", f"build.mjs{tag}'")
            .replace("side-effect.mjs", f"side-effect.mjs{tag}")
            .replace('panel.mjs"', f'panel.mjs{tag}"')
            .replace("panel.mjs?v=1.0.0-20310404.3", f"panel.mjs{tag}")
            .replace("import('./panel.mjs')", f"import('./panel.mjs{tag}')")
            .replace("capture.js?v=old", f"capture.js{tag}"),
        )
        self.assertIn(f"'./build.mjs{tag}'", self.get("ui/dist/panel.mjs"))

    def test_import_forms_without_spaces(self):
        source = """import{a}from"./a.mjs";import"./b.mjs";import(/* later */ './c.mjs?v=1');Array.from('./d.mjs')"""
        self.assertEqual(
            stamp_build.with_suffix(source, "?v=2"),
            """import{a}from"./a.mjs?v=2";import"./b.mjs?v=2";import(/* later */ './c.mjs?v=2');Array.from('./d.mjs')""",
        )

    def test_counts_per_day_and_version(self):
        self.assertEqual(self.stamp(), "1.0.0-20310405.1")
        self.assertEqual(self.stamp(), "1.0.0-20310405.2")
        self.assertEqual(self.stamp("1.0.0"), "1.0.0-20310405.3")
        self.assertEqual(self.stamp("--dev"), "1.0.0+dev.20310405.4")
        self.assertEqual(self.stamp("--dev"), "1.0.0+dev.20310405.5")
        self.assertEqual(self.stamp("--dev", today=NEXT_DAY), "1.0.0+dev.20310406.1")
        self.assertEqual(self.stamp("1.1.0", today=NEXT_DAY), "1.1.0-20310406.1")

    def test_hash_ignores_stamps_only(self):
        first = stamp_build.ui_hash(self.root)
        self.stamp("1.1.0")
        self.stamp("--dev")
        self.assertEqual(stamp_build.ui_hash(self.root), first)

        self.put("ui/dist/notes.txt", "not a module")
        self.assertEqual(stamp_build.ui_hash(self.root), first)

        (self.dist / "capture.js").rename(self.dist / "record.js")
        renamed = stamp_build.ui_hash(self.root)
        self.assertNotEqual(renamed, first)
        self.replace("ui/dist/record.js", "class {}", "class { x }")
        self.assertNotEqual(stamp_build.ui_hash(self.root), renamed)

    def test_refuses_the_current_version_after_a_dev_build(self):
        self.stamp("--dev")
        self.assert_refused(stamp_build, says="--dev")
        self.assert_refused(stamp_build, "1.0.0", says="release.py")
        self.assertEqual(self.stamp("1.0.1"), "1.0.1-20310405.1")

    def test_refuses_the_current_version_after_a_change(self):
        self.stamp()
        self.replace("ui/dist/panel.mjs", "a = 1", "a = 3")
        self.assert_refused(stamp_build, says="--dev")
        self.assert_refused(stamp_build, "1.0.0", says="--dev")
        self.assertEqual(self.stamp("--dev"), "1.0.0+dev.20310405.2")

    def test_pending_allows_the_current_version(self):
        self.stamp("--dev")
        digest = stamp_build.ui_hash(self.root)
        self.replace("ui/dist/build.mjs", digest, "pending")
        self.assertEqual(self.stamp("1.0.0"), "1.0.0-20310405.2")
        self.assertEqual(stamp_build.read_stamp(self.root)["UI_HASH"], digest)

    def test_first_stamp_ever(self):
        self.replace("ui/dist/build.mjs", "1.0.0-20310404.3", "")
        self.assertEqual(self.stamp(), "1.0.0-20310405.1")

    def test_refuses_wrong_arguments(self):
        self.assert_refused(stamp_build, "--dev", "1.1.0", says="stamp_build.py --dev")
        self.assert_refused(stamp_build, "1.1.0", "--dev", says="stamp_build.py --dev")
        for version in ("1.1", "v1.1.0", "1.1.0-rc1", "01.1.0", "1.1.0\n", ""):
            self.assert_refused(stamp_build, version, says="stamp_build.py 1.4.0")
        self.assert_refused(stamp_build, "--force", says="stamp_build.py --dev")
        self.assert_refused(stamp_build, "1.1.0", "1.2.0", says="stamp_build.py --dev")

    def test_refuses_a_broken_build_file(self):
        self.replace("ui/dist/build.mjs", "export const UI_HASH", "const UI_HASH")
        self.assert_refused(stamp_build, "1.1.0", says="UI_HASH")
        (self.dist / "build.mjs").unlink()
        self.assert_refused(stamp_build, "1.1.0", says="missing")


class Release(Tree):
    def test_release(self):
        code, out, err = self.run_tool(release, "1.1.0")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("RELEASING.md", out)
        self.assertIn("git tag v1.1.0", out)
        self.assertEqual(
            self.get("CHANGELOG.md"),
            CHANGELOG.replace("## [Unreleased]\n", "## [Unreleased]\n\n## [1.1.0] - 2031-04-05\n"),
        )
        self.assertEqual(json.loads(self.get("app.json"))["version"], "1.1.0")
        self.assertEqual(stamp_build.read_stamp(self.root)["BUILD"], "1.1.0-20310405.1")
        self.assertEqual(self.run_tool(release, "--check", "v1.1.0"), (0, "", ""))

    def test_refusals(self):
        for version in ("1.1", "v1.1.0", "next"):
            self.assert_refused(release, version, says="release.py 1.4.0")
        self.assert_refused(release, "1.0.0", says="already")
        self.replace("CHANGELOG.md", "- A new thing.\n", "")
        self.assert_refused(release, "1.1.0", says="Unreleased")
        self.replace("CHANGELOG.md", "## [Unreleased]\n\n### Added\n\n", "")
        self.assert_refused(release, "1.1.0", says="Unreleased")

    def test_a_refused_stamp_leaves_the_changelog_alone(self):
        self.stamp("1.2.0")
        self.stamp("--dev")
        self.assert_refused(release, "1.2.0", says="stamp_build.py --dev")

    def test_notes(self):
        self.assertEqual(self.run_tool(release, "--notes", "1.0.0"), (0, "First version.\n\n- It works.\n", ""))
        self.replace("CHANGELOG.md", "First version.\n\n- It works.\n", "")
        for version, reason in (("1.0.0", "empty"), ("0.9.0", "TODO"), ("3.0.0", "no section")):
            code, out, err = self.run_tool(release, "--notes", version)
            self.assertEqual((code, out), (1, ""))
            self.assertIn(reason, err)

    def test_usage(self):
        for argv in ([], ["--notes"], ["--check"], ["--dev"], ["1.1.0", "1.2.0"], ["--check", "v1.0.0", "x"]):
            self.assert_refused(release, *argv, says="--notes")

    def test_runs_as_a_script(self):
        for tool in ("stamp_build.py", "release.py"):
            run = subprocess.run(
                [sys.executable, ROOT / "tools" / tool, "--unknown"], capture_output=True, text=True, timeout=30
            )
            self.assertEqual((run.returncode, run.stdout), (2, ""))
            self.assertNotIn("Traceback", run.stderr)


class Check(Tree):
    def setUp(self):
        super().setUp()
        release.prepare(self.root, "1.1.0", DAY)

    def assert_not_ready(self, reason, tag="v1.1.0"):
        before = self.files()
        code, out, err = self.run_tool(release, "--check", tag)
        self.assertEqual((code, out), (1, ""))
        self.assertIn(reason, err)
        self.assertEqual(self.files(), before)

    def test_ready(self):
        self.assertEqual(self.run_tool(release, "--check", "v1.1.0"), (0, "", ""))

    def test_tag(self):
        for tag in ("v1.1.1", "1.1.0", "v1.1.0-rc1"):
            self.assert_not_ready("the tag is", tag)

    def test_section(self):
        self.replace("CHANGELOG.md", "A new thing", "TODO")
        self.assert_not_ready("TODO")
        self.replace("CHANGELOG.md", "- TODO.\n", "")
        self.assert_not_ready("empty")
        self.replace("CHANGELOG.md", "## [1.1.0]", "## [1.0.9]")
        self.assert_not_ready("no section")

    def test_unreleased_entries(self):
        self.replace("CHANGELOG.md", "## [Unreleased]\n", "## [Unreleased]\n\n- One more.\n")
        self.assert_not_ready("under Unreleased")

    def test_build(self):
        self.replace("ui/dist/build.mjs", "1.1.0-20310405.1", "1.0.0-20310405.1")
        self.assert_not_ready("not a build of 1.1.0")
        self.replace("ui/dist/build.mjs", "1.0.0-20310405.1", "")
        self.assert_not_ready("no build")
        self.stamp("--dev")
        self.assert_not_ready("dev build")

    def test_version_in_the_ui(self):
        self.replace("ui/dist/build.mjs", "VERSION = '1.1.0'", "VERSION = '1.0.0'")
        self.assert_not_ready("app.json has 1.1.0")

    def test_changed_ui(self):
        self.replace("ui/dist/panel.mjs", "a = 1", "a = 3")
        self.assert_not_ready("the UI changed")


if __name__ == "__main__":
    unittest.main()
