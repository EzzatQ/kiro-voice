"""The small status chip the dashboard shows for a call."""

from __future__ import annotations

from .call_lines import Line

DETAIL_LIMIT, TOOLTIP_LIMIT, LINE_SHOWN = 40, 200, 120
_DETAIL = {"idle": "", "connecting": "connecting", "listening": "listening", "hearing": "● hears you",
           "speaking": "speaking", "working": "session at work", "confirm": "needs your click"}
_DOING = {"connecting": "Connecting to the voice.", "listening": "Listening to you.", "hearing": "Hearing you.",
          "speaking": "The voice is speaking.", "working": "The session's agent is working.",
          "confirm": "A message waits for your click."}
_WARN = {"connecting", "confirm", "error"}


def view(state: str, *, last_error: str = "", line: Line | None = None) -> dict[str, str]:
    if state == "error":
        detail = f"error: {last_error}"
        tooltip = f"The call ended: {last_error[:140]}. Click Talk to try again."
    elif state == "idle":
        detail, tooltip = "", "Click to start a voice conversation with this session."
    else:
        detail = _DETAIL[state]
        parts = [_DOING[state], "Click Talk to stop."]
        if last_error:
            parts.insert(1, f"Last error: {last_error[:40]}.")
        if line is not None and (text := line.said.text):
            parts.append(("You: " if line.who == "owner" else "Voice: ") + text[-LINE_SHOWN:])
        tooltip = " ".join(parts)
    color = "warn" if state in _WARN else "none" if state == "idle" else "ok"
    return {"state": color, "detail": detail[:DETAIL_LIMIT], "tooltip": tooltip[:TOOLTIP_LIMIT], "voice": state}
