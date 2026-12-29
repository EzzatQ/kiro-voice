#!/usr/bin/env python3
"""Looks for keys and personal details before they become public. It says where, never what.

    python tools/private_details.py                    # the files, and the commits that main does not have
    python tools/private_details.py --base COMMIT      # the files, and the commits after COMMIT

A commit stays readable after a later one takes its text away, so every commit is read, with its message. In CI the title,
the text and the branch name of the pull request are read as well.

Names have no shape that a program knows: your computers, accounts, Bots, sessions, employer. Write yours into
`.private-words`, one on each line. Git ignores that file. The owner's own list is the Actions secret PRIVATE_WORDS, which
pull requests from forks never get. Pictures are only listed, for a person to look at.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORDS_FILE = ".private-words"
SECRETS = {
    "a Google key": rb"AIza[\w-]{35}",
    "an xAI key": rb"xai-[A-Za-z0-9]{40,}",
    "an OpenAI key": rb"sk-(?:proj-)?[A-Za-z0-9]{40,}",
    "an Anthropic key": rb"sk-ant-api\d\d-[\w-]{40,}",
    "an AWS key": rb"\b(?:AKIA|ASIA)(?!.{0,12}EXAMPLE)[A-Z2-7]{16}\b",
    "a GitHub token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_\w{60,})\b",
    "a private key": rb"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----\s+[A-Za-z0-9+/=]{40}",
}

# Invented examples. Use these in tests and documents, and the check stays quiet.
# "web_user" is the user that every WebAssembly runtime made with Emscripten invents.
PEOPLE = {"web_user", "jo", "ann", "you", "me", "user", "name", "owner", "runner"}
ACCOUNTS = re.compile(r"(\d)\1{11}|111122223333|12345678\d{4}|210987654321")
ADDRESSES = {"10.0.0.5", "10.1.2.3"}
MAIL = re.compile(r"(?i)(?:.+@(?:[\w-]+\.)*(?:example\.(?:com|org|net)|example|test|users\.noreply\.github\.com)|noreply@.+|git@github\.com)")
PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".mp4", ".mov")

HOME = re.compile(r"(?i)(?<![\w.~-])(?:[a-z]:)?[\\/]+(?:Users|home)[\\/]+([\w.-]+)")
EMAIL = re.compile(r"(?i)(?<![\w.+-])[\w.%+-]+@(?:[\w-]+\.)+(?!png\b|jpe?g\b|webp\b|svg\b|mjs\b|js\b)[a-z]{2,}\b")
ACCOUNT = re.compile(r"(?<![\w.])\d{12}(?![\w.]*\w)")
ADDRESS = re.compile(r"(?<![\w.])(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01])|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))(?:\.\d{1,3}){2,3}(?![\w.]*\d)")
HOST = re.compile(r"(?i)\b[\w-]+\.(?:ts\.net|home\.arpa|lan)\b|(?<=//)[\w-]+\.(?:local|internal)\b")
CHAT = re.compile(r"\b(?:cmsg|chan|cse|session)_[A-Za-z0-9]{16,}\b|\bclaude\.ai/(?:code|artifact|chat|project|share)/")
SIGNED = re.compile(r"(?i)(?:co-authored-by|signed-off-by|claude-session):")


@dataclass(frozen=True)
class Found:
    where: str
    line: int
    what: str

    def __str__(self) -> str:
        return f"{self.where}:{self.line}: {self.what}" if self.line else f"{self.where}: {self.what}"


class Cannot(Exception):
    """The check could not look at everything, so it must not pass."""


def git(*args: str, root: Path = ROOT) -> str:
    run = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if run.returncode:
        raise Cannot(f"git {args[0]}: {run.stderr.strip()[:300]}")
    return run.stdout


def private_words(root: Path = ROOT, env: dict[str, str] | None = None) -> list[str]:
    file = root / WORDS_FILE
    text = (file.read_text(encoding="utf-8") if file.is_file() else "") + "\n" + (os.environ if env is None else env).get("PRIVATE_WORDS", "")
    return [word for line in text.splitlines() if (word := line.strip()) and not word.startswith("#")]


def details(line: str, words: list[str] = (), links: bool = True) -> Iterator[str]:
    """What in this line looks private. Never the text itself: a CI log is public."""
    for what, shape in SECRETS.items():
        if re.search(shape, line.encode()):
            yield what
    if any(m[1].lower() not in PEOPLE for m in HOME.finditer(line)):
        yield "a home folder with a user name"
    if any(not MAIL.fullmatch(m[0]) for m in EMAIL.finditer(line)):
        yield "an e-mail address"
    if any(not ACCOUNTS.fullmatch(m[0]) for m in ACCOUNT.finditer(line)):
        yield "12 digits, like an AWS account"
    if any(m[0] not in ADDRESSES for m in ADDRESS.finditer(line)):
        yield "an address in a private network"
    if HOST.search(line):
        yield "the name of a computer in a private network"
    if links and CHAT.search(line):
        yield "a link or an id of a private chat"
    for word in words:
        if re.search(rf"(?i)(?<![^\W_]){re.escape(word)}(?![^\W_])", line):
            yield "a word from the list of private words"
            return


def in_text(where: str, text: str, words: list[str], links: bool = True) -> list[Found]:
    return [Found(where, number, what) for number, line in enumerate(text.splitlines(), 1) for what in details(line, words, links)]


def in_files(root: Path, words: list[str]) -> list[Found]:
    found = []
    for name in git("ls-files", "-z", root=root).split("\0"):
        if not name or not (root / name).is_file():
            continue
        found += [Found("a file name", 0, what) for what in details(name, words)]
        content = (root / name).read_bytes()
        whole = [Found(name, 0, what) for what, shape in SECRETS.items() if re.search(shape, content)]
        lines = [] if b"\0" in content else in_text(name, content.decode("utf-8", "replace"), words)
        found += lines + [f for f in whole if f.what not in {x.what for x in lines}]
    return found


def in_commits(root: Path, base: str, words: list[str]) -> list[Found]:
    found = []
    for commit in git("rev-list", "--reverse", f"{base}..HEAD", root=root).split():
        at = f"commit {commit[:9]}"
        # People sign with their own address, on purpose.
        message = "\n".join("" if SIGNED.match(line) else line for line in git("show", "-s", "--format=%B", commit, root=root).splitlines())
        found += in_text(f"{at}, message", message, words)
        name, number = "", 0
        for line in git("show", "--format=", "--unified=0", "--no-color", "--no-ext-diff", "--no-renames", commit, root=root).split("\n"):
            if line.startswith("+++ "):
                name = line[4:].removeprefix("b/")
            elif hunk := re.match(r"@@ -\S+ \+(\d+)", line):
                number = int(hunk[1])
            elif line.startswith("+"):
                found += [Found(f"{at}, {name}", number, what) for what in details(line[1:], words)]
                number += 1
    return found


def in_pull_request(event: str, words: list[str]) -> list[Found]:
    pull = json.loads(Path(event).read_text(encoding="utf-8")).get("pull_request") or {}
    parts = {"title": pull.get("title"), "text": pull.get("body"), "branch name": (pull.get("head") or {}).get("ref")}
    # Tools that write pull requests add a link to their own chat, which only its owner can open.
    return [f for part, text in parts.items() for f in in_text(f"the pull request's {part}", text or "", words, links=False)]


def notes(root: Path, base: str) -> list[str]:
    """What only a person can judge."""
    lines = []
    changed = git("diff", "--name-only", "--diff-filter=d", f"{base}...HEAD", root=root).splitlines()
    if pictures := [name for name in changed if name.lower().endswith(PICTURES)]:
        lines.append("Look at these pictures yourself, this check can not: " + ", ".join(pictures))
    addresses = set(git("log", "--format=%ae%n%ce", f"{base}..HEAD", root=root).split())
    if any(not MAIL.fullmatch(address) for address in addresses):
        lines.append("Some commits carry an e-mail address, which becomes public with them. To hide yours, commit with the "
                     "noreply address from https://github.com/settings/emails.")
    return lines


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description="Looks for keys and personal details in the files and in new commits.")
    parser.add_argument("--base", help="the commit that is public already (default: where this branch left origin/main)")
    args = parser.parse_args(argv)
    words, event, ci = private_words(root), os.environ.get("GITHUB_EVENT_PATH", ""), os.environ.get("GITHUB_ACTIONS") == "true"
    try:
        base = git("rev-parse", "--verify", f"{args.base}^{{commit}}", root=root).strip() if args.base else git("merge-base", "origin/main", "HEAD", root=root).strip()
        found = in_files(root, words) + in_commits(root, base, words) + (in_pull_request(event, words) if event else [])
        remarks = notes(root, base)
    except (Cannot, OSError, ValueError) as error:
        print(f"Not checked: {error}", file=sys.stderr)
        return 2
    for remark in remarks:
        print(f"::notice::{remark}" if ci else f"Note: {remark}")
    for one in found:
        print(f"::error::{one}" if ci else one)
    if found:
        print(f"\n{len(found)} found. The text itself is not shown, because this log can be public. CONTRIBUTING.md says what to do.")
        return 1
    print("No key or personal detail found" + ("." if words else ", without a list of private words."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
