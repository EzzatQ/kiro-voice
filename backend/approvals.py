"""The owner's own press on an approval card of the page. Nothing else may use this.

Only `web.py` imports it, for one route that takes the signed-in owner alone. The voice has no tool that leads here, and
the voice's own objects (the call, the desk, the crew they share) do not hold it. `tests/test_approvals.py` keeps it so.
"""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import quote

from .crew import Crew, CrewError
from .slots import slot_key

log = logging.getLogger("kiro-voice")

_PRESS = re.compile(r"[\w-]{8,64}")
GONE = "It no longer waits. It was answered elsewhere, or its time ran out."
CHANGED = "The request changed. Read it again."
NOT_HERE = "This one can only be answered in its own chat."
UNKNOWN = "Kiro Crew did not answer, so it is not known whether this arrived. Look at the session."


class Approvals:
    def __init__(self, crew: Crew) -> None:
        self._crew = crew

    async def answer(self, key: str, mark: str, allow: bool, press: str) -> dict[str, Any]:
        """Allow or reject the one request with this *mark*: a digest of all that the card showed.

        Kiro Crew is asked first what waits now, and is then told which request is meant, so a press can never reach another one.
        """
        if not mark or not _PRESS.fullmatch(press):
            return {"error": "That is not a press on a card.", "code": "invalid"}
        try:
            row = next((r for r in await self._crew.list_slots() if slot_key(r["key"]) == slot_key(key)), None)
        except CrewError as exc:
            return {"error": f"Nothing was sent: {exc.brief()}", "code": "offline"}
        waits = row["approval"] if row else None
        if not waits:
            return {"error": GONE, "code": "gone"}
        if waits["mark"] != mark:
            return {"error": CHANGED, "code": "changed"}
        if not waits["here"]:
            return {"error": NOT_HERE, "code": "not_here"}
        try:
            # Not a method of Crew: the voice's own code holds a Crew, and must find nothing there that answers.
            done = await self._crew._call("POST", f"/api/chat/slots/{quote(slot_key(row['key']), safe='')}/approve", json={
                "action": "approved" if allow else "rejected_once", "origin": "native",
                "request_id": waits["request_id"], "request_mid": waits["request_mid"], "response_id": press})
        except CrewError as exc:
            log.info("an approval was not answered: %s", exc.brief())
            if exc.code == "slot_not_found":
                return {"error": NOT_HERE, "code": "not_here"}
            if exc.status in (404, 409):
                return {"error": GONE, "code": "gone"}
            if exc.status == 400:       # such as a command that a rule of Kiro Crew blocked: only the owner's own chat may lift that
                return {"error": NOT_HERE, "code": "not_here"}
            if exc.status == 403:
                return {"error": "Kiro Crew does not let Kiro Voice answer this. Look at its permissions, or answer in the chat.", "code": "not_allowed"}
            return {"error": UNKNOWN if exc.offline else f"It was not sent: {exc.brief()}", "code": "failed"}
        outcome = str(((done.get("decision") if isinstance(done, dict) else None) or {}).get("outcome") or "")
        if outcome and (outcome == "approved") != allow:
            return {"error": f"It was already answered: {outcome.replace('_', ' ')}.", "code": "gone"}
        log.info("the owner %s a request on the page", "allowed" if allow else "rejected")
        return {"status": "allowed" if allow else "rejected"}
