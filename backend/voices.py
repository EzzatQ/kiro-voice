"""Which voice a Bot or a session speaks with when the owner is put through to it.

The owner can choose one for each. Without a choice everybody gets another voice than Kiro Voice itself, Bots before sessions, and keeps it
from call to call: it follows from the key, not from the order in which they are asked.
"""

from __future__ import annotations

import zlib
from collections.abc import Iterable, Mapping

from .catalog import VOICES

USUAL = {"nova": "tiffany", "gemini": "Kore", "grok": "eve", "openai": "marin"}     # when the owner chose none
# Amazon has two voices that speak every language it knows. Each of the others belongs to one.
_NOVA_EVERY = ("tiffany", "matthew")
_NOVA_OF = {"en": ("amy", "olivia", "kiara", "arjun"), "hi": ("kiara", "arjun"), "fr": ("ambre", "florian"), "it": ("beatrice", "lorenzo"),
            "de": ("tina", "lennart"), "es": ("lupe", "carlos"), "pt": ("carolina", "leo")}


def fitting(provider: str, languages: Iterable[str]) -> tuple[str, ...]:
    """The voices that can speak all of these languages."""
    if provider != "nova":
        return VOICES.get(provider, ())
    spoken = {tag.split("-")[0].lower() for tag in languages}
    return _NOVA_EVERY + tuple(v for v in VOICES["nova"] if v not in _NOVA_EVERY and all(v in _NOVA_OF.get(s, ()) for s in spoken))


def automatic(provider: str, languages: Iterable[str], own: str, bots: Iterable[str], chosen: Mapping[str, str], key: str) -> str:
    """The voice of *key* when the owner chose none for it. *bots*: the keys of all Bots. "" when the service has no other voice."""
    own = own or USUAL.get(provider, "")
    pool = [v for v in fitting(provider, languages) if v != own]
    if not pool:
        return ""
    taken = {chosen[k] for k in chosen}
    for one in [*sorted(set(bots) - set(chosen)), key]:
        free = [v for v in pool if v not in taken] or pool
        voice = next(v for v in _from(pool, one) if v in free)
        if one == key:
            return voice
        taken.add(voice)
    return ""


def _from(pool: list[str], key: str) -> list[str]:
    start = zlib.crc32(key.encode()) % len(pool)
    return pool[start:] + pool[:start]


def voice_of(config: Mapping, provider: str, bots: Iterable[str], key: str) -> str:
    """For the voice service: the voice of whoever has *key*, "" being Kiro Voice itself."""
    own = config["voiceName"].get(provider, "")
    if not key or not config["ownVoices"]:
        return own
    chosen = config["lineVoices"].get(provider, {})
    return chosen.get(key) or automatic(provider, [config["language"], *config["transcriptionLanguages"]], own, bots, chosen, key) or own
