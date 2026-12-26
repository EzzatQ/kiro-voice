"""Counts use per local day and model, and estimates what it costs."""

from __future__ import annotations

import copy
import math
from collections.abc import Iterator
from datetime import date
from typing import Any

PRICES_CHECKED = "2026-12-04"
STALE_AFTER_DAYS = 60
LEGACY = "legacy"

# US dollars per million tokens. No entry means the vendor lists no price.
_TOKEN_PRICES: dict[str, dict[str, dict[str, float]]] = {
    "gemini/gemini-4-live": {
        "input": {"TEXT": 0.75, "AUDIO": 3, "IMAGE": 1, "VIDEO": 1},
        "output": {"TEXT": 4.50, "AUDIO": 12},
    },
    "openai/gpt-realtime-2.1": {
        "input": {"TEXT": 4, "AUDIO": 32, "IMAGE": 5},
        "cached": {"TEXT": 0.40, "AUDIO": 0.40, "IMAGE": 0.50},
        "output": {"TEXT": 24, "AUDIO": 64},
    },
    "gemini/gemini-3.5-flash-lite": {"input": {"TEXT": 0.30}, "output": {"TEXT": 2.50}},
    "anthropic/claude-haiku-5-5": {"input": {"TEXT": 0.10}, "output": {"TEXT": 0.50}},
    "grok/grok-4.20-0309-non-reasoning": {"input": {"TEXT": 1.25}, "output": {"TEXT": 2.50}},
}
# US dollars per connected minute.
_MINUTE_PRICES = {"grok/grok-voice-3.0": 0.08}

SOURCES = {
    "gemini": "https://aistudio.google.com/docs/models/gemini-4-live#pricing",
    "grok": "https://docs.grok.com/developers/models",
    "openai": "https://developers.openai.com/api/docs/pricing",
    "anthropic": "https://platform.claude.com/docs/en/about-claude/pricing",
}
USAGE_PAGES = {
    "gemini": "https://aistudio.google.com/usage",
    "grok": "https://console.x.ai",
    "openai": "https://platform.openai.com/usage",
    "anthropic": "https://platform.claude.com/usage",
}
TOOLTIP = (
    "An estimate worked out on this computer from the reported tokens or connected minutes "
    f"with the prices of {PRICES_CHECKED}, not a bill."
)

_SECTIONS = ("input", "output", "cached")
_EXTRAS = ("thoughts", "unclassified_input", "tool_use_prompt")
_GEMINI_MODALITIES = {"TEXT", "AUDIO", "IMAGE", "VIDEO", "DOCUMENT"}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _amount(value: Any) -> int | float:
    """The value if it is a positive number, else 0."""
    return value if _is_number(value) and value > 0 else 0


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _add(target: dict, name: str, amount: int | float) -> None:
    if amount:
        target[name] = _amount(target.get(name)) + amount


def _add_tokens(target: dict, counts: Any) -> None:
    counts = _dict(counts)
    for section in _SECTIONS:
        if not isinstance(target.get(section), dict):
            target[section] = {}
        for modality, amount in _dict(counts.get(section)).items():
            _add(target[section], str(modality), _amount(amount))
    for extra in _EXTRAS:
        target[extra] = _amount(target.get(extra)) + _amount(counts.get(extra))


def _has_tokens(tokens: Any) -> bool:
    tokens = _dict(tokens)
    return any(_amount(n) for section in _SECTIONS for n in _dict(tokens.get(section)).values()) or any(
        _amount(tokens.get(extra)) for extra in _EXTRAS
    )


def _numbers(report: Any, prefix: str = "") -> Iterator[tuple[str, int | float]]:
    for name, value in _dict(report).items():
        path = f"{prefix}{name}"
        if isinstance(value, dict):
            yield from _numbers(value, path + ".")
        elif _amount(value):
            yield path[:60], value


def _add_reported(target: dict, report: Any) -> None:
    for name, value in report:
        total = round(_amount(target.get(name)) + _amount(value), 4)
        if total:
            target[name] = total


