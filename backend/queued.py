"""Messages that wait until a session or Bot is free, and the tools to read, cancel and merge them.

Kiro Crew lets an app change the queue only of a session that this app started. Its queue is used there. For a Bot's chat
and for the owner's other sessions Kiro Voice keeps the message itself while they are busy, and sends it when their turn ends.
A message that went into Kiro Crew's queue there could not be taken back.
"""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from .crew import CrewError
from .prompts import fence

log = logging.getLogger("kiro-voice")

KEPT_SECONDS = 3 * 3600.0       # a message that waited longer is not sent any more: the owner is told instead
SHOWN = 300                     # characters of one waiting message, for the voice
QUEUED = "queued behind its current step"
HAS_TO_WAIT = {"status": QUEUED, "say": "Say in one short sentence that it waits until the work before it is done. Never say that it was added to that work."}
_OWN_WORDS = re.compile(r'\n\n\(From a voice call\. The owner\'s own words, as transcribed: ".*?"\)(?=\n\n|\s*$)', re.S)
_WORD = re.compile(r"[^\W_]+")
_SMALL = {"the", "one", "message", "messages", "queued", "waiting", "about", "that", "this", "with", "and", "for", "to", "of", "a", "an", "it"}
_PLACES = {"first": 0, "oldest": 0, "last": -1, "latest": -1, "newest": -1}

_WHOSE = {"type": "string", "description": "Such as t3, or the name of a Bot or session. Leave it out for whoever the owner is connected to, or when only one has messages waiting."}
QUEUE_TOOLS: list[dict[str, Any]] = [
    {"name": "list_queued", "description": "The messages to a session or Bot that wait because it is still busy, and that it has not seen yet.",
     "parameters": {"type": "object", "properties": {"task_id": _WHOSE}}},
    {"name": "cancel_queued", "description": "Take back a message that still waits, so that it never runs. Call it when the owner says 'cancel the last message', "
                                             "'forget what I just sent' or the like. The work that is already running goes on: that is stop_task.",
     "parameters": {"type": "object", "properties": {"task_id": _WHOSE,
         "which": {"type": "string", "description": "'last', 'first', 'all', or a few words that the message contains. Leave it out only when one message waits."}}}},
    {"name": "merge_queued", "description": "Make one message out of all that wait for a session or Bot, so that it works on them together and not one after the other.",
     "parameters": {"type": "object", "properties": {"task_id": _WHOSE}}},
]


@dataclass
class Kept:
    """A message that Kiro Voice keeps for a chat that is busy."""
    id: str
    text: str = field(repr=False)
    at: float
    began: bool = False         # nothing of its task runs yet: what the chat works on now is not for this task


class Outbox:
    """By chat, in the order in which the messages will go out. Saved with the tasks."""

    def __init__(self, rows: Any = None) -> None:
        self._by_key: dict[str, list[Kept]] = {}
        self._count = 0
        for key, kept in (rows or {}).items():
            for row in kept:
                self.add(str(key), str(row["text"]), float(row["at"]), bool(row.get("began")))

    def rows(self) -> dict[str, list[dict[str, Any]]]:
        return {key: [asdict(m) for m in kept] for key, kept in self._by_key.items()}

    def add(self, key: str, text: str, at: float, began: bool = False) -> None:
        self._count += 1
        self._by_key.setdefault(key, []).append(Kept(f"h{self._count}", text, at, began))

    def of(self, key: str) -> list[Kept]:
        return list(self._by_key.get(key, ()))

    def keys(self) -> list[str]:
        return list(self._by_key)

    def take(self, key: str, message_id: str) -> Kept | None:
        found = next((m for m in self._by_key.get(key, ()) if m.id == message_id), None)
        if found is not None:
            self._by_key[key].remove(found)
            if not self._by_key[key]:
                del self._by_key[key]
        return found

    def merge(self, key: str, text: str) -> None:
        kept = self._by_key[key]
        kept[0].text = text
        del kept[1:]

    def drop(self, key: str) -> int:
        return len(self._by_key.pop(key, ()))


@dataclass
class Waiting:
    id: str
    text: str = field(repr=False)


def spoken(text: str) -> str:
    """The message without the transcript that goes along with it."""
    return _OWN_WORDS.sub("", text).strip()


def busy(row: dict[str, Any]) -> bool:
    return bool(row.get("running") or row.get("queue_len"))


def pick(waiting: list[Waiting], which: str) -> list[Waiting]:
    """The messages these words mean. None when that is not clear: the wrong one must never be cancelled."""
    said = _WORD.findall(which.lower())
    if not said:
        return waiting if len(waiting) == 1 else []
    if "all" in said or "both" in said or "everything" in said:
        return waiting
    named = [w for w in said if w not in _SMALL]
    if len(named) == 1 and named[0] in _PLACES:
        return [waiting[_PLACES[named[0]]]]
    if not named:
        return waiting if len(waiting) == 1 else []
    hits = [sum(w in _WORD.findall(spoken(m.text).lower()) for w in named) for m in waiting]
    best = max(hits)
    return [waiting[hits.index(best)]] if best and hits.count(best) == 1 else []


