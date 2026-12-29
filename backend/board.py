"""What the page shows next to a call: the state of every session, what just happened in them, and one-click answers.

Read from the session list only. The activity lines are kept in a file, so a restart does not empty them. The answers a button can give are the ones the session itself
offered. A tool approval is never one of them: it has a card of its own, see approvals.py.
"""

from __future__ import annotations

import json
import logging
import re
from collections import deque
from pathlib import Path
from typing import Any

from .privacy import outbound
from .settings import write_private

APPROVAL, QUESTION, CHOICE, WORKING, INTERRUPTED, IDLE = "approval", "question", "choice", "working", "interrupted", "idle"
WAITS = (APPROVAL, QUESTION, CHOICE)
MAX_CHOICES, MAX_LABEL = 4, 60
MAX_SESSIONS, MAX_EVENTS = 40, 40
EVENT_KEYS = ("id", "at", "key", "name", "what", "text", "state")
log = logging.getLogger("kiro-voice")

_OPTIONS = re.compile(r"\[OPTIONS:([^\[\]\n]{1,600})\][*_\s]*$")   # Kiro Crew's own way to offer answers
_ITEM = re.compile(r"\s{0,8}(?:[-*•]|\(?(?:\d{1,2}|[A-Da-d])[.)])\s+(\S.*)$")
_SOURCES = re.compile(r"[*_#\s]{0,8}(?:sources?|references?)[*_\s]{0,8}(?::|$)", re.I | re.M)
_TO_OWNER = re.compile(r"\b(you|your|i|we|me|should|shall|prefer)\b", re.I)
_YES_NO = re.compile(r"(should|shall|can|may|do you want|would you like|want me|is it ok|is that ok|ok to|okay to|ready)\b", re.I)


def line(text: Any, limit: int) -> str:
    return re.sub(r"\s+", " ", outbound(str(text or ""))).strip()[:limit]


def _label(text: str) -> str:
    """A choice short enough for a button: the item itself, or its name before the explanation."""
    text = re.sub(r"[*_`]+", "", text).strip()
    if len(text) > MAX_LABEL:
        text = re.split(r":\s| [-–—] |\. ", text)[0]
    return text.rstrip(".;,") if len(text) <= MAX_LABEL else ""


def labels(items: list[str]) -> list[str]:
    """All of them or none: a button missing for one choice would hide it."""
    out = [_label(x) for x in items]
    return out if 2 <= len(out) <= MAX_CHOICES and all(out) and len(set(out)) == len(out) else []


def _split(text: str) -> tuple[str, list[str]]:
    """The question at the end of an answer, and the choices given with it."""
    body = text.strip()
    marker = _OPTIONS.search(body[-800:])
    if marker:
        raw = marker.group(1)
        found = [x.strip() for x in raw.split("|" if "|" in raw else ",") if x.strip()]
        return body[:body.rindex("[OPTIONS:")].rstrip(" *_\n"), labels(found)
    rows = [r for r in body.split("\n") if r.strip()]
    items: list[str] = []
    while rows and (m := _ITEM.match(rows[-1])):
        items.insert(0, m.group(1))
        rows.pop()
    if items and rows and rows[-1].rstrip(" *_:").endswith("?") and _TO_OWNER.search(rows[-1]):
        short = labels(items)
        return "\n".join(rows) if short else body, short
    last = re.split(r"(?<=[.!?])\s+", body)[-1].strip(" *_")
    if last.endswith("?") and _YES_NO.match(last) and not re.search(r"\bor\b", last, re.I):
        return body, ["Yes", "No"]
    return body, []


def choices(text: str) -> list[str]:
    return _split(text)[1]


def _without_sources(body: str) -> str:
    """The text before a closing list of sources, or all of it when there is nothing else."""
    parts = [p for p in re.split(r"\n[ \t]*\n", body.strip()) if p.strip()]
    end = len(parts)
    while end and re.fullmatch(r"[-*_\s]+", parts[end - 1]):
        end -= 1    # a dividing line
    start = end - 1
    while start > 0 and all(_ITEM.match(row) for row in parts[start].split("\n")):
        start -= 1    # the list itself may stand below its heading
    if start < 1 or not _SOURCES.match(parts[start]) or parts[end - 1].rstrip(" *_").endswith("?"):
        return body
    while start > 1 and re.fullmatch(r"[-*_\s]+", parts[start - 1]):
        start -= 1
    return "\n\n".join(parts[:start])


def approval_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    """What the page shows of a request that waits. The ids stay here; the page gives back only the mark."""
    waits = (row or {}).get("approval") if row and state(row) == APPROVAL else None
    return {k: waits[k] for k in ("mark", "tool", "kind", "purpose", "input", "here")} if waits else None


def question(text: str) -> str:
    """The part that asks, without the answers that become buttons and without the sources below it."""
    body, offered = _split(text)
    body = _without_sources(body)
    if not offered and _ITEM.match(body.split("\n")[-1]):
        return body[-600:]    # choices too long for buttons stay readable
    return body.split("\n\n")[-1].strip()[-600:]