class Meter:
    def __init__(self, raw: Any = None) -> None:
        self.data: dict[str, Any] = {"version": 2, "days": {}}
        if not isinstance(raw, dict):
            return
        days = self.data["days"]
        if raw.get("version") == 2:
            for day, models in _dict(raw.get("days")).items():
                if isinstance(models, dict):
                    days[day] = {k: copy.deepcopy(v) for k, v in models.items() if isinstance(v, dict)}
            return
        for day, minutes in raw.items():
            if isinstance(day, str) and len(day) == 10 and _is_number(minutes) and minutes >= 0:
                days[day] = {LEGACY: {"minutes": minutes, "sessions": 0, "turns": 0}}

    def _entry(self, day: str, model: str) -> dict[str, Any]:
        entry = self.data["days"].setdefault(day, {}).setdefault(model, {})
        for name in ("minutes", "sessions", "turns"):
            entry[name] = _amount(entry.get(name))
        return entry

    def minutes(self, day: str, model: str, amount: float) -> None:
        if _amount(amount):
            entry = self._entry(day, model)
            entry["minutes"] = round(entry["minutes"] + amount, 4)

    def session(self, day: str, model: str) -> None:
        self._entry(day, model)["sessions"] += 1

    def tokens(self, day: str, model: str, counts: dict) -> None:
        entry = self._entry(day, model)
        entry["turns"] += 1
        if _has_tokens(counts):
            if not isinstance(entry.get("tokens"), dict):
                entry["tokens"] = {}
            _add_tokens(entry["tokens"], counts)

    def reported(self, day: str, model: str, report: dict) -> None:
        numbers = list(_numbers(report))
        if numbers:
            entry = self._entry(day, model)
            if not isinstance(entry.get("reported"), dict):
                entry["reported"] = {}
            _add_reported(entry["reported"], numbers)

    def minutes_on(self, day: str) -> float:
        models = self.data["days"].get(day, {})
        return round(float(sum(_amount(entry.get("minutes")) for entry in models.values())), 4)

    def summary(self, today: date) -> dict[str, Any]:
        day_key = today.isoformat()
        models: dict[str, dict[str, dict]] = {}
        for day, entries in self.data["days"].items():
            for model, entry in entries.items():
                periods = models.setdefault(model, {"today": {}, "month": {}, "total": {}})
                _add_period(periods["total"], entry)
                if day[:7] == day_key[:7]:
                    _add_period(periods["month"], entry)
                if day == day_key:
                    _add_period(periods["today"], entry)
        for model, periods in models.items():
            for period in periods.values():
                period["cost"] = estimate(model, period)
        return {
            "models": models,
            "pricesChecked": PRICES_CHECKED,
            "pricesStale": (today - date.fromisoformat(PRICES_CHECKED)).days > STALE_AFTER_DAYS,
            "staleAfterDays": STALE_AFTER_DAYS,
            "sources": dict(SOURCES),
            "vendorUsagePages": dict(USAGE_PAGES),
            "tooltip": TOOLTIP,
        }


def _add_period(period: dict, entry: dict) -> None:
    period["minutes"] = round(period.get("minutes", 0) + _amount(entry.get("minutes")), 4)
    for name in ("sessions", "turns"):
        period[name] = period.get(name, 0) + _amount(entry.get(name))
    if _has_tokens(entry.get("tokens")):
        _add_tokens(period.setdefault("tokens", {}), entry["tokens"])
    reported = _dict(entry.get("reported"))
    if reported:
        _add_reported(period.setdefault("reported", {}), reported.items())


