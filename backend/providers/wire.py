"""What a message to a voice vendor means, for the debug log. Read from the message itself, never from what the app meant
to send. A message that is not known here is still shown: its text is always kept beside the parts."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

MASK = "[handle]"           # whoever has it can go on with the conversation

Message = dict[str, Any] | bytes
Part = dict[str, Any]


def _obj(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _rows(value: Any) -> list[dict[str, Any]]:
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def _loaded(value: Any) -> Any:
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return value


def _base64_bytes(value: Any) -> int:
    return len(value) * 3 // 4 if isinstance(value, str) else 0


def sound(message: Message) -> float:
    """Seconds of microphone sound in this message; 0 for any other."""
    if isinstance(message, bytes):
        return len(message) / 32_000
    if audio := _obj(message.get("audioInput")):
        return _base64_bytes(audio.get("content")) / 32_000
    if audio := _obj(_obj(message.get("realtimeInput")).get("audio")):
        return _base64_bytes(audio.get("data")) / 32_000
    if message.get("type") == "input_audio_buffer.append":
        return _base64_bytes(message.get("audio")) / 48_000
    return 0.0


def _tools(rows: Any) -> list[Part]:
    """As the vendor gets them, in one shape."""
    made = []
    for row in _rows(rows):
        spec = _obj(row.get("toolSpec")) or row
        schema = _obj(spec.get("inputSchema"))
        parameters = _loaded(schema.get("json")) if schema else spec.get("parameters")
        made.append({"name": str(spec.get("name") or ""), "description": str(spec.get("description") or ""),
                     "parameters": parameters})
    return [{"what": "tools", "tools": made}] if made else []


def _instructions(text: Any) -> list[Part]:
    return [{"what": "instructions", "text": text}] if isinstance(text, str) else []


def _result(call_id: Any, text: Any, name: Any = "") -> Part:
    return {"what": "result", "id": str(call_id or ""), **({"name": name} if name else {}),
            "text": text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)}


def _nova(messages: Sequence[dict[str, Any]]) -> list[Part]:
    parts: list[Part] = []
    start: dict[str, Any] = {}
    for message in messages:
        if opened := _obj(message.get("contentStart")):
            start = opened
            if start.get("type") == "AUDIO":
                parts.append({"what": "microphone"})
        elif "textInput" in message:
            role, text = start.get("role"), _obj(message["textInput"]).get("content")
            if role == "SYSTEM":
                parts += _instructions(text)
            elif start.get("interactive"):
                parts.append({"what": "note", "text": text})
            else:
                parts.append({"what": "history", "role": "voice" if role == "ASSISTANT" else "owner", "text": text})
        elif "toolResult" in message:
            asked = _obj(start.get("toolResultInputConfiguration")).get("toolUseId")
            parts.append(_result(asked, _obj(message["toolResult"]).get("content")))
        elif "sessionStart" in message:
            parts.append({"what": "settings"})
        elif "promptStart" in message:
            parts += _tools(_obj(_obj(message["promptStart"]).get("toolConfiguration")).get("tools"))
        elif "sessionEnd" in message:
            parts.append({"what": "goodbye"})
    return parts


def _gemini(message: dict[str, Any]) -> list[Part]:
    if setup := _obj(message.get("setup")):
        declared = [row for tool in _rows(setup.get("tools")) for row in _rows(tool.get("functionDeclarations"))]
        return [*_gemini_text(setup), *_tools(declared), {"what": "settings"}]
    if update := _obj(message.get("contextUpdate")):
        return _gemini_text(update)
    if said := _obj(message.get("realtimeInput")).get("text"):
        return [{"what": "note", "text": said}]
    return [_result(row.get("id"), _obj(row.get("response")).get("result"), row.get("name"))
            for row in _rows(_obj(message.get("toolResponse")).get("functionResponses"))]


def _gemini_text(holder: dict[str, Any]) -> list[Part]:
    parts = _rows(_obj(holder.get("systemInstruction")).get("parts"))
    return _instructions("\n".join(str(part.get("text") or "") for part in parts)) if parts else []


def _realtime(message: dict[str, Any]) -> list[Part]:
    match message.get("type"):
        case "session.update":
            session = _obj(message.get("session"))
            return [*_instructions(session.get("instructions")), *_tools(session.get("tools")), {"what": "settings"}]
        case "conversation.item.create":
            item = _obj(message.get("item"))
            if item.get("type") == "function_call_output":
                return [_result(item.get("call_id"), item.get("output"))]
            return [{"what": "note", "text": row.get("text")} for row in _rows(item.get("content"))]
        case "response.create":
            return [{"what": "ask"}]
    return []


def parts(messages: Sequence[Message]) -> list[Part]:
    """What these messages, sent together, bring to the model."""
    plain = [message for message in messages if isinstance(message, dict)]
    if len(plain) == 1 and (found := _realtime(plain[0]) if "type" in plain[0] else _gemini(plain[0])):
        return found
    return _nova(plain)


def _masked(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: {**_obj(inner), "handle": MASK} if key == "sessionResumption" and _obj(inner).get("handle")
                else _masked(inner) for key, inner in value.items()}
    return [_masked(inner) for inner in value] if isinstance(value, list) else value


def exact(messages: Sequence[Message]) -> list[Any]:
    """The messages as they went out, but without the handle of the conversation."""
    return [_masked(message) for message in messages if isinstance(message, dict)]
