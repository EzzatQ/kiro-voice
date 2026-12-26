"""The voices and languages each vendor documents."""

from __future__ import annotations

# Nova: docs.aws.amazon.com/nova/latest/nova2-userguide/sonic-language-support.html
# Gemini: aistudio.google.com/docs/speech-generation#voices
# Grok: docs.grok.com/developers/model-capabilities/audio/text-to-speech#voices
# OpenAI: developers.openai.com/api/docs/guides/realtime-conversations
VOICES: dict[str, tuple[str, ...]] = {
    "nova": (
        "tiffany", "matthew", "amy", "olivia", "kiara", "arjun", "ambre", "florian",
        "beatrice", "lorenzo", "tina", "lennart", "lupe", "carlos", "carolina", "leo",
    ),
    "gemini": (
        "Zephyr", "Puck", "Charon", "Kore", "Fenrir", "Leda", "Orus", "Aoede", "Callirrhoe",
        "Autonoe", "Enceladus", "Iapetus", "Umbriel", "Algieba", "Despina", "Erinome",
        "Algenib", "Rasalgethi", "Laomedeia", "Achernar", "Alnilam", "Schedar", "Gacrux",
        "Pulcherrima", "Achird", "Zubenelgenubi", "Vindemiatrix", "Sadachbia", "Sadaltager",
        "Sulafat",
    ),
    "grok": (
        "ara", "eve", "leo", "rex", "sal",
    ),
    "openai": (
        "alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse", "marin",
        "cedar",
    ),
}

# Nova: same page as its voices. Gemini: aistudio.google.com/docs/live-api/capabilities#supported-languages
# Grok: docs.grok.com/docs/guides/voice/agent#supported-languages
# OpenAI publishes no language list; these are widely spoken languages chosen for this app.
LANGUAGES: dict[str, tuple[str, ...]] = {
    "nova": (
        "en-US", "en-GB", "en-IN", "en-AU", "fr", "it", "de", "es", "pt", "hi",
    ),
    "gemini": (
        "af", "ak", "sq", "am", "ar", "hy", "as", "az", "eu", "be", "bn", "bs", "bg", "my",
        "ca", "ceb", "zh-Hans", "zh-Hant", "hr", "cs", "da", "nl", "en", "en-US", "en-GB",
        "en-AU", "en-IN", "en-NG", "en-SG", "et", "fo", "fil", "fi", "fr", "gl", "ka", "de",
        "el", "gu", "ha", "he", "hi", "hu", "is", "id", "ga", "it", "ja", "kn", "kk", "km",
        "rw", "ko", "ku", "ky", "lo", "lv", "lt", "mk", "ms", "ml", "mt", "mi", "mr", "mn",
        "ne", "no", "nb", "or", "om", "ps", "fa", "pl", "pt-BR", "pt-PT", "pa", "qu", "ro",
        "rm", "ru", "sr", "sd", "si", "sk", "sl", "so", "st", "es", "sw", "sv", "tg", "ta",
        "te", "th", "tn", "tr", "tk", "uk", "ur", "uz", "vi", "cy", "fy", "wo", "yo", "zu",
    ),
    "grok": (
        "en", "ar-EG", "ar-SA", "ar-AE", "bn", "zh", "fr", "de", "hi", "id", "it", "ja",
        "ko", "pt-BR", "pt-PT", "ru", "es-MX", "es-ES", "tr", "vi",
    ),
    "openai": (
        "en", "pl", "de", "fr", "es", "it", "pt", "nl", "sv", "no", "da", "fi", "cs", "sk",
        "uk", "ru", "tr", "ar", "he", "hi", "ja", "ko", "zh", "id", "vi", "th", "el", "hu",
        "ro", "bg",
    ),
}


def voice_name(provider: str, name: str) -> str | None:
    """The documented spelling of a voice, "" for the vendor's default, None if not listed."""
    voices = VOICES.get(provider)
    if voices is None or not isinstance(name, str):
        return None
    if not name:
        return ""
    return next((voice for voice in voices if voice.lower() == name.lower()), None)
