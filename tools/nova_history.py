"""Measures what Nova takes as history when a connection opens, and how much it reads aloud in one turn. This costs money.

    python tools/nova_history.py --aws-profile NAME [--kb 0 40 100 150 190 210] [--shapes parts turns fenced]

The history is invented talk about code. "parts" is one long message of the owner in pieces of less than 50 KB, "turns" is owner and
voice in alternation. "fenced" is one message as the app sends a session's text, inside its data marks, with words that a content filter
might mind. Each connection gets three spoken questions, about a fact at the start, in the middle and at the end.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import tempfile
import time
from collections import Counter
from collections.abc import AsyncIterator, Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import aws, metering  # noqa: E402
from backend.prompts import fence  # noqa: E402
from backend.providers import link as links, nova  # noqa: E402
from tools.voice_evals import FRAME, VOICE_RATE, Speech  # noqa: E402

PIECE = 48_000          # bytes; the guide allows 50 KB in one textInput
OPEN_WITHIN, ANSWER_WITHIN = 60.0, 30.0
QUIET = 3.0
PROMPT = ("You are a voice assistant for a software developer. Answer questions about the earlier conversation in one short sentence. "
          "If you do not know something, say so.")
FACTS = (("start", "The code name of the release is Bluebird.", "What is the code name of the release?", r"blue ?bird"),
         ("middle", "The office plant is called Walter.", "What is the office plant called?", r"walter"),
         ("end", "The new server listens on port 4817.", "Which port does the new server listen on?", r"4817|48 17|4 8 1 7|forty[- ]eight seventeen|four thousand,? eight hundred (and )?seventeen|four eight one seven"))
TALK = ("The parser fails when a date has no time zone, so I added a default and a test for it.",
        "I moved the retry loop out of the client. It waits one, two and then four seconds before it gives up.",
        "Three tests are slow because each one starts its own database. Sharing one saves about forty seconds.",
        "The build broke after the upgrade, because the old option was removed. I changed the config file.",
        "In the function load_page the cache key misses the language, so French readers saw the German page.",
        "I killed the hanging process, removed the lock file and ran the migration again. It finished this time.",
        "The branch has two commits. The first one renames the module, the second one deletes the dead code.",
        "The review asks for a smaller change, so I split the pull request in two and left the refactoring for later.")

HARSH = ("Kill the worker if it hangs, and kill its child processes too.", "The test simulates an attack on the login form with an injected query.",
         "The password field is empty when the token has expired.", "Dependency injection makes the exploit test simpler to write.",
         "The master branch was poisoned by a bad cache, so I nuked the cache and executed the job again.")


def talk(size: int) -> list[str]:
    """About this many bytes of messages, with one fact near each end and one in the middle."""
    if not size:
        return []
    lines, used, wanted = [], 0, [(0.0, FACTS[0][1]), (0.5, FACTS[1][1]), (1.0, FACTS[2][1])]
    while used < size:
        line = f"Step {len(lines) + 1}. {TALK[len(lines) % len(TALK)]}"
        if wanted[0][0] < 1 and used >= wanted[0][0] * size:
            line += " " + wanted.pop(0)[1]
        lines.append(line)
        used += len(line) + 1
    lines[-1] += " " + FACTS[2][1]
    return lines


def history(shape: str, size: int) -> list[tuple[str, str]]:
    lines = talk(size)
    if shape == "fenced":
        return [("USER", fence("\n".join(f"{line} {HARSH[i % len(HARSH)]}" if i % 3 == 0 else line for i, line in enumerate(lines)), 2 * size))]
    if shape == "parts" or not lines:
        return [("USER", "\n".join(lines))] if lines else []
    block = max(1, len(lines) // 40)      # some 40 messages, whatever the size
    blocks = [" ".join(lines[i:i + block]) for i in range(0, len(lines), block)]
    return [("ASSISTANT" if i % 2 else "USER", text) for i, text in enumerate(blocks)]


def pieces(text: str, limit: int = PIECE) -> list[str]:
    raw, out = text.encode(), []
    while raw:
        part = raw[:limit].decode(errors="ignore")
        out.append(part)
        raw = raw[len(part.encode()):]
    return out


class HistoryLink(nova.NovaLink):
    """The app's own connection with this history as it is: not trimmed, and a long message sent in pieces."""

    async def begin(self, lines: list[tuple[str, str]]) -> str:
        """Opens once, without the app's second try with less text. Returns why Nova refused, "" if it did not."""
        self._history = lines
        trim, nova.trim_history = nova.trim_history, lambda kept: kept
        try:
            self._conn = await self._open_with(True, True)
        finally:
            nova.trim_history = trim
        self._last_audio = self._clock()
        self._keeper = asyncio.create_task(self._keep())
        return self._conn.error

    async def _text(self, conn: nova._Conn, role: str, text: str, *, interactive: bool) -> None:
        if len(text.encode()) <= PIECE:
            return await super()._text(conn, role, text, interactive=interactive)
        ids = {"promptName": conn.prompt, "contentName": f"history-{id(text)}"}
        await conn.send({"contentStart": {**ids, "type": "TEXT", "interactive": interactive, "role": role, "textInputConfiguration": {"mediaType": "text/plain"}}},
                        *({"textInput": {**ids, "content": part}} for part in pieces(text)), {"contentEnd": ids})


