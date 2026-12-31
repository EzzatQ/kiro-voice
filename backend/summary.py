"""Kiro Crew's summary of a session: its goals, how far each one is, and what is still open.

Kiro Crew writes it after a turn when the owner switched that on, and lets an app read it only for a session that this app started. Reading is free.
Bringing it up to date costs credits, so that happens only when the voice asks for it. The latest reply is always newer or as new: where the two differ, it is right.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from .crew import CrewError
from .prompts import fence

log = logging.getLogger("kiro-voice")

MAX_TEXT = 2800                  # characters given with an answer
MAX_OPEN, MAX_OPEN_TEXT = 8, 2400     # sessions whose open points come with the overview, and characters for all of them
REFRESH_WITHIN, LOOK_EVERY = 45.0, 2.0     # seconds; writing one took 14 in the middle and 35 at most
_STATES = {"needs-you": "waits for the owner", "in-progress": "not finished", "done": "done", "dropped": "dropped"}
_OPEN = ("needs-you", "in-progress")

NOTE = ("The summary covers the whole session, the latest answer only its last step. Asked how the session stands, what is open or about something earlier, answer from both. Where they "
        "differ, the latest answer is right. What stands after 'Next' is a suggestion and not decided. If neither says what the owner asks, such as a reason, say so and offer to ask the "
        "session itself: never fill it in.")
LINE_NOTE = ("The summary covers all of your work here, latest_reply only your last message. Asked how you stand, what is open or about something earlier, answer from both, as yourself. Where "
             "they differ, the last message is right. What stands after 'Next' is a suggestion and not decided. If neither says what the owner asks, such as a reason, or they want all of "
             "something, such as every file, call send_to_task with the question: never fill it in, and never say that there was nothing else.")
OUT_OF_DATE = ("The summary is out of date: work was done after it was written, so do not tell from it that something is still open or not done.")
REFRESH = (" When the owner asks how the whole session stands or what is open, say in a few words that you are looking, then call this tool again with refresh.")
NONE_YET = ("There is no summary of the whole session yet." + REFRESH)
NOT_NOW = " It can not be brought up to date while the session works."
FAILED = "The summary could not be brought up to date. Say so if it matters, and offer to ask the session itself."
OPEN_NOTE = ("What is still open in sessions that you started, from their summaries. Tell it when the owner asks what is open or how things stand, also for a session that is done: its last "
             "answer can be done while other points are open. What stands after 'next' is a suggestion. Another session that is not named here can have open points too.")


@dataclass(frozen=True)
class Goal:
    title: str
    state: str
    asked: str
    done: tuple[str, ...]
    steps: tuple[tuple[str, str], ...]       # what, why


@dataclass(frozen=True)
class Summary:
    goals: tuple[Goal, ...]
    facts: tuple[str, ...]
    stale: bool
    possible: bool = True        # Kiro Crew can write one for this session


def _one(value: Any, limit: int = 400) -> str:
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _all(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def understood(raw: dict[str, Any]) -> Summary | None:
    """None: Kiro Crew writes none for this session, or the owner has not switched it on."""
    if raw.get("enabled") is not True:
        return None
    goals = []
    for row in _all(raw.get("intents")):
        if isinstance(row, dict) and (title := _one(row.get("title"), 120)):
            steps = tuple((what, _one(s.get("why"), 200)) for s in _all(row.get("next_steps")) if isinstance(s, dict) and (what := _one(s.get("what"), 200)))
            state = row.get("state")
            goals.append(Goal(title, state if isinstance(state, str) and state in _STATES else "", _one(row.get("initial_intent")),
                              tuple(p for x in _all(row.get("progress")) if (p := _one(x))), steps))
    possible = raw.get("generate_state") == "ready"
    if not goals and not possible:
        return None
    return Summary(tuple(goals), tuple(f for x in _all(raw.get("constraints")) if (f := _one(x))), bool(raw.get("stale")), possible)


def as_text(summary: Summary) -> str:
    out = []
    for goal in summary.goals:
        out.append(f"Goal: {goal.title}" + (f" ({_STATES[goal.state]})" if goal.state else ""))
        if goal.asked:
            out.append(f"Asked for: {goal.asked}")
        out += [f"- {p}" for p in goal.done]
        out += [f"Next: {what}" + (f" (why: {why})" if why else "") for what, why in goal.steps]
    if summary.facts:
        out += ["Holds for this session:", *(f"- {f}" for f in summary.facts)]
    return "\n".join(out)


def open_points(summary: Summary | None) -> str:
    """One line, "" when nothing is open or the summary is too old to say so."""
    if summary is None or summary.stale:
        return ""
    return "; ".join(f"{g.title} ({_STATES[g.state]})" + (", next: " + " / ".join(what for what, _why in g.steps[:3]) if g.steps else "")
                     for g in summary.goals if g.state in _OPEN)[:500]


class Summaries:
    def __init__(self, crew: Any, sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep) -> None:
        self._crew, self._sleep = crew, sleep

    async def _stored(self, key: str) -> Summary | None:
        try:
            return understood(await self._crew.read_summary(key))
        except CrewError as exc:         # an older Kiro Crew has none; the answer goes out without it
            log.info("no summary of a session: %s", exc.code or exc.status)
            return None

    async def _fresh(self, key: str) -> Summary | None:
        """None when it could not be brought up to date."""
        try:
            return understood(await self._crew.write_summary(key, REFRESH_WITHIN))
        except CrewError as exc:
            log.info("the summary of a session was not brought up to date: %s", exc.code or exc.status)
            if exc.code != "summary_in_flight":
                return None
        for _ in range(int(REFRESH_WITHIN / LOOK_EVERY)):        # Kiro Crew is writing it already
            await self._sleep(LOOK_EVERY)
            found = await self._stored(key)
            if found is None or found.goals and not found.stale:
                return found
        return None

    async def give(self, key: str, *, busy: bool, refresh: Any = False, own_voice: bool = False) -> dict[str, str]:
        """What a tool's answer says of the whole session, {} when there is nothing."""
        found = await self._stored(key)
        if found is None:
            return {}
        due, failed = found.stale or not found.goals, False
        if due and not busy and (refresh is True or refresh == "true"):
            new = await self._fresh(key)
            found, failed = new or found, new is None or new.stale or not new.goals
            due = found.stale or not found.goals
        if not found.goals:
            return {"summary_note": FAILED if failed else NONE_YET} if not busy else {}
        note = LINE_NOTE if own_voice else NOTE
        if due:
            note = f"{OUT_OF_DATE}{NOT_NOW if busy else ' ' + FAILED if failed else REFRESH if found.possible else ''} {note}"
        return {"summary": fence(as_text(found), MAX_TEXT), "summary_note": note}

    async def open(self, sessions: list[tuple[str, str]]) -> dict[str, str]:
        """For the overview: the open points of these sessions, given as key and name."""
        some = sessions[:MAX_OPEN]
        lines = [f"{name} | {points}" for (_key, name), points in zip(some, map(open_points, await asyncio.gather(*(self._stored(key) for key, _ in some))), strict=True) if points]
        return {"open_points": fence("\n".join(lines), MAX_OPEN_TEXT), "open_points_note": OPEN_NOTE} if lines else {}