def estimate(model: str, counts: dict) -> dict[str, Any]:
    """The cost of one summary period. What has no listed price is named, never guessed."""
    counts = _dict(counts)
    if model == LEGACY:
        note = "minutes recorded before models were counted separately"
        return {"usd": None, "unknown": [note], "basis": "unknown"}
    if model in _MINUTE_PRICES:
        usd = round(_amount(counts.get("minutes")) * _MINUTE_PRICES[model], 6)
        return {"usd": usd, "unknown": [], "basis": "minutes"}
    tokens = _dict(counts.get("tokens"))
    prices = _TOKEN_PRICES.get(model)
    if prices is None:
        used = (
            any(_amount(counts.get(name)) for name in ("minutes", "sessions", "turns"))
            or _has_tokens(tokens)
            or bool(counts.get("reported"))
        )
        return {"usd": None, "unknown": [f"model {model}"] if used else [], "basis": "unknown"}

    parts: list[float] = []
    unknown: list[str] = []

    def charge(amount: Any, price: float | None, label: str) -> None:
        if not _amount(amount):
            return
        if price is not None:
            parts.append(amount * price)
        elif label not in unknown:
            unknown.append(label)

    for section in _SECTIONS:
        for modality, amount in _dict(tokens.get(section)).items():
            label = "cached input" if section == "cached" else f"{section} {modality}"
            charge(amount, prices.get(section, {}).get(modality), label)
    charge(tokens.get("thoughts"), prices["output"].get("TEXT"), "thoughts")
    charge(tokens.get("unclassified_input"), None, "unclassified input")
    charge(tokens.get("tool_use_prompt"), None, "tool use prompt")
    usd = round(sum(parts) / 1_000_000, 6) if parts else None
    return {"usd": usd, "unknown": unknown, "basis": "tokens"}


def _empty_counts() -> dict[str, Any]:
    return {"input": {}, "output": {}, "cached": {}}


def gemini_counts(usage_metadata: Any) -> dict[str, Any]:
    usage = _dict(usage_metadata)
    counts = _empty_counts()
    for section, field in (
        ("input", "promptTokensDetails"),
        ("output", "responseTokensDetails"),
        ("cached", "cacheTokensDetails"),
    ):
        details = usage.get(field)
        for item in details if isinstance(details, list) else ():
            item = _dict(item)
            name = item.get("modality")
            if not isinstance(name, str) or not name:
                name = "MODALITY_UNSPECIFIED"
            modality = name.upper() if name.upper() in _GEMINI_MODALITIES else f"OTHER:{name[:20]}"
            _add(counts[section], modality, _amount(item.get("tokenCount")))
    _add(counts, "thoughts", _amount(usage.get("thoughtsTokenCount")))
    _add(counts, "tool_use_prompt", _amount(usage.get("toolUsePromptTokenCount")))
    rest = _amount(usage.get("promptTokenCount")) - sum(counts["input"].values())
    _add(counts, "unclassified_input", _amount(rest))
    return counts


def openai_counts(usage: Any) -> dict[str, Any]:
    usage = _dict(usage)
    counts = _empty_counts()
    details = _dict(usage.get("input_token_details"))
    cached_details = _dict(details.get("cached_tokens_details"))
    itemised = 0
    for modality in ("TEXT", "AUDIO", "IMAGE"):
        field = f"{modality.lower()}_tokens"
        cached = _amount(cached_details.get(field))
        total = max(_amount(details.get(field)), cached)
        itemised += total
        _add(counts["cached"], modality, cached)
        _add(counts["input"], modality, total - cached)
    _add(counts, "unclassified_input", _amount(_amount(usage.get("input_tokens")) - itemised))

    details = _dict(usage.get("output_token_details"))
    for modality in ("TEXT", "AUDIO"):
        _add(counts["output"], modality, _amount(details.get(f"{modality.lower()}_tokens")))
    rest = _amount(usage.get("output_tokens")) - sum(counts["output"].values())
    _add(counts, "thoughts", _amount(rest))
    return counts


def nova_counts(usage: Any) -> dict[str, Any]:
    counts = _empty_counts()
    for section in ("input", "output"):
        part = _dict(_dict(usage).get(section))
        _add(counts[section], "AUDIO", _amount(part.get("speechTokens")))
        _add(counts[section], "TEXT", _amount(part.get("textTokens")))
    return counts
