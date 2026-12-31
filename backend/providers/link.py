"""The shape every vendor adapter has: one live voice connection and the events it gives."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from typing import Any


class Trace:
    """Where a call writes down what happens, for debug mode. This one writes nothing; `backend.trace.CallLog` does."""

    id = ""     # of the log, for the page to show it

    # From an adapter. It calls `sent` at the last step before the network, with the very message that goes out.
    def opening(self, *, resumed: bool = False) -> int:
        """A connection is being opened; returns its number. `resumed`: the vendor still has the conversation."""
        return 0

    def connection(self, number: int, state: str, reason: str = "") -> None:
        """`state`: ready, refused or closed."""

    def sent(self, number: int, *messages: dict[str, Any] | bytes, failed: str = "") -> None:
        pass

    # From the call
    def add(self, kind: str, **more: Any) -> int:
        """Returns the number of the event, for `because`."""
        return 0

    def cause(self) -> int:
        """The event that what happens now goes back to."""
        return 0

    def because(self, event: int) -> AbstractContextManager[Any]:
        """What happens inside goes back to this event."""
        return nullcontext()

    def words(self, words: Words) -> None:
        pass

    def heard(self, pcm: bytes) -> None:
        """Sound of the voice; only its length is kept."""

    def turn(self) -> None:
        pass

    def end(self) -> None:
        pass


@dataclass
class Setup:
    instructions: Callable[[str], str]      # language tag -> system text
    tools: list[dict[str, Any]]             # {name, description, parameters, async}
    language: str = "en-US"
    voice: str = ""
    also_spoken: tuple[str, ...] = ()
    key: str = field(default="", repr=False)
    aws_profile: str = ""
    aws_region: str = ""
    patience: str = "patient"
    trace: Trace = field(default_factory=Trace, repr=False)


@dataclass
class Sound:
    """PCM16 LE mono, 24 kHz."""
    pcm: bytes


@dataclass
class Words:
    role: str                               # "user" or "assistant"
    text: str
    final: bool = False
    whole: bool = False                     # replaces the open line instead of adding to it
    item: str = ""


@dataclass
class Planned:
    """What the voice is about to say, known before it is heard. Not for the page, nor for the conversation."""
    text: str


@dataclass
class Cut:
    """The owner began to speak over the answer."""


@dataclass
class TurnDone:
    pass


@dataclass
class Call:
    id: str
    name: str
    args: dict[str, Any]


@dataclass
class Dropped:
    """The vendor withdrew these tool calls."""
    ids: list[str]


@dataclass
class Leaving:
    """The vendor will close this connection soon; `time_left` is in the vendor's own notation."""
    time_left: str


@dataclass
class Used:
    report: dict[str, Any]


@dataclass
class Fault:
    message: str


@dataclass
class Ended:
    """Always the last event."""


Event = Sound | Words | Planned | Cut | TurnDone | Call | Dropped | Leaving | Used | Fault | Ended


class Link:
    name = ""
    setup: Setup
    cut_within = 3.0        # seconds after the owner's last word in which the service says that it was interrupted

    async def open(self) -> None:
        """Connect and set up; raises with a readable reason."""
        raise NotImplementedError

    async def close(self) -> None:
        """Never raises."""
        raise NotImplementedError

    async def renew(self) -> None:
        """A new connection for the same conversation."""
        raise NotImplementedError

    async def change(self, to: str) -> None:
        """A new connection with the set-up as it is now, for the conversation called *to*: a new one, or one that was left before."""
        raise NotImplementedError

    def forget(self, words: str) -> None:
        """The owner's last words were for the app and are done, such as "back". Whoever keeps the conversation here takes them out, so that they are not done again
        when it goes on. A service that keeps it itself cannot."""

    @property
    def can_rest(self) -> bool:
        """Would `renew` still know the conversation after `rest`?"""
        return False

    async def rest(self) -> None:
        """Close the connection and keep the conversation; `renew` goes on with it. The stream waits meanwhile."""
        raise NotImplementedError

    async def hear(self, pcm: bytes) -> None:
        """Microphone sound, PCM16 LE mono 16 kHz. Dropped while there is no connection."""
        raise NotImplementedError

    async def note(self, text: str) -> None:
        """The app tells the model something to speak about. Dropped while there is no connection."""
        raise NotImplementedError

    async def typed(self, text: str) -> None:
        await self.note(f"The owner typed this instead of saying it: {text}")

    async def answer(self, call_id: str, name: str, result: Any, *, when_idle: bool = False) -> None:
        raise NotImplementedError

    async def speak(self, tag: str) -> str:
        """Change the language during the call; returns the method used."""
        raise NotImplementedError

    async def quiet(self) -> None:
        """The page has played everything."""

    def stream(self) -> AsyncIterator[Event]:
        raise NotImplementedError


def usage_key(provider: str, model: str) -> str:
    return f"{provider}/{model.removeprefix('models/')}"