def _listed(waiting: list[Waiting]) -> str:
    rows = (" ".join(spoken(m.text).split()) for m in waiting)
    return fence("\n".join(f"{i}. {t if len(t) <= SHOWN else t[:SHOWN] + '...'}" for i, t in enumerate(rows, 1)), 4000)


class QueueTools:
    """The part of the Orchestrator that sends to a busy session or Bot, and that changes what waits there."""

    # -- sending ------------------------------------------------------------------------------------
    async def _deliver(self, key: str, text: str, before: dict[str, Any], *, ours: bool, began: bool = False) -> bool:
        """Sends, or lets it wait. *ours*: a session this app started, whose queue in Kiro Crew it may change."""
        if not ours and busy(before):
            self.ledger.outbox.add(key, text, self._clock(), began)
            self.ledger.save()
            return True
        return bool((await self._crew.send_chat(key, text)).get("queued"))

    async def _send_kept(self, task: Any, now: dict[str, Any]) -> bool:
        """The turn ended: its answer is told, then the next message that waited goes out. One at a time, as in Kiro Crew's queue.

        True when nothing else is to be done with this task now.
        """
        kept = self.ledger.outbox.of(task.target)
        if not kept or busy(now):
            return False
        if self._clock() - kept[0].at > KEPT_SECONDS:
            await self._news(task, "failed", "It was busy for too long.")
            return True
        if not kept[0].began and task.status != "done":
            await self._judge(task, now)
            if task.status != "done":       # it asked something: the owner's answer comes before what waits
                return True
        # Taken out first: a message that may have arrived must not go out twice.
        message = self.ledger.outbox.take(task.target, kept[0].id)
        self.ledger.save()
        if message is None:                 # cancelled a moment ago
            return True
        task.status, task.detail, task.told, task.again, task.followed = "working", "", True, False, True
        task.baseline, task.sent_at = now.get("total") or 0, self._clock()
        task.updated = task.sent_at
        try:
            await self._crew.send_chat(task.target, message.text)
        except CrewError as exc:
            await self._news(task, "failed", f"A message that waited could not be sent: {exc.brief()}.")
            return True
        self.ledger.save()
        await self._push()
        return True

    def _keeps_for(self, task: Any) -> bool:
        """After a restart a finished task can still have a message that waits."""
        return bool(self.ledger.outbox.of(task.target)) and self._latest_task(task.target) is task

    def _unsent(self, key: str) -> str:
        """For work that ended while messages waited: they are dropped, and the owner has to know."""
        count = self.ledger.outbox.drop(key)
        return f" {'A message' if count == 1 else f'{count} messages'} that waited for it {'was' if count == 1 else 'were'} not sent." if count else ""

    # -- what waits ---------------------------------------------------------------------------------
    async def _waiting(self, key: str) -> list[Waiting]:
        if self._ours(key):
            return [Waiting(m["id"], m["text"]) for m in await self._crew.read_queue(key)]
        return [Waiting(m.id, m.text) for m in self.ledger.outbox.of(key)]

    def _ours(self, key: str) -> bool:
        return any(t.kind == "session" and t.target == key for t in self.ledger.tasks.values())

    def _latest_task(self, key: str) -> Any:
        return next((t for t in reversed(self.ledger.tasks.values()) if t.target == key), None)

    async def _whose_queue(self, ref: Any) -> tuple[str, str, list[Waiting]] | dict[str, Any]:
        """The chat that is meant, its name and what waits there, or the answer for the voice when that is not clear."""
        if str(ref or "").strip() or self.direct:
            task, peer, hits = await self._target(ref or self.direct, connected=not str(ref or "").strip())
            if hits:
                return self._which(hits)
            if task is None and peer is None:
                return {"error": "no such task", "tasks": [t.line() for t in self._shown()]}
            key, name = self._subject_of(task, peer)
            return key, name, await self._waiting(key)
        keys = dict.fromkeys([*self.ledger.outbox.keys(), *(t.target for t in self.ledger.tasks.values() if t.kind == "session" and t.status in ("working", "approval", "question"))])
        found = [(key, waiting) for key in keys if (waiting := await self._waiting(key))]
        if len(found) > 1:
            return {"error": "messages wait for several sessions or Bots; ask which one is meant",
                    "waiting_for": fence("\n".join(f"{self._name_of(key)}: {len(waiting)}" for key, waiting in found), 1500)}
        return (found[0][0], self._name_of(found[0][0]), found[0][1]) if found else ("", "", [])

    def _name_of(self, key: str) -> str:
        task = self._latest_task(key)
        return task.title if task else "a session"

    async def _nothing(self, key: str) -> dict[str, Any]:
        """Nothing that can be changed waits. What the owner typed in the dashboard may wait there all the same."""
        try:
            others = bool(key) and not self._ours(key) and (await self._crew.get_slot(key)).get("queue_len")
        except CrewError:
            others = False
        if others:
            return {"error": "a message waits there in Kiro Crew, but this app may not change it",
                    "say": "Say that this message was not sent through this call, so the owner can only cancel or change it in that chat."}
        return {"error": "no message waits", "say": "Say that nothing waits any more: what was sent has already reached it, or was never sent."}

    def _result(self, key: str, **more: Any) -> dict[str, Any]:
        task = self._latest_task(key)
        return {**({"task_id": task.id} if task else {}), **more}

    # -- the tools ----------------------------------------------------------------------------------
    async def _t_list_queued(self, args: dict[str, Any]) -> dict[str, Any]:
        found = await self._whose_queue(args.get("task_id"))
        if isinstance(found, dict):
            return found
        key, name, waiting = found
        if not waiting:
            nothing = await self._nothing(key)
            return self._result(key, waiting=0, say=nothing["say"])
        return self._result(key, waits_for=fence(name, 100), waiting=len(waiting), messages=_listed(waiting),
                            say="Name each message in a few words, not only how many there are.")

    async def _t_cancel_queued(self, args: dict[str, Any]) -> dict[str, Any]:
        found = await self._whose_queue(args.get("task_id"))
        if isinstance(found, dict):
            return found
        key, name, waiting = found
        if not waiting:
            return await self._nothing(key)
        chosen = pick(waiting, str(args.get("which") or ""))
        if not chosen:
            return {"error": "nothing was cancelled: it is not clear which message is meant; ask the owner", "messages": _listed(waiting)}
        gone, began = [], False
        for message in chosen:
            if self._ours(key):
                if await self._crew.cancel_queued(key, message.id):
                    gone.append(message)
            elif (kept := self.ledger.outbox.take(key, message.id)) is not None:
                gone.append(message)
                began = began or kept.began
        self.ledger.save()
        if not gone:
            return {"error": "too late: it has started on that message, and nothing was cancelled", "say": "Say so, and offer to stop the task."}
        left = [m for m in waiting if m not in chosen]
        if not left:
            await self._no_more_waits(key, began)
        elif began:
            self.ledger.outbox.of(key)[0].began = True
            self.ledger.save()
        late = len(chosen) - len(gone)
        task = self._latest_task(key)
        rest = f", and how many still wait ({len(left)})." if left else ", and that the work before it goes on." if task and task.status == "working" else "."
        return self._result(key, status="cancelled", waits_for=fence(name, 100), cancelled=_listed(gone), still_waiting=len(left),
                            **({"too_late_for": late} if late else {}), say="Say in one short sentence what was cancelled" + rest)

    async def _t_merge_queued(self, args: dict[str, Any]) -> dict[str, Any]:
        found = await self._whose_queue(args.get("task_id"))
        if isinstance(found, dict):
            return found
        key, name, waiting = found
        if not waiting:
            return await self._nothing(key)
        if len(waiting) == 1:
            return {"error": "only one message waits, so there is nothing to merge", "messages": _listed(waiting)}
        text, late = "\n\n".join(m.text for m in waiting), 0
        if self._ours(key):
            # First the whole text, then the others out: if the first has started, nothing has changed and nothing is lost.
            if not await self._crew.edit_queued(key, waiting[0].id, text):
                return {"error": "too late: it has started on the first message, and nothing was merged", "say": "Say so. The others still wait, one after the other."}
            for message in waiting[1:]:
                try:
                    late += not await self._crew.cancel_queued(key, message.id)
                except CrewError as exc:
                    log.info("a merged message is still in the queue: %s", exc.brief())
                    late += 1
        else:
            self.ledger.outbox.merge(key, text)
            self.ledger.save()
        return self._result(key, status="merged into one message", waits_for=fence(name, 100), merged=len(waiting),
                            **({"note": f"{late} of them could not be taken out and may also run alone. Say so."} if late else {}),
                            say="Say in one short sentence that they are one message now.")

    async def _no_more_waits(self, key: str, began: bool) -> None:
        """The last waiting message was taken back: the task is about what still runs, or about nothing."""
        task = self._latest_task(key)
        if task is None or task.status not in ("working", "approval"):
            return
        if began:
            self._set(task, "done" if task.detail else "stopped", task.detail or "The message was cancelled before it was sent.", told=True)
        elif self._ours(key):
            task.baseline = 0       # the count from before the message would call the running answer a missing one
            try:
                now = await self._read(task)
            except CrewError:
                now = {"running": True}         # the watcher looks again
            if not (busy(now) or now.get("still_working") or now.get("pending_approval")):     # it had answered before, and that was told
                self._set(task, "done", now.get("last_assistant") or "", told=True)
            self.ledger.save()
