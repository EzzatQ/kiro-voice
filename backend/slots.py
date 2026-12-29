"""Reading the dashboard's session rows ("slots"). The fields vary between versions, so a wrong type never raises."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import UTC, datetime
from typing import Any

BOT_PREFIX = "member-"
_BOT_MEMORY = ".memory-"
_UNNAMED = {"", "bot", "new session", "new chat", "untitled"}
_RECENT = 6
MAX_REQUEST = 40_000    # longer than anyone reads before pressing: such a request is answered in its own chat


def slot_key(session_key: str) -> str:
    return session_key.strip().removeprefix("dashboard:")


def bot_slug(key: str) -> str:
    """The Bot a chat belongs to, or "" for an ordinary session."""
    if not key.startswith(BOT_PREFIX):
        return ""
    slug, found, _ = key.removeprefix(BOT_PREFIX).partition(_BOT_MEMORY)
    return slug if found else ""


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _first_text(raw: dict, *names: str) -> str:
    return next((raw[n] for n in names if isinstance(raw.get(n), str) and raw[n].strip()), "")


def _integer(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def row_key(raw: Any) -> str:
    """The key under any of its names; "" for an unusable row."""
    return _first_text(raw, "key", "slot", "id") if isinstance(raw, dict) else ""


def _seconds(value: Any) -> float:
    try:
        if isinstance(value, str):
            moment = datetime.fromisoformat(value.strip())
            value = (moment if moment.tzinfo else moment.replace(tzinfo=UTC)).timestamp()
        seconds = float(value) if _number(value) else 0.0
    except (ValueError, OverflowError, OSError):
        return 0.0
    return seconds if math.isfinite(seconds) else 0.0


def _last_activity(raw: dict) -> int | float | str:
    for name in ("last_activity", "updated_at"):
        value = raw.get(name)
        if value and (_number(value) or isinstance(value, str)):
            return value
    return 0


def _whole(value: Any) -> str:
    if value is None or isinstance(value, str):
        return value or ""
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)


def _answerable(raw: dict) -> bool:
    """Sessions whose requests Kiro Crew lets this app answer: the owner's own on this machine, and the app's own."""
    if raw.get("mode") == "member" or raw.get("executor") == "remote":
        return False
    linked = str(raw.get("linked_session_key") or "")
    if raw.get("app"):
        return raw["app"] == "kiro-voice" and not linked
    return raw.get("origin", "user") == "user" and (not linked or linked.startswith("dashboard:"))


def approval_of(raw: dict) -> dict | None:
    """The request that waits for the owner, in full, or None. `mark` stands for exactly this text and this request.

    `here` says whether the page can answer it: only a request of the session itself, in words the page shows in full.
    """
    info = raw.get("pending_approval_info")
    if not isinstance(info, dict) or not info:
        return None
    shown = {"tool": _text(info.get("tool")), "kind": _text(info.get("tool_kind")), "purpose": _text(info.get("tool_purpose")),
             "input": _whole(info.get("tool_input"))}
    ids = {name: _text(info.get(name)) for name in ("request_id", "request_mid")}
    mark = hashlib.sha256(json.dumps([*shown.values(), *ids.values()]).encode("utf-8", "replace")).hexdigest()[:32]
    whole = bool(shown["tool"] or shown["input"]) and sum(map(len, shown.values())) <= MAX_REQUEST
    here = info.get("origin") == "native" and all(ids.values()) and whole and _answerable(raw)
    return {name: text[:MAX_REQUEST] for name, text in shown.items()} | ids | {"mark": mark, "here": here}


def _title(raw: dict, key: str) -> str:
    return (_first_text(raw, "title", "name", "label") or key)[:120]


def _bot_name(title: str, agent: str) -> str:
    name = " ".join(title.split())
    unnamed = name.lower() in _UNNAMED or name.lower().startswith(BOT_PREFIX)
    return agent if unnamed else name


def _row(raw: dict, key: str) -> dict:
    title = _title(raw, key)
    options = raw.get("options") if raw.get("has_options") is True else None
    todo = raw.get("todo") if isinstance(raw.get("todo"), dict) else {}
    completed, total = _integer(todo.get("completed")), _integer(todo.get("total"))
    slug = bot_slug(slot_key(key)) if raw.get("mode") == "member" else ""
    agent = (_first_text(raw, "agent") or slug) if slug else ""
    return {
        "key": key,
        "title": title,
        "running": bool(raw.get("running")),
        "pending_approval": bool(raw.get("pending_approval")),
        "approval": approval_of(raw),
        "needs_input": bool(raw.get("needs_input")),
        "muted": bool(raw.get("muted")),
        "last_activity": _last_activity(raw),
        "options": [o for o in options if isinstance(o, str)] if isinstance(options, list) else [],
        "step": _text(todo.get("current")),
        "steps": f"{completed} of {total}" if completed is not None and total is not None and total > 0 else "",
        "interrupted": bool(raw.get("interrupted") or raw.get("interrupted_by_sign_in")),
        "queue_len": _integer(raw.get("queue_depth")) or 0,
        "last_message": _text(raw.get("last_message")),
        "last_role": _text(raw.get("last_conv_role")),
        "last_ts": _seconds(raw.get("last_activity_ts")),
        "bot_agent": agent,
        "bot": _bot_name(title, agent) if agent else "",
    }


def list_row(raw: Any) -> dict | None:
    key = row_key(raw)
    return _row(raw, key) if key else None


def row_detail(raw: Any) -> dict:
    """A row of the list as the state of one session."""
    key = row_key(raw)
    if not key:
        raw = {}
    row = _row(raw, key)
    messages = raw.get("messages")
    return row | {
        "pending_approval": row["pending_approval"] or bool(raw.get("pending_approval_info")),
        "last_assistant": "" if row["last_role"] == "user" else row["last_message"],
        "total": len(messages) if isinstance(messages, list) else _integer(messages),
        "last_error": "The session stopped because a sign-in is needed." if raw.get("interrupted_by_sign_in") else "",
        "activity": raw.get("last_activity_ts"),
    }


def _message_text(message: dict) -> str:
    content = message.get("content") or message.get("text")
    if not isinstance(content, list):
        return _text(content)
    parts = [_first_text(p, "text", "content") if isinstance(p, dict) else _text(p) for p in content]
    return "\n".join(p for p in parts if p)


def own_detail(raw: Any) -> dict:
    """The full view of a session this app started."""
    if not isinstance(raw, dict):
        from .crew import CrewError  # crew imports this module
        raise CrewError("the session could not be read")
    key = row_key(raw)
    found = raw.get("messages")
    messages = [m for m in found if isinstance(m, dict)] if isinstance(found, list) else []
    last_assistant, last_role, last_error = "", "", ""
    pending = bool(raw.get("pending_approval"))
    for message in messages:
        role = message.get("role")
        if role in ("assistant", "agent"):
            last_role = "assistant"
            text = _message_text(message)
            last_assistant = text if text.strip() else last_assistant
        elif role == "user":
            last_role = "user"
    for message in messages[-_RECENT:]:
        meta = message.get("meta") if isinstance(message.get("meta"), dict) else {}
        if message.get("role") == "permission" and meta.get("resolved") is not True:
            pending = True
        if message.get("role") == "error" or meta.get("error"):
            last_error = _message_text(message).strip()[:300] or "error"
    queue = raw.get("queue")
    return {
        "key": key,
        "title": _title(raw, key),
        "running": bool(raw.get("running")),
        "pending_approval": pending,
        "last_activity": _last_activity(raw),
        "last_assistant": last_assistant,
        "last_role": last_role,
        "last_error": last_error,
        "total": _integer(raw.get("total")),
        "queue_len": len(queue) if isinstance(queue, list) else 0,
        "activity": raw.get("activity"),
    }


def state_of(row: dict) -> str:
    phrases = (
        ("pending_approval", "waits for the owner's approval"),
        ("needs_input", "asked the owner a question"),
        ("running", "working"),
        ("queue_len", "has messages queued"),
        ("options", "waits for the owner to choose an answer"),
        ("interrupted", "was interrupted"),
    )
    return next((phrase for name, phrase in phrases if row.get(name)), "idle")
