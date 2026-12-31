#!/usr/bin/env python3
"""Prepare and check a release. Commits, tags and publishes nothing.

    release.py X.Y.Z            stamp the version and date its changelog section
    release.py --notes X.Y.Z    print that section
    release.py --check vX.Y.Z   is this tree ready to be released under this tag?
"""

import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import stamp_build
from stamp_build import Refused, read, write

ROOT = Path(__file__).resolve().parent.parent
UNRELEASED = "Unreleased"
HEADING = re.compile(r"^## \[([^\]\n]+)\].*$", re.MULTILINE)
NEXT_STEPS = """\
Left to do (RELEASING.md):
  1. Add a one-sentence summary under the new heading in CHANGELOG.md.
  2. If the pages changed, take the pictures in assets/ again.
  3. Run the tests and commit.
  4. Merge it into main with a pull request, then: git switch main && git pull && git tag v{version} && git push origin v{version}
  5. Ask the app store for the new version."""


@dataclass(frozen=True)
class Section:
    start: int
    body_start: int
    body: str

    @property
    def has_entries(self) -> bool:
        """Sub-headings alone are a template, not entries."""
        return any(line.strip() and not line.startswith("#") for line in self.body.splitlines())


def find_section(changelog: str, name: str) -> Section | None:
    for m in HEADING.finditer(changelog):
        if m[1] == name:
            end = changelog.find("\n## ", m.end())
            return Section(m.start(), m.end(), changelog[m.end() : end if end >= 0 else None])
    return None


def unfinished(changelog: str, version: str) -> str | None:
    """Why the section of this version cannot be published, or None."""
    section = find_section(changelog, version)
    if section is None:
        return f"CHANGELOG.md has no section for {version}"
    if not section.has_entries:
        return f"the section for {version} in CHANGELOG.md is empty"
    if "TODO" in section.body:
        return f"the section for {version} in CHANGELOG.md still contains TODO"
    return None


def prepare(root: Path, version: str, today: date | None = None) -> str:
    """Stamp and date the release; returns the new build. Raises Refused before any file is written."""
    today = today or date.today()
    path = root / "CHANGELOG.md"
    changelog = read(path)
    if not stamp_build.is_version(version):
        raise Refused(f"{version!r} is not a version. Use three numbers, such as `release.py 1.4.0`.")
    if find_section(changelog, version):
        raise Refused(f"CHANGELOG.md already has a section for {version}. Choose a new version.")
    pending = find_section(changelog, UNRELEASED)
    if pending is None or not pending.has_entries:
        raise Refused("Nothing to release: write what changed under `## [Unreleased]` in CHANGELOG.md first.")

    build, _ = stamp_build.stamp(root, version, today=today)
    headings = f"## [{UNRELEASED}]\n\n## [{version}] - {today:%Y-%m-%d}"
    write(path, changelog[: pending.start] + headings + changelog[pending.body_start :])
    return build


def release_problems(root: Path, tag: str) -> list[str]:
    version = stamp_build.app_version(root)
    changelog = read(root / "CHANGELOG.md")
    problems = []
    if tag != f"v{version}":
        problems.append(f"the tag is {tag}, but app.json has version {version}")
    if reason := unfinished(changelog, version):
        problems.append(reason)
    pending = find_section(changelog, UNRELEASED)
    if pending and pending.has_entries:
        problems.append("CHANGELOG.md still has entries under Unreleased")

    stamped = stamp_build.read_stamp(root)
    build = stamp_build.parse_build(stamped["BUILD"])
    if build is None:
        problems.append("ui/dist/build.mjs has no build")
    elif build.dev:
        problems.append(f"{build} is a dev build")
    elif build.version != version:
        problems.append(f"{build} is not a build of {version}")
    if stamped["VERSION"] != version:
        problems.append(f"ui/dist/build.mjs has version {stamped['VERSION'] or '(none)'}, app.json has {version}")
    if stamped["UI_HASH"] != stamp_build.ui_hash(root):
        problems.append("the UI changed since it was stamped")
    return problems


def main(argv: list[str], root: Path = ROOT, today: date | None = None) -> int:
    match argv:
        case ["--notes", version]:
            changelog = read(root / "CHANGELOG.md")
            if reason := unfinished(changelog, version):
                print(f"No release notes: {reason}.", file=sys.stderr)
                return 1
            print(find_section(changelog, version).body.strip())
            return 0
        case ["--check", tag]:
            problems = release_problems(root, tag)
            for problem in problems:
                print(f"Not ready: {problem}.", file=sys.stderr)
            return 1 if problems else 0
        case [version] if not version.startswith("-"):
            try:
                build = prepare(root, version, today)
            except Refused as refusal:
                print(refusal, file=sys.stderr)
                return 2
            print(f"Stamped {build} and dated its changelog section.")
            print(NEXT_STEPS.format(version=version))
            return 0
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