def asks(text: str) -> bool:
    """The last paragraph asks something. shortcut: a question mark; Kiro Crew's own needs_input flag wins when set."""
    tail = text.strip().split("\n\n")[-1].strip()
    return tail.endswith("?") or "[OPTIONS:" in tail or bool(choices(text))


def state(row: dict[str, Any]) -> str:
    if row.get("pending_approval"):
        return APPROVAL
    if row.get("needs_input"):
        return QUESTION
    if row.get("running") or row.get("queue_len"):
        return WORKING
    if row.get("options"):
        return CHOICE
    return INTERRUPTED if row.get("interrupted") else IDLE


class Board:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path
        self.rows: list[dict[str, Any]] = []
        self.events: deque[dict[str, Any]] = deque(maxlen=MAX_EVENTS)
        self._seen: dict[str, tuple[str, str, str, str]] | None = None
        self._n = 0
        self._load()

    def _load(self) -> None:
        if self._path is None:
            return
        try:
            raw = json.loads(self._path.read_text("utf-8"))
            self.events.extend({k: e[k] for k in EVENT_KEYS} for e in raw["events"][:MAX_EVENTS])
            self._n = max((int(e["id"]) for e in self.events), default=0)
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError):
            self.events.clear()
            log.warning("the activity list could not be read; starting with an empty one")

    def _save(self) -> None:
        if self._path is None:
            return
        try:
            write_private(self._path, json.dumps({"events": list(self.events)}))
        except OSError:
            log.warning("the activity list could not be saved")

    def update(self, rows: list[dict[str, Any]], now: float) -> bool:
        """Take the new list and note what changed since the last one. The first list is only where things stand."""
        seen = {r["key"]: (state(r), str(r.get("last_message") or ""), str(r.get("step") or ""), (r.get("approval") or {}).get("mark", "")) for r in rows}
        before, self._seen = self._seen, seen
        newest = self._n
        changed = before != seen
        self.rows = rows
        if before is None:
            return True
        for r in sorted(rows, key=lambda r: r.get("last_ts") or 0):
            old, new = before.get(r["key"]), seen[r["key"]]
            if old == new or r.get("muted") or (old is None and new[0] == IDLE):
                continue
            what = self._what(r, old or (IDLE, "", "", ""), new)
            if what:
                self._n += 1
                name = line(f"Bot {r['bot']}" if r.get("bot") else r["title"], 60)
                self.events.appendleft({"id": self._n, "at": now, "key": r["key"], "name": name, "what": what[0], "text": line(what[1], 140), "state": new[0]})
        if self._n != newest:
            self._save()
        return changed

    @staticmethod
    def _what(row: dict[str, Any], old: tuple[str, str, str, str], new: tuple[str, str, str, str]) -> tuple[str, str] | None:
        said = "" if row.get("last_role") == "user" else new[1]
        if new[0] != old[0]:
            return {APPROVAL: ("Needs your approval", ""), QUESTION: ("Asked you a question", said), CHOICE: ("Waits for your choice", said),
                    WORKING: ("Started working", new[2]), INTERRUPTED: ("Was interrupted", ""), IDLE: ("Finished", said)}[new[0]]
        if new[0] == WORKING:
            return ("Next step", new[2]) if new[2] and new[2] != old[2] else None
        return ("Answered", said) if said and new[1] != old[1] else None

    @staticmethod
    def _sorted(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        rank = {APPROVAL: 0, QUESTION: 0, CHOICE: 0, WORKING: 1}
        return sorted(rows, key=lambda r: (rank.get(state(r), 2), -(r.get("last_ts") or 0)))

    @staticmethod
    def _row(r: dict[str, Any]) -> dict[str, Any]:
        return {"key": r["key"], "title": line(r["title"], 80), "state": state(r), "said": line(r.get("last_message"), 100),
                "mine": r.get("last_role") == "user", "at": r.get("last_ts") or 0, "step": line(r.get("step"), 120),
                "steps": r.get("steps") or "", "choices": labels(r["options"]) if state(r) == CHOICE else [], "approval": approval_view(r)}

    def view(self, hidden: set[str]) -> dict[str, Any]:
        """Sessions for the page, the ones that wait first. *hidden* already have a card of their own."""
        mine = [r for r in self.rows if not r.get("bot")]
        rows = self._sorted([r for r in mine if r["key"] not in hidden])
        return {"sessions": [self._row(r) for r in rows[:MAX_SESSIONS]], "sessionCount": len(rows), "sessionTotal": len(mine),
                "events": list(self.events)}

    def find(self, text: str) -> list[dict[str, Any]]:
        """Every session with all of the typed words in its title or last message, also those past the 40 the page holds."""
        words = text.lower().split()[:8]
        rows = [r for r in self.rows if not r.get("bot")]
        named = [r for r in rows if all(w in str(r["title"]).lower() for w in words)]
        other = [r for r in rows if r not in named and all(w in f"{r['title']} {r.get('last_message') or ''}".lower() for w in words)]
        return [self._row(r) for r in (self._sorted(named) + self._sorted(other))[:MAX_SESSIONS]]
