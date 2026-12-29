"""What a public checkout of this repository holds, and what it must not hold."""

import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = json.loads((ROOT / "app.json").read_text(encoding="utf-8"))
# Made by an installation or a run; `secrets` holds the owner's keys.
NEVER = {"secrets", "data", "node_modules", "__pycache__", ".venv", ".env", "keys.json"}
SECRETS = {
    "a Google key": rb"AIza[\w-]{35}",
    "an xAI key": rb"xai-[A-Za-z0-9]{40,}",
    "an OpenAI key": rb"sk-(?:proj-)?[A-Za-z0-9]{40,}",
    "an Anthropic key": rb"sk-ant-api\d\d-[\w-]{40,}",
    "an AWS key": rb"\b(?:AKIA|ASIA)(?!.{0,12}EXAMPLE)[A-Z2-7]{16}\b",
    "a GitHub token": rb"\bgh[pousr]_[A-Za-z0-9]{36}\b",
    "a private key": rb"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----\s+[A-Za-z0-9+/=]{40}",
}


def git(*args) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout


@unittest.skipUnless((ROOT / ".git").exists(), "not a git checkout")
class Tracked(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = [name for name in git("ls-files", "-z").split("\0") if name and (ROOT / name).is_file()]

    def test_nothing_from_an_installation(self):
        self.assertEqual([name for name in self.files if NEVER & set(Path(name).parts)], [])

    def test_no_secret(self):
        for name in self.files:
            content = (ROOT / name).read_bytes()
            for what, shape in SECRETS.items():
                # Only the place: a found key must not reach the test log.
                self.assertFalse(bool(re.search(shape, content)), f"{name} holds something like {what}")

    def test_what_the_manifest_names_is_there(self):
        contributes = APP["contributes"]
        parts = [APP["ui"]["entry"], *(x["entry"] for x in contributes["panelTabs"]),
                 *(x["entryPoint"] for x in contributes["sessionControls"])]
        self.assertLessEqual({APP["backend"]["entryPoint"], *(f"ui/{x}" for x in parts)}, set(self.files))

    def test_every_browser_module_is_tracked(self):
        # An ignore rule for `dist` would leave the installed app without its pages.
        there = {path.relative_to(ROOT).as_posix() for path in (ROOT / "ui/dist").rglob("*") if path.is_file() and path.name[0] != "."}
        self.assertLessEqual(there, set(self.files))


class Manifest(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(APP["name"], "kiro-voice")
        self.assertRegex(APP["version"], r"\A\d+\.\d+\.\d+\Z")
        self.assertRegex(APP["minKiroCrewVersion"], r"\A\d+\.\d+\.\d+\Z")
        self.assertEqual(APP["license"], "MIT")

    def test_page(self):
        (page,) = APP["ui"]["pages"]
        self.assertEqual((page["route"], page["label"]), ("/apps/kiro-voice", "Kiro Voice"))


if __name__ == "__main__":
    unittest.main()
