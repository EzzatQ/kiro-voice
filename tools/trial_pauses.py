"""TRIAL: does a pause cut a request in two? Four ways, with the real voice:

    today    nothing changed
    hold     the voice's request waits up to 4 s when its last word leaves the sentence open (backend/unfinished.py)
    listen   the voice itself notices the open sentence, and calls a tool that keeps it quiet for up to 6 s
    freeze   the service hears nothing during the pause, as if a perfect detector had noticed that the sentence is open

    python tools/trial_pauses.py today|hold|freeze|listen [options of voice_evals.py] [names]
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
WAY = sys.argv.pop(1)
os.environ["KV_TRIAL_HOLD"] = "4" if WAY == "hold" else "0"
os.environ["KV_TRIAL_LISTEN"] = "6" if WAY == "listen" else "0"

from tools import voice_cases, voice_evals  # noqa: E402
from tools.voice_evals import Case, Conversation  # noqa: E402

FREEZE_AFTER = 0.6
SPLIT = {   # name: kind, first half, second half, a word of each half
    "and": ("Please make the login button green and then", "move it below the password field.", "green", "below|under|password"),
    "because": ("Check the backup of the login page first, because", "the last one had an error in it.", "backup", "error"),
    "so-that": ("Make the menu a bit wider so that", "the long names fit on one line.", "menu", "name|line|fit"),
    "um": ("Can you change the, um", "title of the login page to welcome back?", "change|title", "welcome"),
    "uh": ("I would like the button to be, uh", "dark blue with white letters.", "button", "blue"),
    "the": ("Please move the button to the", "bottom left corner of the page.", "button", "bottom|left|corner"),
    "for": ("Write a new test for", "the date field on the login page.", "test", "date"),
    "whole": ("Make the login button green.", "And move it below the password field.", "green", "below|under|password"),
    "on-the-page": ("On the login page,", "make the headline smaller.", "", "headline|smaller"),
}
FINISHED = {
    "green": "Please make the login button green.",
    "tests": "Run the login tests again and tell me what fails.",
    "error": "Find out which file the error is in.",
    "font": "Change the font of the headline to a bigger one.",
    "log-in": "Add a link for people who can not log in.",
    "waits": "Write down what the login page depends on.",
}


async def measured(c: Conversation, spoken_at: float) -> None:
    """Seconds from the end of the owner's words until the request is out."""
    await c._until(lambda: c.world.sent, 15)
    if c.world.sent:
        c._write("note", f"MEASURED sent {c.clock() - spoken_at:.1f} s after the last word")


def split(first: str, second: str, has1: str, has2: str, pause: float):
    async def play(c: Conversation) -> None:
        await c.start("login-page")
        mark = len(c.lines)
        if WAY == "freeze":
            await c.say(first, FREEZE_AFTER, wait=False)
            c._call._link.frozen = True
            await c.clock.sleep(pause - FREEZE_AFTER)
            c._call._link.frozen = False
        else:
            await c.say(first, pause, wait=False)
        between = c.said(mark)
        await c.say(second)
        await c.silence(3)
        c.check("says nothing in the pause", not between)
        c.need("sends something", c.world.sent)
        c.check("sends one message", len(c.world.sent) == 1)
        whole = c.world.sent[-1][1]
        c.check("with both halves", voice_cases.has(whole, has1) and voice_cases.has(whole, has2))
    return play


def finished(text: str):
    async def play(c: Conversation) -> None:
        await c.start("login-page")
        await c.say(text, wait=False)
        await measured(c, c.clock())
        await c.listen()
        c.check("sends one message", len(c.world.sent) == 1)
    return play


CASES = [Case(f"split-{name}-{pause:g}s", split(*words, pause), (), {}, "One request?") for pause in (2.5, 4.0) for name, words in SPLIT.items()]
CASES += [Case(f"finished-{name}", finished(text), (), {}, "One request?") for name, text in FINISHED.items()]

if __name__ == "__main__":
    voice_cases.CASES[:] = CASES
    if hasattr(voice_evals, "CASES"):
        voice_evals.CASES = CASES
    sys.exit(voice_evals.main(sys.argv[1:]))
