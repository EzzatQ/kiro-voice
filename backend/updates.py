"""One record for every update of a session or Bot: is it waiting, was it heard, is it settled.

Every call reads and writes the same records, so what was heard in one call is not told again in another. An update that
was told twice without a sign that it arrived is not told a third time: the page shows it as not confirmed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any

APPROVAL, QUESTION, FAILED, DONE = "approval", "question", "failed", "done"
ASKS = (APPROVAL, QUESTION)
WAITING, HEARD, SETTLED = "waiting", "heard", "settled"
RANK = {APPROVAL: 0, QUESTION: 1, FAILED: 2, DONE: 3}
TELL_AT_MOST = 2
KEEP = 200
SHORT, OLDER = 300, 1000    # characters kept once it was told, and once something newer came from the same session


@dataclass
class Stood:
    """Where a call stood when it was last looked at: its subject, and whether something was left unsaid."""
    key: str = ""
    title: str = ""
    staying: bool = False
    cut: bool = False
    unsaid: str = ""            # what the voice was about to say, as far as the vendor told it
    line: str = ""              # whom the owner was put through to


@dataclass
class Update:
    id: str
    key: str                    # the session or Bot chat it comes from: what the voice calls a subject
    title: str
    kind: str                   # approval | question | failed | done
    text: str
    at: float
    task: str = ""              # empty: from a session this app has no task in
    later: bool = False         # came after an answer that was told as the result
    state: str = WAITING
    sure: bool = True           # False: told, but nothing shows that the owner heard it
    given: int = 0              # how often the voice was asked to tell it
    decided: str = ""           # what the owner answered, if that is known
    dismissed: bool = False     # the owner put its question away without an answer

    @property
    def open(self) -> bool:
        """It asks for something, the owner heard it, and nobody answered yet."""
        return self.kind in ASKS and self.state == HEARD


class Updates:
    def __init__(self, rows: Iterable[dict[str, Any]] = (), counter: int = 0) -> None:
        names = set(Update.__dataclass_fields__)
        self.all = [Update(**{k: v for k, v in row.items() if k in names}) for row in rows]
        self.counter = counter

    def rows(self) -> list[dict[str, Any]]:
        old = [u for u in self.all if u.state == SETTLED or (u.state == HEARD and not u.open)]
        gone = {u.id for u in old[:-KEEP]}
        self.all = [u for u in self.all if u.id not in gone]
        return [asdict(u) for u in self.all]

    def add(self, key: str, title: str, kind: str, text: str, at: float, **more: Any) -> Update:
        self.settle(key)        # it went on, so an older question of it is over
        for older in self.waiting(key):
            older.text = older.text[:OLDER]
        self.counter += 1
        new = Update(f"u{self.counter}", key, title, kind, text, at, **more)
        self.all.append(new)
        return new

    def waiting(self, key: str | None = None) -> list[Update]:
        """What was not told yet, subject by subject: what asks for something first, then the oldest."""
        found = [u for u in self.all if u.state == WAITING and key in (None, u.key)]
        first: dict[str, tuple[int, float, int]] = {}
        for n, u in enumerate(found):
            first[u.key] = min(first.get(u.key, (9, 0.0, 0)), (RANK.get(u.kind, 3), u.at, n))
        return sorted(found, key=lambda u: first[u.key])

    def shown(self) -> list[tuple[Update, str]]:
        """For the page: new ones in the order they will be told, then what is still open or not confirmed.

        A dismissed approval stays: its session is held up until the owner decides."""
        rest = [(u, "open" if u.sure else "unsure") for u in self.all
                if u.state == HEARD and (u.open or not u.sure) and (u.kind == APPROVAL or not u.dismissed)]
        return [(u, "new") for u in self.waiting()] + rest

    def _of(self, ids: Iterable[str]) -> list[Update]:
        wanted = set(ids)
        return [u for u in self.all if u.id in wanted]

    def given(self, ids: Iterable[str]) -> None:
        for u in self._of(ids):
            u.given += 1

    def heard(self, ids: Iterable[str]) -> list[Update]:
        return [u for u in self._of(ids) if self._hear(u)]

    @staticmethod
    def _hear(u: Update) -> bool:
        if u.state == SETTLED:
            return False
        u.state, u.sure, u.text = HEARD, True, u.text[:SHORT]
        return True

    def doubted(self, ids: Iterable[str]) -> bool:
        """The voice began to tell them, and it is not certain that they arrived. Are they told once more?"""
        again = False
        for u in self._of(ids):
            if u.state == WAITING and u.given >= TELL_AT_MOST:
                u.state, u.sure = HEARD, False
            again = again or u.state == WAITING
        return again

    def spared(self, ids: Iterable[str]) -> None:
        """The owner put them off before they were told, so that attempt does not count."""
        for u in self._of(ids):
            if u.state != SETTLED:
                u.state, u.sure, u.given = WAITING, True, max(0, u.given - 1)

    def seen(self, key: str) -> list[Update]:
        """The owner read that chat."""
        return [u for u in self.all if u.key == key and (u.state == WAITING or not u.sure) and self._hear(u)]

    def answered(self, key: str, text: str = "") -> None:
        """The owner wrote to it after the voice had begun to tell these: telling them again would be out of date.
        Not so when it had asked something before them: then the words were for that question."""
        begun = next((n for n, u in enumerate(self.all) if u.key == key and u.state == WAITING), len(self.all))
        before = [u for u in self.all[:begun] if u.key == key][-1:]
        if begun < len(self.all) and before and before[0].kind == QUESTION and before[0].given and not before[0].decided:
            before[0].decided = text[:SHORT] or "yes"
            return
        for u in self.waiting(key):
            if u.given:
                self._hear(u)

    def dismiss(self, key: str, away: bool = True) -> None:
        """The owner put its question or approval away, or took that back. It was not answered, and is not told by itself."""
        for u in self.all:
            if u.key == key and u.kind in ASKS and self._hear(u):
                u.dismissed = away

    def settle(self, key: str, decided: str = "") -> None:
        """Its questions and approvals are answered or out of date. Results that were not told stay."""
        for u in self.all:
            if u.key == key and u.kind in ASKS and u.state != SETTLED:
                u.state, u.sure, u.decided, u.text = SETTLED, True, decided[:SHORT], u.text[:SHORT]
