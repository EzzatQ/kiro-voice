import asyncio
import unittest

from backend.tidy import tidy

SPOKEN = "um so please fix the the login test"
BETTER = "Fix the login test."


def gemini(text, **extra):
    return {"candidates": [{"content": {"parts": [{"text": text}]}, **extra}]}


class Http:
    def __init__(self, status=200, data=None, error=None):
        self.status, self.data, self.error, self.calls = status, data, error, []

    async def __call__(self, *call):
        self.calls.append(call)
        if self.error:
            raise self.error
        return self.status, self.data


class Tidy(unittest.IsolatedAsyncioTestCase):
    async def run_with(self, http, provider="gemini", text=SPOKEN, **options):
        return await tidy(provider, "the-key", text, "en", http=http, **options)

    async def test_gemini(self):
        data = {
            "candidates": [
                {"content": {"parts": [{"text": "hm", "thought": True}, {"text": "Fix the "}, {"text": "login test."}]}},
                {"content": {"parts": [{"text": "other"}]}},
            ],
            "usageMetadata": {
                "promptTokenCount": 9,
                "promptTokensDetails": [{"modality": "TEXT", "tokenCount": 9}],
                "candidatesTokenCount": 4,
            },
        }
        http, times = Http(data=data), iter((1.0, 1.25))
        result = await self.run_with(http, clock=lambda: next(times))
        self.assertEqual((result.text, result.rewritten, result.reason), (BETTER, True, ""))
        self.assertEqual(result.latency_ms, 250)
        self.assertEqual(result.usage_key, "gemini/gemini-3.5-flash-lite")
        self.assertEqual(result.counts, {"input": {"TEXT": 9}, "output": {"TEXT": 4}, "cached": {}})
        method, url, headers, body, timeout = http.calls[0]
        self.assertEqual((method, timeout), ("POST", 2.5))
        self.assertTrue(url.endswith("/v1beta/models/gemini-3.5-flash-lite:generateContent"))
        self.assertEqual(headers, {"x-goog-api-key": "the-key"})
        self.assertEqual(body["generationConfig"], {"temperature": 0, "maxOutputTokens": 512})
        self.assertEqual(body["contents"][0]["parts"], [{"text": SPOKEN}])

    async def test_grok(self):
        data = {
            "choices": [{"message": {"content": BETTER}}],
            "usage": {"prompt_tokens": 9, "completion_tokens": 4},
        }
        http = Http(data=data)
        result = await self.run_with(http, "grok")
        self.assertEqual((result.text, result.usage_key), (BETTER, "grok/grok-4.20-0309-non-reasoning"))
        self.assertEqual(result.counts, {"input": {"TEXT": 9}, "output": {"TEXT": 4}, "cached": {}})
        _, url, headers, body, _ = http.calls[0]
        self.assertEqual(url, "https://api.x.ai/v1/chat/completions")
        self.assertEqual(headers, {"Authorization": "Bearer the-key"})
        self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
        self.assertEqual((body["temperature"], body["max_tokens"]), (0, 512))

    async def test_openai_voice_uses_anthropic(self):
        data = {
            "content": [{"type": "text", "text": "Fix the "}, {"type": "x"}, {"type": "text", "text": "login test."}],
            "usage": {"input_tokens": 9, "output_tokens": 4},
        }
        http = Http(data=data)
        result = await self.run_with(http, "openai")
        self.assertEqual((result.text, result.usage_key), (BETTER, "anthropic/claude-haiku-5-5"))
        _, url, headers, body, _ = http.calls[0]
        self.assertEqual(url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(headers, {"x-api-key": "the-key", "anthropic-version": "2026-10-21"})
        self.assertEqual(body["max_tokens"], 512)
        self.assertEqual(body["messages"], [{"role": "user", "content": SPOKEN}])

    async def test_no_request_without_provider_key_or_words(self):
        http = Http()
        for provider, key, text, reason in (
            ("nova", "k", "hi", "provider"),
            ("gemini", "", "hi", "no_key"),
            ("grok", "", "hi", "no_key"),
            ("openai", "", "hi", "no_anthropic_key"),
            ("grok", "k", "  ", "empty"),
        ):
            result = await tidy(provider, key, text, "en", http=http)
            self.assertEqual((result.text, result.rewritten, result.reason), (text, False, reason))
        self.assertEqual(http.calls, [])

    async def test_failures_keep_the_words(self):
        long_name = type("E" * 60, (Exception,), {})
        for http, reason in (
            (Http(error=TimeoutError()), "timeout"),
            (Http(error=ConnectionError("the-key")), "error:ConnectionError"),
            (Http(error=long_name()), ("error:" + "E" * 60)[:40]),
            (Http(429, {"error": 1}), "http_429"),
            (Http(302), "http_302"),
            (Http(data=None), "bad_response"),
            (Http(data=[]), "bad_response"),
            (Http(data={"candidates": [{"content": {"parts": "x"}}]}), "bad_response"),
            (Http(data=gemini(' "" ')), "empty"),
            (Http(data=gemini("Fix the", finishReason="MAX_TOKENS")), "too_long"),
        ):
            with self.subTest(reason=reason):
                result = await self.run_with(http)
                self.assertEqual((result.text, result.rewritten, result.reason), (SPOKEN, False, reason))
                self.assertEqual((result.usage_key, result.counts), ("", {}))

    async def test_length_limit(self):
        self.assertTrue((await self.run_with(Http(data=gemini("x" * 20)), text="abcde")).rewritten)
        self.assertEqual((await self.run_with(Http(data=gemini("x" * 21)), text="abcde")).reason, "too_long")

    async def test_use_is_counted_when_the_answer_is_refused(self):
        data = {**gemini(""), "usageMetadata": {"promptTokenCount": 7}}
        result = await self.run_with(Http(data=data))
        self.assertEqual((result.reason, result.counts["unclassified_input"]), ("empty", 7))
        self.assertTrue(result.usage_key)

    async def test_slow_transport(self):
        async def http(*_):
            await asyncio.Event().wait()

        self.assertEqual((await self.run_with(http, timeout=0.01)).reason, "timeout")

    async def test_cancellation_is_passed_on(self):
        with self.assertRaises(asyncio.CancelledError):
            await self.run_with(Http(error=asyncio.CancelledError()))

    async def test_answer_is_cleaned(self):
        for answer, expected in (
            (f"  {BETTER}\n", BETTER),
            (f"```\n{BETTER}\n```", BETTER),
            (f"```text\n{BETTER}\n```", BETTER),
            (f'"{BETTER}"', BETTER),
            (f"\u201c{BETTER}\u201d", BETTER),
            (f"`{BETTER}`", BETTER),
            (f"Prompt: '{BETTER}'", BETTER),
            (f'"prompt: {BETTER}"', BETTER),
            ("'Don't stop.'", "Don't stop."),
            ("Fix\u200b it\u202e", "Fix it"),
            ('"a" and "b"', '"a" and "b"'),
            ("`a` calls `b`", "`a` calls `b`"),
            ("Prompt the user", "Prompt the user"),
        ):
            with self.subTest(answer=answer):
                self.assertEqual((await self.run_with(Http(data=gemini(answer)))).text, expected)