@dataclass
class Heard:
    text: str = ""
    first_sound: float | None = None    # seconds after the owner's last word
    seconds: float = 0.0
    refused: str = ""


@dataclass
class Result:
    shape: str
    kb: int
    refused: str = ""
    opened: float = 0.0
    recalled: dict[str, bool] = field(default_factory=dict)
    first_sound: list[float | None] = field(default_factory=list)
    said: list[str] = field(default_factory=list)
    tokens: list[dict[str, float]] = field(default_factory=list)      # one for each question; the first has the opening too
    seconds: float = 0.0


async def ask(link: HistoryLink, events: AsyncIterator[links.Event], pcm: bytes, tokens: Counter[str], within: float) -> Heard:
    """Speaks a question and listens until the answer was played or nothing comes."""
    due = time.monotonic()
    for i in range(0, len(pcm), len(FRAME)):
        await link.hear(pcm[i:i + len(FRAME)].ljust(len(FRAME), b"\0"))
        due += 0.1
        await asyncio.sleep(max(0.0, due - time.monotonic()))
    heard, asked = Heard(), time.monotonic()
    active = asked
    waiting: asyncio.Future[links.Event] | None = None
    try:
        while time.monotonic() - asked < within:
            waiting = waiting or asyncio.ensure_future(anext(events))
            done, _ = await asyncio.wait({waiting}, timeout=0.2)
            now = time.monotonic()
            if not done:
                if heard.first_sound is not None and now > max(active, asked + heard.first_sound + heard.seconds) + QUIET:
                    break
                continue
            event, waiting = waiting.result(), None
            active = now
            if isinstance(event, links.Sound):
                heard.first_sound = now - asked if heard.first_sound is None else heard.first_sound
                heard.seconds += len(event.pcm) / 2 / VOICE_RATE
            elif isinstance(event, links.Words) and event.role == "assistant":
                heard.text += event.text
            elif isinstance(event, links.Used):
                for way, kinds in metering.nova_counts(event.report).items():
                    if isinstance(kinds, dict):
                        tokens.update({f"{way} {kind}": n for kind, n in kinds.items()})
            elif isinstance(event, links.Fault):
                heard.refused = event.message
            elif isinstance(event, links.Ended):
                heard.refused = heard.refused or "the connection ended"
                break
    finally:
        if waiting is not None:
            waiting.cancel()
            await asyncio.wait({waiting})
    heard.text = heard.text.strip()
    return heard


