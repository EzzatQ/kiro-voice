#!/usr/bin/env python3
"""Does a pull request that touches the voice carry the results of its real voice cases?

    python tools/voice_results.py                              # what this branch needs, compared with origin/main
    python tools/voice_results.py --base COMMIT --text FILE    # the same, with the text of the pull request in FILE

CI can not run the cases: they cost money, and a key would be in reach of the code of any pull request. So whoever runs them
pastes what `tools/voice_evals.py` prints into the text of the pull request, and this check reads it there. In CI the text
comes from the event. It sees that results are there, for the right cases and for the code as it is now. It can not see
whether somebody made them up.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES, ENTRIES = "tools/voice_cases.py", "evals/behaviours.md"
# What the voice is told, may do or says, and when.
VOICE = tuple(f"backend/{name}" for name in (
    "briefing.py", "call.py", "call_floor.py", "call_news.py", "call_reminders.py", "claims.py", "line.py", "orchestrator.py", "prompts.py",
    "providers/", "queued.py", "reading.py", "session_watch.py", "talk_tools.py", "updates.py", "voices.py"))
RUNS = 3        # a model answers differently each time

HEAD = re.compile(r"^Real voice: (\w+), commit ([0-9a-f]{40})(, with changes that are not committed)?,")
ROW = re.compile(r"^\| ([a-z0-9-]+) \| (\d+) of (\d+) \| ?(.*?) ?\|$")
NOT_NEEDED = re.compile(r"^Real voice: not needed, because (\S.{14,})$", re.MULTILINE)


class Cannot(Exception):
    """The check could not look, so it must not pass."""


@dataclass
class Results:
    provider: str
    commit: str
    uncommitted: bool
    rows: dict[str, tuple[int, int]] = field(default_factory=dict)      # case: passed, tried


def git(*args: str, root: Path = ROOT) -> str:
    run = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if run.returncode:
        raise Cannot(f"git {args[0]}: {run.stderr.strip()[:300]}")
    return run.stdout


# -- writing, for voice_evals.py ---------------------------------------------------------------------------------------
def code_now(root: Path = ROOT) -> str:
    """The commit that is about to be tried, as the first line of the results names it."""
    try:
        changed = git("status", "--porcelain", "--untracked-files=no", root=root).strip()
        return git("rev-parse", "HEAD", root=root).strip() + (", with changes that are not committed" if changed else "")
    except (Cannot, OSError):
        return "not known"


def block(provider: str, code: str, when: str, summary: str, table: list[str]) -> str:
    """What goes into the text of the pull request. No account, profile or computer."""
    return "\n".join([f"Real voice: {provider}, commit {code}, {when}. {summary}", "", *table]) + "\n"


# -- reading -----------------------------------------------------------------------------------------------------------
def read(text: str) -> list[Results]:
    found: list[Results] = []
    for line in re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).splitlines():
        if head := HEAD.match(line.strip()):
            found.append(Results(head[1], head[2], bool(head[3])))
        elif found and (row := ROW.match(line.strip())):
            found[-1].rows[row[1]] = (int(row[2]), int(row[3]))
    return found


def cases_in(source: str) -> dict[str, str]:
    """Each case with its code, so that a moved line is no change."""
    return {node.name.replace("_", "-"): ast.dump(node) for node in ast.parse(source).body
            if isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef)
            and any(isinstance(d, ast.Call) and getattr(d.func, "id", "") == "case" for d in node.decorator_list)}


def needed(base: str, root: Path = ROOT) -> tuple[list[str], set[str]]:
    """The files of the voice that this branch changes, and the cases that must have results."""
    start = git("merge-base", base, "HEAD", root=root).strip()
    changed = git("diff", "--name-only", start, "HEAD", root=root).splitlines()
    files = [name for name in changed if name.startswith(VOICE)]
    cases: set[str] = set()
    now = cases_in((root / CASES).read_text(encoding="utf-8")) if (root / CASES).is_file() else {}
    if CASES in changed:
        before = cases_in(git("show", f"{start}:{CASES}", root=root)) if git("ls-tree", start, CASES, root=root) else {}
        cases |= {name for name, code in now.items() if before.get(name) != code}
    if ENTRIES in changed:
        added = [line for line in git("diff", "--unified=0", start, "HEAD", "--", ENTRIES, root=root).splitlines() if line.startswith("+")]
        cases |= {name for line in added if (m := re.match(r"\+- Real voice: `([a-z0-9-]+)`", line)) and (name := m[1]) in now}
    return files, cases


def outdated(results: Results, base: str, root: Path = ROOT) -> str:
    """Why these results do not count for the code as it is now, or nothing."""
    if results.uncommitted:
        return "they ran with changes that were not committed"
    try:
        git("merge-base", "--is-ancestor", results.commit, "HEAD", root=root)
    except Cannot:
        return "their commit is not in this branch"
    # Merging main is no reason to pay again. A later commit of this branch in the voice is.
    if git("rev-list", "--no-merges", f"{results.commit}..HEAD", f"^{base}", "--", *VOICE, root=root).strip():
        return "the voice changed after them"
    return ""


def judge(text: str, base: str, root: Path = ROOT) -> tuple[list[str], list[str]]:
    """What is missing, and what the reviewer should know."""
    files, cases = needed(base, root)
    if not files and not cases:
        return [], ["This change does not touch the voice, so no results are needed."]
    if reason := NOT_NEEDED.search(re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).replace("\r", "")):
        return [], [f"No results, because the author says: {reason[1].strip()[:200]} Please check this. It changes: {', '.join([*files, *sorted(cases)])}"]
    good: dict[str, tuple[int, int]] = {}
    notes, old = [], []
    now = cases_in((root / CASES).read_text(encoding="utf-8"))
    for results in read(text):
        if why := outdated(results, base, root):
            old.append(f"The results of commit {results.commit[:9]} do not count: {why}.")
            continue
        then = cases_in(git("show", f"{results.commit}:{CASES}", root=root)) if git("ls-tree", results.commit, CASES, root=root) else {}
        for name, row in results.rows.items():
            if name not in now or then.get(name) != now[name]:
                old.append(f"The result of {name} at commit {results.commit[:9]} does not count: the case changed after it, or is not there.")
            elif row[1] >= RUNS:
                good[name] = row
    missing = [f"No result of {RUNS} runs or more for the case {name}." for name in sorted(cases - good.keys())]
    if not cases and not good:
        missing = [f"This change touches the voice ({', '.join(files)}), but there is no result of {RUNS} runs or more for any case."]
    notes += [f"{name} passed only {passed} of {tried}." for name, (passed, tried) in sorted(good.items()) if passed < tried]
    return missing + (old if missing else []), notes


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description="Does a pull request that touches the voice carry the results of its real voice cases?")
    parser.add_argument("--base", default="origin/main", help="what the pull request goes into")
    parser.add_argument("--text", type=Path, help="a file with the text of the pull request")
    args = parser.parse_args(argv)
    event, ci = os.environ.get("GITHUB_EVENT_PATH", ""), os.environ.get("GITHUB_ACTIONS") == "true"
    try:
        if args.text:
            text = args.text.read_text(encoding="utf-8")
        else:
            text = ((json.loads(Path(event).read_text(encoding="utf-8")).get("pull_request") or {}).get("body") or "") if event else ""
        missing, notes = judge(text, git("rev-parse", "--verify", f"{args.base}^{{commit}}", root=root).strip(), root)
    except (Cannot, OSError, ValueError, SyntaxError) as error:
        print(f"Not checked: {error}", file=sys.stderr)
        return 2
    for note in notes:
        print(f"::warning::{note}" if ci else f"Note: {note}")
    for one in missing:
        print(f"::error::{one}" if ci else one)
    if missing:
        print("\nRun the cases with tools/voice_evals.py and paste what it prints at its end into the text of the pull request, not into a comment. "
              "It costs money. Without an account, ask the maintainer. CONTRIBUTING.md has the steps.")
        return 1
    print("Nothing is missing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
