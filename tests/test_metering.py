import json
import unittest
from datetime import date

from backend.metering import (
    Meter,
    estimate,
    gemini_counts,
    nova_counts,
    openai_counts,
)

DAY = "2026-12-04"
GEMINI = "gemini/gemini-4-live"
OPENAI = "openai/gpt-realtime-2.1"
GROK = "grok/grok-voice-3.0"
EMPTY = {"input": {}, "output": {}, "cached": {}}


def tokens(**parts):
    return {"tokens": {**EMPTY, **parts}}


class Counting(unittest.TestCase):
    def test_opens_both_forms(self):
        flat = {DAY: 1.5, "2026-12-05": 0, "short": 2, "2026-12-06": True, "2026-12-07": "3"}
        meter = Meter(flat)
        self.assertEqual(meter.data["version"], 2)
        self.assertEqual(sorted(meter.data["days"]), [DAY, "2026-12-05"])
        self.assertEqual(meter.data["days"][DAY]["legacy"]["minutes"], 1.5)
        saved = json.loads(json.dumps(meter.data))
        self.assertEqual(Meter(saved).data, saved)

    def test_anything_else_is_empty(self):
        for raw in (None, [], "x", 3, {"version": 2}, {"version": 2, "days": []}, {"version": 3, "days": {}}):
            self.assertEqual(Meter(raw).data, {"version": 2, "days": {}})

    def test_damaged_entries_do_no_harm(self):
        meter = Meter({"version": 2, "days": {DAY: {"m": {"minutes": "x", "tokens": 3}, "n": 4}, "d": 1}})
        meter.minutes(DAY, "m", 1)
        meter.tokens(DAY, "m", {"input": {"TEXT": 2}})
        self.assertEqual(meter.minutes_on(DAY), 1)
        meter.summary(date(2026, 12, 4))

    def test_minutes_and_sessions(self):
        meter = Meter()
        for amount in (1.23456, 1, -5, True, "2", float("nan")):
            meter.minutes(DAY, GROK, amount)
        meter.minutes(DAY, GEMINI, 0.5)
        meter.session(DAY, GROK)
        meter.session(DAY, GROK)
        self.assertEqual(meter.data["days"][DAY][GROK], {"minutes": 2.2346, "sessions": 2, "turns": 0})
        self.assertEqual(meter.minutes_on(DAY), 2.7346)
        self.assertEqual(meter.minutes_on("2026-01-01"), 0)

    def test_tokens(self):
        meter = Meter()
        meter.tokens(DAY, GEMINI, {"input": {"AUDIO": 5, "TEXT": -1, "IMAGE": True, "VIDEO": "4"}, "thoughts": 2})
        meter.tokens(DAY, GEMINI, {"input": {"AUDIO": 1}, "output": {"TEXT": 0}, "thoughts": 3})
        meter.tokens(DAY, GEMINI, {})
        entry = meter.data["days"][DAY][GEMINI]
        self.assertEqual(entry["turns"], 3)
        self.assertEqual(
            entry["tokens"],
            {**EMPTY, "input": {"AUDIO": 6}, "thoughts": 5, "unclassified_input": 0, "tool_use_prompt": 0},
        )

    def test_reported(self):
        meter = Meter()
        report = {"a": {"b": 1.23456, "c": -1, "d": True}, "e": "x", "f" * 70: 2}
        meter.reported(DAY, "nova/x", report)
        meter.reported(DAY, "nova/x", {"a": {"b": 1}})
        self.assertEqual(meter.data["days"][DAY]["nova/x"]["reported"], {"a.b": 2.2346, "f" * 60: 2})


class Reports(unittest.TestCase):
    def test_wrong_types(self):
        for read in (gemini_counts, openai_counts, nova_counts):
            for usage in (None, [], {"input": 3}, {"promptTokensDetails": 3}, {"input_token_details": "x"}):
                self.assertEqual(read(usage), EMPTY)

    def test_gemini(self):
        usage = {
            "promptTokenCount": 20,
            "promptTokensDetails": [
                {"modality": "AUDIO", "tokenCount": 5},
                {"modality": "audio", "tokenCount": 5},
                {"modality": "H" * 30, "tokenCount": 3},
                None,
                {"modality": "TEXT", "tokenCount": True},
            ],
            "responseTokensDetails": [{"modality": "DOCUMENT", "tokenCount": 4}],
            "cacheTokensDetails": [{"modality": "TEXT", "tokenCount": 1}],
            "thoughtsTokenCount": 6,
            "toolUsePromptTokenCount": 8,
        }
        self.assertEqual(
            gemini_counts(usage),
            {
                "input": {"AUDIO": 10, "OTHER:" + "H" * 20: 3},
                "output": {"DOCUMENT": 4},
                "cached": {"TEXT": 1},
                "thoughts": 6,
                "tool_use_prompt": 8,
                "unclassified_input": 7,
            },
        )

    def test_openai(self):
        usage = {
            "input_tokens": 110,
            "output_tokens": 33,
            "input_token_details": {
                "text_tokens": 60,
                "audio_tokens": 40,
                "cached_tokens_details": {"text_tokens": 50, "audio_tokens": 40},
            },
            "output_token_details": {"text_tokens": 10, "audio_tokens": 20},
        }
        self.assertEqual(
            openai_counts(usage),
            {
                "input": {"TEXT": 10},
                "cached": {"TEXT": 50, "AUDIO": 40},
                "output": {"TEXT": 10, "AUDIO": 20},
                "unclassified_input": 10,
                "thoughts": 3,
            },
        )

    def test_nova(self):
        usage = {"input": {"speechTokens": 1, "textTokens": 2}, "output": {"speechTokens": 3}}
        self.assertEqual(nova_counts(usage), {"input": {"AUDIO": 1, "TEXT": 2}, "output": {"AUDIO": 3}, "cached": {}})