async def measure(shape: str, kb: int, setup: links.Setup, speech: Speech, **more: object) -> Result:
    result, began = Result(shape, kb), time.monotonic()
    link = HistoryLink(setup, **more)
    try:
        result.refused = await asyncio.wait_for(link.begin(history(shape, kb * 1000)), OPEN_WITHIN)
        result.opened = round(time.monotonic() - began, 1)
        if result.refused:
            return result
        for where, _fact, question, answer in FACTS:
            tokens: Counter[str] = Counter()
            # A new reader for each question: a cancelled one is finished.
            heard = await ask(link, link.stream(), await asyncio.to_thread(speech, question, "en"), tokens, ANSWER_WITHIN)
            result.tokens.append(dict(tokens))     # asdict cannot copy a Counter
            result.recalled[where] = bool(re.search(answer, heard.text, re.I))
            result.first_sound.append(None if heard.first_sound is None else round(heard.first_sound, 1))
            result.said.append(heard.text)
            if heard.refused:
                result.refused = heard.refused
                break
    except Exception as exc:
        result.refused = f"{type(exc).__name__}: {str(exc)[:200]}"
    finally:
        await link.close()
        result.seconds = round(time.monotonic() - began, 1)
    return result


async def read_aloud(setup: links.Setup, speech: Speech, **more: object) -> dict[str, object]:
    """How far one spoken turn gets: numbered sentences, so the place where it stops can be told."""
    text = " ".join(f"Sentence {i + 1}. {TALK[i % len(TALK)]}" for i in range(90))
    tokens: Counter[str] = Counter()
    link, began = HistoryLink(setup, **more), time.monotonic()
    try:
        refused = await asyncio.wait_for(link.begin([("USER", "This is the text of a report:\n" + text)]), OPEN_WITHIN)
        heard = Heard(refused=refused)
        if not refused:
            question = "Please read the whole report to me, word for word, from sentence one to the last sentence. Do not stop in between."
            heard = await ask(link, link.stream(), await asyncio.to_thread(speech, question, "en"), tokens, 420)
    except Exception as exc:
        heard = Heard(refused=f"{type(exc).__name__}: {str(exc)[:200]}")
    finally:
        await link.close()
    return {"refused": heard.refused, "characters": len(heard.text), "of": len(text), "spoken_seconds": round(heard.seconds, 1), "ends_with": heard.text[-160:],
            "tokens": tokens, "seconds": round(time.monotonic() - began, 1)}


async def run(args: argparse.Namespace, speech: Speech, save: Callable[[dict[str, object]], None], **more: object) -> None:
    """Saves after each measurement, because each one was paid for."""
    setup = links.Setup(lambda _language: PROMPT, [], aws_profile=args.aws_profile, aws_region=args.region)
    results = []
    wanted = [(shape, kb) for kb in args.kb for shape in args.shapes if shape != "fenced" and (kb or shape == args.shapes[0])]
    for shape, kb in wanted + ([("fenced", 100)] if "fenced" in args.shapes else []):
        results.append(asdict(await measure(shape, kb, setup, speech, **more)))
        save({"history": results})
        print(json.dumps(results[-1]), flush=True)
    if args.read:
        reading = await read_aloud(setup, speech, **more)
        save({"history": results, "one_turn": reading})
        print(json.dumps(reading), flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measures how much history Nova takes when a connection opens. This costs money.")
    parser.add_argument("--aws-profile", required=True)
    parser.add_argument("--region", choices=aws.REGIONS, default=aws.REGIONS[0])
    parser.add_argument("--kb", type=int, nargs="+", default=[0, 40, 100, 150, 190, 210])
    parser.add_argument("--shapes", nargs="+", choices=("parts", "turns", "fenced"), default=["parts", "turns", "fenced"], help="fenced: at 100 KB only")
    parser.add_argument("--read", action=argparse.BooleanOptionalAction, default=True, help="also try how much one spoken turn holds")
    parser.add_argument("--out", type=Path, default=ROOT / "evals" / "results" / "nova-history.json")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="kiro-voice-speech-") as folder:
        speech = Speech(Path(folder))
        if not speech.ready:
            print("There is no voice for the questions: this needs a Mac, or espeak-ng.", file=sys.stderr)
            return 2
        args.out.parent.mkdir(parents=True, exist_ok=True)
        asyncio.run(run(args, speech, lambda found: args.out.write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8")))
    print(f"Saved: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
