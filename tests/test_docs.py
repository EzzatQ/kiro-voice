"""The documents hold together: every spec is listed and complete, and every link leads somewhere."""

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SPECS = [path for path in sorted((DOCS / "specs").glob("*.md")) if path.name != "TEMPLATE.md"]
LINK = re.compile(r"\]\((?!https?:|mailto:|#)([^)#\s]+)(#[^)\s]*)?\)")


def without_code(text: str) -> str:
    return re.sub(r"```.*?```|`[^`\n]*`", "", text, flags=re.DOTALL)


class Documents(unittest.TestCase):
    def test_every_document_is_in_the_index(self):
        index = (DOCS / "README.md").read_text(encoding="utf-8")
        linked = {match[1] for match in LINK.finditer(index)}
        there = {path.relative_to(DOCS).as_posix() for path in DOCS.rglob("*.md")} - {"README.md", "ideas"}
        self.assertEqual({name for name in there if not name.startswith("ideas/")} - linked - {"repository-settings.md"}, set())

    def test_every_spec_is_complete(self):
        for path in SPECS:
            with self.subTest(spec=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIn("**State:**", text)
                self.assertEqual(re.findall(r"^## (.+)$", text, re.MULTILINE), ["Goal", "Decisions", "Result"])

    def test_behaviours_named_in_specs_exist(self):
        entries = set(re.findall(r"^### (.+)$", (ROOT / "evals/behaviours.md").read_text(encoding="utf-8"), re.MULTILINE))
        for path in SPECS:
            if found := re.search(r"^Behaviours: ((?:[^\n]+\n?)+)", path.read_text(encoding="utf-8"), re.MULTILINE):
                names = {name for name in re.findall(r"`([^`]+)`", found[1]) if "/" not in name}
                with self.subTest(spec=path.name):
                    self.assertLessEqual(names, entries)

    @unittest.skipUnless((ROOT / ".git").exists(), "not a git checkout")
    def test_links_lead_somewhere(self):
        listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "*.md"], cwd=ROOT, capture_output=True, text=True).stdout
        for name in filter(None, listed.split("\0")):
            if (path := ROOT / name).is_file():
                for match in LINK.finditer(without_code(path.read_text(encoding="utf-8"))):
                    with self.subTest(file=name, link=match[1]):
                        self.assertTrue((path.parent / match[1]).exists())

    def test_skills_are_listed_for_other_tools(self):
        rules = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        for path in (ROOT / ".claude/skills").glob("*/SKILL.md"):
            head = path.read_text(encoding="utf-8").split("---")[1]
            self.assertIn(f"name: {path.parent.name}\n", head)
            self.assertIn(path.relative_to(ROOT).as_posix(), rules)


if __name__ == "__main__":
    unittest.main()
