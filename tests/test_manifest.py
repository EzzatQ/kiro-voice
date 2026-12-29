"""app.json against the platform's rules and what this app promises."""

import json
import os
import re
import struct
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

APP = json.loads((ROOT / "app.json").read_text(encoding="utf-8"))
ICON_SOURCE = "assets/icon.svg"

# Written out on purpose: a new permission is a decision, not a side effect.
PERMISSIONS = {
    "api": [
        "/apps/kiro-voice/api",
        "/apps/kiro-voice/api/*",
        "/api/chat",
        "/api/chat/slots",
        "/api/chat/slots/*",
        "=/api/memory/episodic/search",
        "=/api/upload/file",
        "/api/notifications/push",
    ],
    "events": ["slots:user"],
    "sessionApproval": True,
    "memberThreads": True,
    "chatLaunch": {
        "keyPrefix": "kiro-voice-setup-",
        "agents": ["kirocrew"],
        "memoryModes": ["persistent"],
    },
    "network": True,
    "storage": True,
    "memory": "shared",
    "chatSlots": True,
    "crewApi": ["responses:write", "bots:chat", "bots:read"],
}

IMPORT = re.compile(
    r"""(?:(?:^|;)\s*(?:import|export)\b[^'"`;]*?\bfrom\s*|(?:^|;)\s*import\s*|(?<![\w.$])import\s*\(\s*(?:/\*.*?\*/\s*)?)"""
    r"""(['"`])(.*?)\1""",
    re.MULTILINE,
)
SIBLING = re.compile(r"\./[\w.-]+\.m?js(?:\?v=.*)?")
SHARED_MODULES = {"react", "react-dom/client", "@kirocrew/app-sdk", "@kirocrew/app-sdk/ui", "@tanstack/react-query"}
FORBIDDEN_IN_BROWSER = (
    "wss://",
    "api.x.ai",
    "api.openai.com",
    "generativelanguage.googleapis.com",
    "/api/chat",
)
VENDOR_KEY = re.compile(r"(?<![\w-])(?:AIza[\w-]{20,}|xai-[\w-]{16,}|sk-[\w-]{16,})")


def need(testcase: unittest.TestCase, folder: str) -> Path:
    if not (ROOT / folder).is_dir():
        testcase.skipTest(f"{folder}/ is not here")
    return ROOT / folder


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise AssertionError(f"{path.name} is not a PNG")
    return struct.unpack(">II", head[16:24])


def keys_in(value) -> set[str]:
    if isinstance(value, dict):
        return set(value).union(*map(keys_in, value.values()))
    if isinstance(value, list):
        return set().union(*map(keys_in, value))
    return set()


class StorePage(unittest.TestCase):
    def test_texts(self):
        self.assertEqual(APP["displayName"], "Kiro Voice")
        m = re.match(r"(.+?\.)\s+\S", APP["description"], re.DOTALL)
        self.assertIsNotNone(m, "the description needs a first sentence with a full stop, and more after it")
        self.assertLess(len(m[1]), 200)

    def test_tags_and_highlights(self):
        tags = APP["tags"]
        self.assertTrue(1 <= len(tags) <= 10)
        self.assertEqual(len(tags), len(set(tags)))
        for tag in tags:
            self.assertRegex(tag, r"\A[a-z0-9-]{1,24}\Z")
        self.assertTrue(1 <= len(APP["highlights"]) <= 10)
        for highlight in APP["highlights"]:
            self.assertTrue(1 <= len(highlight) <= 120, highlight)

    def test_links(self):
        self.assertTrue(1 <= len(APP["links"]) <= 6)
        for link in APP["links"]:
            self.assertTrue(link["label"].strip())
            self.assertRegex(link["url"], r"\Ahttps://[^\s/]+")

    def test_platforms(self):
        systems = set(APP["platform"]["os"])
        self.assertLessEqual({"macos", "linux"}, systems)
        self.assertLessEqual(systems, {"macos", "linux", "windows"})

    def test_registry_entry(self):
        (entry,) = json.loads((ROOT / "app-registry.json").read_text(encoding="utf-8"))
        self.assertEqual((entry["name"], entry["branch"]), (APP["name"], "main"))
        self.assertIn(entry["gitUrl"], [link["url"] for link in APP["links"]])
        readme = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
        self.assertIn(f"   {entry['gitUrl']}", readme)