class Prices(unittest.TestCase):
    def test_listed_prices(self):
        million = 1_000_000
        cases = [
            (GEMINI, "input", {"TEXT": 0.75, "AUDIO": 3, "IMAGE": 1, "VIDEO": 1}),
            (GEMINI, "output", {"TEXT": 4.5, "AUDIO": 12}),
            (OPENAI, "input", {"TEXT": 4, "AUDIO": 32, "IMAGE": 5}),
            (OPENAI, "cached", {"TEXT": 0.4, "AUDIO": 0.4, "IMAGE": 0.5}),
            (OPENAI, "output", {"TEXT": 24, "AUDIO": 64}),
            ("gemini/gemini-3.5-flash-lite", "input", {"TEXT": 0.3}),
            ("gemini/gemini-3.5-flash-lite", "output", {"TEXT": 2.5}),
            ("anthropic/claude-haiku-5-5", "input", {"TEXT": 0.1}),
            ("anthropic/claude-haiku-5-5", "output", {"TEXT": 0.5}),
            ("grok/grok-4.20-0309-non-reasoning", "input", {"TEXT": 1.25}),
            ("grok/grok-4.20-0309-non-reasoning", "output", {"TEXT": 2.5}),
        ]
        for model, section, prices in cases:
            for modality, price in prices.items():
                with self.subTest(model=model, section=section, modality=modality):
                    self.assertEqual(
                        estimate(model, tokens(**{section: {modality: million}})),
                        {"usd": price, "unknown": [], "basis": "tokens"},
                    )

    def test_minutes(self):
        self.assertEqual(estimate(GROK, {"minutes": 2.5}), {"usd": 0.2, "unknown": [], "basis": "minutes"})
        self.assertEqual(estimate(GROK, {})["usd"], 0)

    def test_thoughts_are_text_output(self):
        self.assertEqual(estimate(GEMINI, tokens(thoughts=1_000_000))["usd"], 4.5)

    def test_unpriced_parts_are_named(self):
        counts = tokens(
            input={"TEXT": 1_000_000, "DOCUMENT": 1},
            output={"OTHER:X": 1},
            cached={"TEXT": 1, "AUDIO": 1},
            unclassified_input=1,
            tool_use_prompt=1,
        )
        result = estimate(GEMINI, counts)
        self.assertEqual(result["usd"], 0.75)
        self.assertEqual(
            result["unknown"],
            ["input DOCUMENT", "output OTHER:X", "cached input", "unclassified input", "tool use prompt"],
        )
        self.assertEqual(
            estimate(OPENAI, tokens(input={"VIDEO": 1})), {"usd": None, "unknown": ["input VIDEO"], "basis": "tokens"}
        )

    def test_unknown_model(self):
        self.assertEqual(
            estimate("nova/x", {"minutes": 1}), {"usd": None, "unknown": ["model nova/x"], "basis": "unknown"}
        )
        self.assertEqual(estimate("nova/x", {})["unknown"], [])


class Summary(unittest.TestCase):
    def test_periods(self):
        meter = Meter({"2026-11-30": 4})
        for day in ("2025-12-04", "2026-12-01", DAY):
            meter.minutes(day, GROK, 1)
            meter.session(day, GROK)
        meter.tokens("2026-12-01", GEMINI, {"input": {"AUDIO": 1_000_000}})
        meter.reported("2026-12-01", GEMINI, {"a": 1})
        models = meter.summary(date(2026, 12, 4))["models"]
        self.assertEqual([models[GROK][p]["minutes"] for p in ("today", "month", "total")], [1, 2, 3])
        self.assertEqual(models[GROK]["total"]["cost"]["usd"], 0.24)
        self.assertNotIn("tokens", models[GROK]["total"])
        self.assertEqual(list(models[GEMINI]["today"]), ["cost"])
        self.assertEqual(models[GEMINI]["month"]["cost"]["usd"], 3)
        self.assertEqual(models[GEMINI]["month"]["reported"], {"a": 1})
        cost = models["legacy"]["total"]["cost"]
        self.assertEqual((cost["usd"], cost["basis"], len(cost["unknown"])), (None, "unknown", 1))

    def test_reading_changes_nothing(self):
        meter = Meter()
        meter.tokens(DAY, GEMINI, {"input": {"TEXT": 1}})
        before = json.dumps(meter.data)
        meter.summary(date(2026, 12, 4))
        self.assertEqual(json.dumps(meter.data), before)

    def test_price_age_and_links(self):
        self.assertFalse(Meter().summary(date(2027, 2, 2))["pricesStale"])
        summary = Meter().summary(date(2027, 2, 3))
        self.assertTrue(summary["pricesStale"])
        self.assertEqual((summary["pricesChecked"], summary["staleAfterDays"]), (DAY, 60))
        self.assertEqual(set(summary["sources"]), {"gemini", "grok", "openai", "anthropic"})
        self.assertEqual(set(summary["vendorUsagePages"]), set(summary["sources"]))
        self.assertIn(DAY, summary["tooltip"])
