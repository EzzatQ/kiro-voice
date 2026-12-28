"""What the owner asked for in the store page, the install and the README, and no other test looks at."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = json.loads((ROOT / "app.json").read_text(encoding="utf-8"))
README = (ROOT / "README.md").read_text(encoding="utf-8")


def version(text: str) -> tuple[int, ...]:
    return tuple(map(int, text.split(".")))


class StoreAndInstall(unittest.TestCase):
    def test_the_aiohttp_of_kiro_crew_stays(self):
        (lowest,) = re.findall(r"^aiohttp>=([\d.]+),<4$", (ROOT / "requirements.txt").read_text(encoding="utf-8"), re.M)
        self.assertLessEqual(version(lowest), (3, 13, 4), "Kiro Crew 0.17 has 3.13.4, and a registry install would replace it")

    def test_it_installs_on_kiro_crew_0_17(self):
        self.assertLessEqual(version(APP["minKiroCrewVersion"]), (0, 17, 0))

    def test_the_author(self):
        self.assertEqual(APP["author"], "EzzatQ")

    def test_talk_is_a_control_of_the_session(self):
        (talk,) = APP["contributes"]["sessionControls"]
        self.assertEqual((talk["id"], talk["label"]), ("talk", "Talk"))
        self.assertIs(APP["permissions"]["memberThreads"], True, "without it a Bot's chat is out of reach")

    def test_the_side_panel_carries_our_name(self):
        (tab,) = APP["contributes"]["panelTabs"]
        self.assertEqual((tab["title"], tab["menuLabel"]), ("Voice", "Kiro Voice"))


class Readme(unittest.TestCase):
    def test_the_contents_lead_somewhere(self):
        contents = README.split("## Contents", 1)[1].split("\n## ", 1)[0]
        links = re.findall(r"\]\(#([^)]+)\)", contents)
        # As GitHub makes them: lower case, no punctuation, a dash for each space.
        headings = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#{2,3} (.+)$", README, re.M)}
        self.assertGreater(len(links), 5)
        self.assertLessEqual(set(links), headings)

    def test_pictures_exist(self):
        pictures = re.findall(r'<img [^>]*src="([^"]+)"', README)
        self.assertGreater(len(pictures), 4)
        for path in pictures:
            self.assertTrue((ROOT / path).is_file(), path)

    def test_the_parts_that_were_asked_for(self):
        for part in ("+ Add Registry", APP["links"][0]["url"], "**Kiro Voice page**", "**Talk on a session**", "assets/phone.png", "assets/session.png", "assets/everywhere.png"):
            self.assertIn(part, README)


if __name__ == "__main__":
    unittest.main()