class Art(unittest.TestCase):
    referenced = [APP["iconPath"], APP["heroImage"], APP["heroImageDetail"], *APP["screenshots"], ICON_SOURCE]

    def test_paths_are_plain(self):
        for name in self.referenced:
            with self.subTest(name):
                self.assertRegex(name, r"\A[\w./-]+\Z")
                path = PurePosixPath(name)
                self.assertFalse(path.is_absolute() or ".." in path.parts)
                self.assertTrue((ROOT / name).is_file())
                self.assertFalse((ROOT / name).is_symlink())

    def test_icon(self):
        width, height = png_size(ROOT / APP["iconPath"])
        self.assertEqual(width, height)
        self.assertGreaterEqual(width, 256)
        self.assertLessEqual((ROOT / APP["iconPath"]).stat().st_size, 8 * 1024 * 1024)

    def test_banners(self):
        self.assertEqual(png_size(ROOT / APP["heroImage"]), (1200, 675))
        self.assertEqual(png_size(ROOT / APP["heroImageDetail"]), (3600, 864))

    def test_screenshots(self):
        self.assertLessEqual(len(APP["screenshots"]), 5)
        for name in APP["screenshots"]:
            with self.subTest(name):
                width, height = png_size(ROOT / name)
                self.assertGreater(width, height)
                self.assertGreaterEqual(width, 1200)

    def test_svg_is_only_a_drawing(self):
        for element in ET.parse(ROOT / ICON_SOURCE).iter():
            self.assertNotIn(element.tag.rpartition("}")[2].lower(), {"script", "foreignobject", "a"})
            for attribute, value in element.attrib.items():
                name = attribute.rpartition("}")[2].lower()
                self.assertFalse(name.startswith("on") or name == "href", name)
                self.assertNotIn("javascript:", value.lower())

    def test_tracked_by_git(self):
        if not (ROOT / ".git").exists():
            self.skipTest("not a git checkout")
        run = subprocess.run(
            ["git", "ls-files", "--error-unmatch", "--", *self.referenced], cwd=ROOT, capture_output=True, text=True
        )
        self.assertEqual(run.returncode, 0, run.stderr)


class Security(unittest.TestCase):
    def test_backend(self):
        self.assertEqual(APP["credentialMasks"], ["secrets/"])
        self.assertIs(APP["backend"]["signedPrincipal"], True)
        self.assertEqual(APP["backend"]["port"], "auto")
        self.assertIs(APP["defaultEnabled"], False)

    def test_permissions(self):
        self.assertEqual(APP["permissions"], PERMISSIONS)
        self.assertNotIn("agentTurns", keys_in(APP))

    def test_chat_launch_fits_the_briefing(self):
        need(self, "backend")
        from backend.briefing import CHAT, KEY_PREFIX

        self.assertEqual(
            APP["permissions"]["chatLaunch"],
            {"keyPrefix": KEY_PREFIX, "agents": [CHAT["agent"]], "memoryModes": ["persistent"]},
        )
        self.assertTrue(CHAT["slotKey"].startswith(KEY_PREFIX))


class EntryPoints(unittest.TestCase):
    def test_backend_entry_exists(self):
        need(self, "backend")
        self.assertTrue((ROOT / APP["backend"]["entryPoint"]).is_file())

    def test_browser_entries_exist(self):
        ui = need(self, "ui")
        entries = [
            APP["ui"]["entry"],
            *(tab["entry"] for tab in APP["contributes"]["panelTabs"]),
            *(control["entryPoint"] for control in APP["contributes"]["sessionControls"]),
        ]
        for entry in entries:
            self.assertTrue((ui / entry).is_file(), entry)

    def test_panel_tab(self):
        (tab,) = APP["contributes"]["panelTabs"]
        for field in ("id", "title", "menuLabel", "entry"):
            self.assertTrue(tab.get(field), field)

    def test_status_path(self):
        # The dashboard puts /apps/kiro-voice/api/ in front of it.
        for control in APP["contributes"]["sessionControls"]:
            self.assertRegex(control["statusPath"], r"\A[a-z0-9][a-z0-9/_-]{0,63}\Z")
            self.assertFalse(control["statusPath"].startswith("api/"))


class BrowserFiles(unittest.TestCase):
    """ui/ is served to anyone, without sign-in."""

    def setUp(self):
        ui = need(self, "ui")
        self.sources = {
            path.relative_to(ui).as_posix(): path.read_text(encoding="utf-8", errors="replace")
            for path in ui.rglob("*")
            if path.is_file()
        }

    def test_imports(self):
        for name, source in self.sources.items():
            if name.endswith((".mjs", ".js")) and not name.startswith("dist/voice/"):     # that folder is not ours, see its LICENSES.txt
                for m in IMPORT.finditer(source):
                    with self.subTest(file=name, module=m[2]):
                        self.assertTrue(m[2] in (*SHARED_MODULES, "./voice/ort.mjs") or SIBLING.fullmatch(m[2]))

    def test_no_provider_addresses_or_keys(self):
        for name, source in self.sources.items():
            for text in FORBIDDEN_IN_BROWSER:
                self.assertFalse(text in source, f"{name} contains {text}")
            # Without the text, so that a leaked key does not reach the log.
            self.assertFalse(bool(VENDOR_KEY.search(source)), f"{name} contains something like a vendor key")


class Platform(unittest.TestCase):
    def test_kiro_crew_accepts_the_manifest(self):
        if os.environ.get("KIRO_VOICE_PARITY") != "1":
            self.skipTest("set KIRO_VOICE_PARITY=1 where Kiro Crew is installed")
        from kiro_crew.apps.manifest import AppManifest

        self.assertFalse(AppManifest.from_dict(APP).validate(ROOT))


if __name__ == "__main__":
    unittest.main()
