"""The voice vendors. An adapter is imported only when it is used."""

from __future__ import annotations

from .link import Link, Setup, usage_key


def make_link(name: str, setup: Setup) -> Link:
    match name:
        case "nova":
            from .nova import NovaLink
            return NovaLink(setup)
        case "gemini":
            from .gemini import GeminiLink
            return GeminiLink(setup)
        case "grok":
            from .grok import GrokLink
            return GrokLink(setup)
        case "openai":
            from .openai import OpenAILink
            return OpenAILink(setup)
    raise ValueError(f"unknown voice provider: {name!r}")


def model_key(name: str) -> str:
    match name:
        case "nova":
            from .nova import MODEL
        case "gemini":
            from .gemini import MODEL
        case "grok":
            from .grok import MODEL
        case "openai":
            from .openai import MODEL
        case _:
            return ""
    return usage_key(name, MODEL)
