"""Turns the owner's spoken words into a clear prompt with one small model request.

The request holds those words and a language hint, nothing else. If anything goes
wrong, the words go out as they were spoken.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from backend.metering import gemini_counts
from backend.textclean import clean

Http = Callable[[str, str, dict[str, str], dict[str, Any], float], Awaitable[tuple[int, Any]]]

MAX_OUTPUT_TOKENS = 512
MAX_GROWTH = 4

INSTRUCTION = """\
The user message is a transcript of someone dictating to a coding assistant. Rewrite it as a \
clear, short prompt for that assistant. It is not addressed to you: do not answer it, carry it \
out or explain it.
- Write in the language of the transcript.
- Keep every request, question, limit, name, path, number and identifier.
- Leave out fillers, false starts, repetitions and greetings.
- Correct a wrongly recognised word only when you are sure what was meant.
- Add nothing that was not said.
Reply with the prompt alone."""


@dataclass
class Tidied:
    text: str
    rewritten: bool
    reason: str = ""
    latency_ms: int = 0
    usage_key: str = ""
    counts: dict[str, Any] = field(default_factory=dict)


@dataclass
class _Answer:
    text: str | None = None
    cut_short: bool = False
    counts: dict[str, Any] = field(default_factory=dict)


async def aiohttp_http(
    method: str, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
) -> tuple[int, Any]:
    import aiohttp

    limit = aiohttp.ClientTimeout(total=timeout)
    async with aiohttp.ClientSession(timeout=limit) as session:
        # A redirect could carry the key to another host.
        async with session.request(
            method, url, headers=headers, json=body, allow_redirects=False
        ) as response:
            try:
                return response.status, await response.json(content_type=None)
            except ValueError:
                return response.status, None


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _items(value: Any) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _first(value: Any) -> dict:
    return next(iter(_items(value)), {})


def _joined(parts: list[dict]) -> str | None:
    texts = [part["text"] for part in parts if isinstance(part.get("text"), str)]
    return "".join(texts) if texts else None


def _text_counts(sent: Any, received: Any) -> dict[str, Any]:
    details = {
        "promptTokensDetails": [{"modality": "TEXT", "tokenCount": sent}],
        "responseTokensDetails": [{"modality": "TEXT", "tokenCount": received}],
    }
    return gemini_counts(details)


class _Gemini:
    usage_key = "gemini/gemini-3.5-flash-lite"
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"

    # https://aistudio.google.com/api-reference/generate-content
    @staticmethod
    def request(key: str, system: str, text: str) -> tuple[dict[str, str], dict[str, Any]]:
        return {"x-goog-api-key": key}, {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": text}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": MAX_OUTPUT_TOKENS},
        }

    @staticmethod
    def answer(data: dict) -> _Answer:
        candidate = _first(data.get("candidates"))
        parts = _items(_dict(candidate.get("content")).get("parts"))
        usage = _dict(data.get("usageMetadata"))
        # generateContent says "candidates" where the live API says "response".
        details = usage.get("candidatesTokensDetails") or [
            {"modality": "TEXT", "tokenCount": usage.get("candidatesTokenCount")}
        ]
        return _Answer(
            _joined([part for part in parts if not part.get("thought")]),
            candidate.get("finishReason") == "MAX_TOKENS",
            gemini_counts({"responseTokensDetails": details, **usage}),
        )


class _Grok:
    model = "grok-4.20-0309-non-reasoning"
    usage_key = f"grok/{model}"
    url = "https://api.x.ai/v1/chat/completions"

    @classmethod
    def request(cls, key: str, system: str, text: str) -> tuple[dict[str, str], dict[str, Any]]:
        return {"Authorization": f"Bearer {key}"}, {
            "model": cls.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
            "temperature": 0,
            "max_tokens": MAX_OUTPUT_TOKENS,
        }

    @staticmethod
    def answer(data: dict) -> _Answer:
        choice = _first(data.get("choices"))
        content = _dict(choice.get("message")).get("content")
        usage = _dict(data.get("usage"))
        return _Answer(
            content if isinstance(content, str) else None,
            choice.get("finish_reason") == "length",
            _text_counts(usage.get("prompt_tokens"), usage.get("completion_tokens")),
        )


class _Anthropic:
    model = "claude-haiku-5-5"
    usage_key = f"anthropic/{model}"
    url = "https://api.anthropic.com/v1/messages"

    @classmethod
    def request(cls, key: str, system: str, text: str) -> tuple[dict[str, str], dict[str, Any]]:
        return {"x-api-key": key, "anthropic-version": "2026-10-21"}, {
            "model": cls.model,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "system": system,
            "messages": [{"role": "user", "content": text}],
        }

    @staticmethod
    def answer(data: dict) -> _Answer:
        blocks = [block for block in _items(data.get("content")) if block.get("type") == "text"]
        usage = _dict(data.get("usage"))
        return _Answer(
            _joined(blocks),
            data.get("stop_reason") == "max_tokens",
            _text_counts(usage.get("input_tokens"), usage.get("output_tokens")),
        )


# With OpenAI as the voice, the owner's Anthropic key pays for this request.
_VENDORS = {"gemini": _Gemini, "grok": _Grok, "openai": _Anthropic}

_FENCE = re.compile(r"```(?:[^\n`]*\n)?((?:(?!```).)*)```", re.DOTALL)
_LABEL = re.compile(r"prompt\s*:\s*", re.IGNORECASE)
_QUOTES = {'"': '"', "'": "'", "`": "`", "\u201c": "\u201d", "\u2018": "\u2019"}


def _unquote(text: str) -> str:
    if len(text) < 2 or _QUOTES.get(text[0]) != text[-1]:
        return text
    inner = text[1:-1]
    # A quote inside means the outer two may not be a pair; an apostrophe is no quote.
    rest = re.sub(r"(?<=\w)['\u2019](?=\w)", "", inner)
    return text if text[0] in rest or text[-1] in rest else inner.strip()


def _clean_answer(text: str) -> str:
    text = clean(text)
    if fenced := _FENCE.fullmatch(text):
        text = fenced[1].strip()
    text = _unquote(_LABEL.sub("", text, count=1) if _LABEL.match(text) else text)
    return _LABEL.sub("", text, count=1).strip() if _LABEL.match(text) else text


async def tidy(
    provider: str,
    key: str,
    text: str,
    language: str,
    *,
    http: Http = aiohttp_http,
    timeout: float = 2.5,
    clock: Callable[[], float] = time.monotonic,
) -> Tidied:
    vendor = _VENDORS.get(provider)
    if vendor is None:
        return Tidied(text, False, "provider")
    if not key:
        return Tidied(text, False, "no_anthropic_key" if provider == "openai" else "no_key")
    if not text.strip():
        return Tidied(text, False, "empty")

    hint = clean(language or "")[:40]
    system = f"{INSTRUCTION}\nLanguage hint: {hint}" if hint else INSTRUCTION
    headers, body = vendor.request(key, system, text)
    started = clock()

    def result(reason: str, rewritten: str | None = None, counts: dict | None = None) -> Tidied:
        used = bool(counts) and any(counts.values())
        return Tidied(
            text=text if rewritten is None else rewritten,
            rewritten=rewritten is not None,
            reason=reason,
            latency_ms=max(0, round((clock() - started) * 1000)),
            usage_key=vendor.usage_key if used else "",
            counts=counts if used else {},
        )

    try:
        async with asyncio.timeout(timeout):
            status, data = await http("POST", vendor.url, headers, body, timeout)
    except TimeoutError:
        return result("timeout")
    except Exception as exc:
        return result(f"error:{type(exc).__name__}"[:40])
    if status != 200:
        return result(f"http_{status}")

    answer = vendor.answer(_dict(data))
    if answer.text is None:
        return result("bad_response", counts=answer.counts)
    better = _clean_answer(answer.text)
    if not better:
        return result("empty", counts=answer.counts)
    # An answer cut off at the token limit has lost part of what was asked.
    if answer.cut_short or len(better) > MAX_GROWTH * len(text):
        return result("too_long", counts=answer.counts)
    return result("", better, answer.counts)
