"""Runs the evaluation set: is everything that evals/behaviours.md lists still true?

    python tools/evals.py [part of a name] [--no-browser] [--live]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "evals" / "behaviours.md"
UI = ROOT / "tests" / "ui"
OK, BROKEN, KNOWN, NOT_RUN = "ok", "BROKEN", "known", "not run"
WORST_FIRST = (BROKEN, NOT_RUN, KNOWN, OK)

_CHECK = re.compile(r"- `([^`]+)`\Z")
_VOICE = re.compile(r"- Real voice: `([a-z0-9-]+)`\Z")
_LIVE = re.compile(r"- Live \((call|Kiro Crew|phone)\): (.+)\Z")
_BROKEN = re.compile(r"- Broken now: (.+)\Z")
_FILE = re.compile(r"((?:ui/)?[\w.-]+\.mjs): (.+)\Z")
_TAP = re.compile(r"(ok|not ok) \d+ - (.*?)( # (?:SKIP|TODO).*)?\Z")
_SECTION = re.compile(r"(ok|FAILED) ([^:]+)(?:: (.*))?\Z")


@dataclass
class Behaviour:
    area: str
    name: str
    text: str = ""
    checks: list[str] = field(default_factory=list)
    live: list[tuple[str, str]] = field(default_factory=list)
    broken: str = ""
    voice: list[str] = field(default_factory=list)      # cases of tools/voice_cases.py


@dataclass
class Result:
    state: str
    why: str = ""


def read(source: str) -> list[Behaviour]:
    """The entries of behaviours.md. A line it does not understand is an error, so that no check is lost to a typo."""
    entries: list[Behaviour] = []
    area = ""
    for number, line in enumerate(source.splitlines(), 1):
        line = line.rstrip()
        if line.startswith("## "):
            area = line[3:]
        elif line.startswith("### "):
            entries.append(Behaviour(area, line[4:]))
        elif not line or not entries:
            continue
        elif found := _CHECK.match(line):
            entries[-1].checks.append(found[1])
        elif found := _VOICE.match(line):
            entries[-1].voice.append(found[1])
        elif found := _LIVE.match(line):
            entries[-1].live.append((found[1], found[2]))
        elif found := _BROKEN.match(line):
            entries[-1].broken = found[1]
        elif line.startswith("-") or entries[-1].checks:
            raise ValueError(f"{LIST.name}:{number}: not a check, a Real voice case, a Live step or a Broken now line: {line}")
        else:
            entries[-1].text = f"{entries[-1].text} {line}".strip()
    return entries


def file_of(check: str) -> tuple[str, str]:
    """A browser check as its file and the beginning of its title. ("", "") for a Python test."""
    found = _FILE.match(check)
    return (found[1], found[2]) if found else ("", "")


# -- running ---------------------------------------------------------------------------------------------------------
def run_python(names: list[str]) -> dict[str, Result]:
    results: dict[str, Result] = {}

    class Keep(unittest.TestResult):
        def note(self, test, state, why=""):
            name = getattr(test, "test_case", test).id().removeprefix("tests.")
            if name not in results or results[name].state == OK:
                results[name] = Result(state, why)

        def addSuccess(self, test):
            self.note(test, OK)

        def addError(self, test, err):
            self.note(test, BROKEN, f"{err[0].__name__}: {err[1]}")

        def addFailure(self, test, err):
            self.addError(test, err)

        def addSubTest(self, test, subtest, err):
            if err:
                self.addError(subtest, err)

        def addSkip(self, test, reason):
            self.note(test, NOT_RUN, reason)

    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    keep = Keep()
    keep.buffer = True
    unittest.defaultTestLoader.loadTestsFromNames([f"tests.{name}" for name in names]).run(keep)
    return results


def run_node(files: Iterable[str]) -> dict[str, Result]:
    def one(file: str) -> dict[str, Result]:
        run = subprocess.run(["node", "--test", "--test-reporter=tap", f"tests/{file}"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120)
        found = {}
        for line in run.stdout.splitlines():
            if m := _TAP.match(line):
                title = m[2].replace("\\#", "#").replace("\\\\", "\\")
                found[f"{file}: {title}"] = Result(NOT_RUN, "skipped") if m[3] else Result(OK if m[1] == "ok" else BROKEN)
        return found
    with ThreadPoolExecutor(4) as pool:
        return {name: result for found in pool.map(one, files) for name, result in found.items()}


def run_playwright(files: Iterable[str]) -> dict[str, Result]:
    results: dict[str, Result] = {}
    command = ["npx", "playwright", "test", "--reporter=json", "--trace=off", *(f"/{f.removeprefix('ui/')}" for f in files)]
    run = subprocess.run(command, cwd=UI, capture_output=True, text=True, encoding="utf-8", timeout=900)
    try:
        report = json.loads(run.stdout)
    except ValueError:
        return {f"{f}: ": Result(BROKEN, (run.stderr or run.stdout).strip()[-300:]) for f in files}

    def walk(suite, file):
        for spec in suite.get("specs", []):
            for test in spec["tests"]:
                last = test["results"][-1] if test["results"] else {}
                if test["status"] == "skipped":
                    result = Result(NOT_RUN, "skipped")
                elif test["status"] == "expected":
                    result = Result(KNOWN if test["expectedStatus"] == "failed" else OK)
                elif test["expectedStatus"] == "failed" and last.get("status") == "passed":
                    result = Result(BROKEN, "it works now: remove test.fail and the Broken now line")
                else:
                    message = re.sub(r"\x1b\[[\d;]*m", "", (last.get("error") or {}).get("message", ""))
                    result = Result(BROKEN, message.strip().split("\n")[0])
                name = f"ui/{file}: {spec['title']}"
                results[name] = min(result, results.get(name, result), key=lambda r: WORST_FIRST.index(r.state))
        for inner in suite.get("suites", []):
            walk(inner, file)
    for suite in report["suites"]:
        walk(suite, suite["file"])
    return results


def run_calls(file: str) -> dict[str, Result]:
    results: dict[str, Result] = {}
    with tempfile.TemporaryDirectory() as pictures:
        env = {**os.environ, "REACT_UMD": os.environ.get("REACT_UMD") or str(UI / "node_modules")}
        run = subprocess.run(["node", file.removeprefix("ui/"), pictures], cwd=UI, env=env, capture_output=True, text=True, encoding="utf-8", timeout=600)
    for line in run.stdout.splitlines():
        if m := _SECTION.match(line):
            name = f"{file}: {m[2]}"
            if name not in results or results[name].state == OK:
                results[name] = Result(OK if m[1] == "ok" else BROKEN, m[3] or "")
    return results or {f"{file}: ": Result(BROKEN, run.stderr.strip()[-300:])}


def run(entries: list[Behaviour], browser: bool = True, say: Callable[[str], None] = lambda _text: None) -> dict[str, Result]:
    """The result of every check. A browser check stands for all tests whose title begins with it."""
    checks = {check for entry in entries for check in entry.checks}
    files = {file_of(check)[0] for check in checks} - {""}
    pages = sorted(f for f in files if f.startswith("ui/"))
    python = sorted(check for check in checks if not file_of(check)[0])
    say(f"{len(python)} Python tests")
    ran = run_python(python)
    if node := sorted(files - set(pages)):
        say(f"{len(node)} files of Node tests")
        ran |= run_node(node)
    if browser and (specs := [f for f in pages if f.endswith(".spec.mjs")]):
        say("browser tests")
        ran |= run_playwright(specs)
    if browser and "ui/call.shot.mjs" in pages:
        say("whole calls in the browser")
        ran |= run_calls("ui/call.shot.mjs")

    results = {}
    for check in checks:
        file, _title = file_of(check)
        if not browser and file.startswith("ui/"):
            results[check] = Result(NOT_RUN, "without the browser")
        elif file.startswith("ui/"):
            crashed = ran.get(f"{file}: ")
            hits = [crashed] if crashed else [r for name, r in ran.items() if name.startswith(check)]
            results[check] = min(hits, key=lambda r: WORST_FIRST.index(r.state)) if hits else Result(BROKEN, "no such test ran")
        else:
            results[check] = ran.get(check) or Result(BROKEN, "no such test ran")
    return results


def state_of(entry: Behaviour, results: dict[str, Result]) -> str:
    states = {results[check].state for check in entry.checks}
    return next((s for s in WORST_FIRST if s in states), NOT_RUN)


def report(entries: list[Behaviour], results: dict[str, Result]) -> str:
    lines, area = [], ""
    states = {entry.name: state_of(entry, results) for entry in entries}
    for entry in entries:
        if entry.area != area:
            area = entry.area
            lines += ["", area]
        state = states[entry.name]
        lines.append(f"  {state:8} {entry.name}" + ("  (+ real voice)" if entry.voice else "") + ("  (+ live)" if entry.live else ""))
        if entry.broken:
            lines.append(f"           Broken now: {entry.broken}")
        for check in entry.checks:
            if results[check].state in (BROKEN, NOT_RUN):
                lines.append(f"           {check}: {results[check].why[:200] or results[check].state}")
    count = {s: list(states.values()).count(s) for s in WORST_FIRST}
    lines += ["", f"{len(entries)} behaviours: " + ", ".join(f"{count[s]} {s}" for s in reversed(WORST_FIRST) if count[s])
              + f". {sum(bool(e.live) for e in entries)} also need a person (--live), and {sum(bool(e.voice) for e in entries)} a real voice (tools/voice_evals.py)."]
    return "\n".join(lines).strip("\n")


def live(entries: list[Behaviour]) -> str:
    lines = []
    for kind, title in (("call", "In a real call"), ("Kiro Crew", "In a real Kiro Crew"), ("phone", "On a real phone")):
        steps = [(e.name, step) for e in entries for k, step in e.live if k == kind]
        if steps:
            lines += ["", f"{title}", *(f"- [ ] {name}: {step}" for name, step in steps)]
    return "\n".join(lines).strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Runs the evaluation set in evals/behaviours.md.")
    parser.add_argument("name", nargs="?", default="", help="only entries whose name contains this")
    parser.add_argument("--no-browser", action="store_true", help="leave out the browser tests")
    parser.add_argument("--live", action="store_true", help="print the steps for a person instead")
    args = parser.parse_args(argv)
    entries = [e for e in read(LIST.read_text(encoding="utf-8")) if args.name in e.name]
    if not entries:
        print(f"No entry has {args.name!r} in its name.", file=sys.stderr)
        return 2
    if args.live:
        print(live(entries))
        return 0
    results = run(entries, not args.no_browser, lambda text: print(f"Running {text}", file=sys.stderr, flush=True))
    text = report(entries, results)
    print(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as out:
            out.write(f"```\n{text}\n```\n")
    return int(any(state_of(e, results) == BROKEN for e in entries))


if __name__ == "__main__":
    sys.exit(main())
