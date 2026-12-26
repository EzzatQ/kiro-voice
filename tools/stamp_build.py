#!/usr/bin/env python3
"""Write the build stamp into ui/dist and app.json.

    stamp_build.py --dev     a build between releases
    stamp_build.py X.Y.Z     a release build of that version
    stamp_build.py           the next release build of the current version

Every browser module loads its siblings with `?v=<BUILD>`, so that a browser
never runs modules of two builds together.
"""

import hashlib
import json
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PENDING = "pending"
USAGE = "Use `stamp_build.py --dev`, `stamp_build.py X.Y.Z` or `stamp_build.py` alone."

VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
BUILD = re.compile(r"(?P<version>[0-9.]+)(?P<kind>-|\+dev\.)(?P<day>[0-9]{8})\.(?P<n>[0-9]+)")
EXPORT = re.compile(r"^(export const (VERSION|BUILD|UI_HASH)\s*=\s*)'([^'\n]*)'", re.MULTILINE)

# Both patterns: what stands before the suffix, then the suffix.
SIBLING_IMPORT = re.compile(
    r"""((?<![\w.$])(?:from|import)\s*(?:\(\s*(?:/\*.*?\*/\s*)?)?(['"`])\./[\w.-]+\.m?js)"""
    r"""(\?v=[^'"`]*)?(?=\2)"""
)
WORKLET_URL = re.compile(
    r"""(\bnew\s+URL\(\s*(['"`])\./[\w.-]+\.m?js)"""
    r"""(\?v=[^'"`]*)(?=\2\s*,\s*import\.meta\.url)"""
)


class Refused(Exception):
    """The stamp was not written. The message says what to do instead."""


@dataclass(frozen=True)
class Build:
    version: str
    dev: bool
    day: str
    n: int

    def __str__(self) -> str:
        return f"{self.version}{'+dev.' if self.dev else '-'}{self.day}.{self.n}"


def parse_build(text: str) -> Build | None:
    m = BUILD.fullmatch(text)
    return Build(m["version"], m["kind"] != "-", m["day"], int(m["n"])) if m else None


def is_version(text: str) -> bool:
    return VERSION.fullmatch(text) is not None


# Bytes, so that line endings survive on every system.
def read(path: Path) -> str:
    return path.read_bytes().decode()


def write(path: Path, text: str) -> None:
    path.write_bytes(text.encode())


def app_version(root: Path) -> str:
    return json.loads(read(root / "app.json"))["version"]


def read_stamp(root: Path) -> dict[str, str]:
    """VERSION, BUILD and UI_HASH from build.mjs; empty where there is none."""
    path = root / "ui/dist/build.mjs"
    found = {m[2]: m[3] for m in EXPORT.finditer(read(path))} if path.is_file() else {}
    return {name: found.get(name, "") for name in ("VERSION", "BUILD", "UI_HASH")}


def ui_files(root: Path) -> list[Path]:
    dist = root / "ui/dist"
    files = [*dist.glob("*.mjs"), *dist.glob("*.js")]
    return sorted((p for p in files if p.name != "build.mjs"), key=lambda p: p.name)


def with_suffix(source: str, suffix: str) -> str:
    for pattern in (SIBLING_IMPORT, WORKLET_URL):
        source = pattern.sub(lambda m: m[1] + suffix, source)
    return source


def without_suffix(source: str) -> str:
    return with_suffix(source, "")


def ui_hash(root: Path) -> str:
    total = hashlib.sha256()
    for path in ui_files(root):
        content = hashlib.sha256(without_suffix(read(path)).encode()).hexdigest()
        total.update(f"{path.name}\0{content}\n".encode())
    return total.hexdigest()[:16]


def set_app_version(text: str, version: str) -> str:
    """Replace the top-level version and nothing else in the text of app.json."""
    data = json.loads(text)
    if data["version"] == version:
        return text
    wanted = {**data, "version": version}
    for m in re.finditer(r'("version"\s*:\s*)"[^"]*"', text):
        changed = f'{text[: m.start()]}{m[1]}"{version}"{text[m.end() :]}'
        if json.loads(changed) == wanted:
            return changed
    raise Refused("app.json: cannot find the version. Write it as a plain string and run this again.")


def set_exports(text: str, values: dict[str, str]) -> str:
    missing = values.keys() - {m[2] for m in EXPORT.finditer(text)}
    if missing:
        raise Refused(
            f"ui/dist/build.mjs lacks {', '.join(sorted(missing))}. "
            "Add a line such as `export const BUILD = '';` for each and run this again."
        )
    return EXPORT.sub(lambda m: f"{m[1]}'{values[m[2]]}'", text)


def refuse_reused_release(version: str, old: dict[str, str], new_hash: str) -> None:
    if old["UI_HASH"] == PENDING:
        return
    build = parse_build(old["BUILD"])
    if build and build.dev:
        reason = f"{old['BUILD']} is a build after the release of {version}"
    elif old["UI_HASH"] != new_hash:
        reason = f"the UI changed since it was stamped as {old['BUILD'] or version}"
    else:
        return
    raise Refused(
        f"Not stamped: {reason}, so it cannot be {version} again. "
        "Run `stamp_build.py --dev` to go on working, or `release.py X.Y.Z` with a new version to release. "
        f"Only if {version} was never published: set UI_HASH to '{PENDING}' in ui/dist/build.mjs and run this again."
    )


def stamp(root: Path, version: str | None = None, *, dev: bool = False, today: date | None = None) -> tuple[str, str]:
    """Write the stamp and return the new build and hash. Raises Refused before any file is written."""
    current = app_version(root)
    if dev and version is not None:
        raise Refused(f"--dev takes no version, it always builds on {current}. Run `stamp_build.py --dev`.")
    version = current if version is None else version
    if not is_version(version):
        raise Refused(f"{version!r} is not a version. Run it with three numbers, such as `stamp_build.py 1.4.0`.")
    build_path = root / "ui/dist/build.mjs"
    if not build_path.is_file():
        raise Refused("ui/dist/build.mjs is missing. Restore it and run this again.")

    old, new_hash = read_stamp(root), ui_hash(root)
    if not dev and version == current:
        refuse_reused_release(version, old, new_hash)

    # Counted across dev and release builds: going from one to the other and
    # back on one day must not give out the same build twice.
    day = f"{today or date.today():%Y%m%d}"
    last = parse_build(old["BUILD"])
    n = last.n + 1 if last and (last.version, last.day) == (version, day) else 1
    build = str(Build(version, dev, day, n))

    changes = {path: with_suffix(read(path), f"?v={build}") for path in ui_files(root)}
    changes[build_path] = set_exports(
        read(build_path), {"VERSION": version, "BUILD": build, "UI_HASH": new_hash}
    )
    changes[root / "app.json"] = set_app_version(read(root / "app.json"), version)
    for path, text in changes.items():
        if text != read(path):
            write(path, text)
    return build, new_hash


def main(argv: list[str], root: Path = ROOT, today: date | None = None) -> int:
    dev = "--dev" in argv
    rest = [arg for arg in argv if arg != "--dev"]
    try:
        unknown = [arg for arg in rest if arg.startswith("-")]
        if unknown:
            raise Refused(f"Unknown option {unknown[0]}. {USAGE}")
        if len(rest) > 1:
            raise Refused(f"One version at a time. {USAGE}")
        build, digest = stamp(root, rest[0] if rest else None, dev=dev, today=today)
    except Refused as refusal:
        print(refusal, file=sys.stderr)
        return 2
    print(f"Stamped {build}, UI hash {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
