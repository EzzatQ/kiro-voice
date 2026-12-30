"""Settings, API keys and use counts, kept in private files of this app's data folder."""

from __future__ import annotations

import copy
import json
import math
import os
import re
import stat
import tempfile
import threading
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from . import aws
from .catalog import voice_name
from .metering import Meter

APP_NAME = "kiro-voice"
KEY_NAMES = ("gemini", "grok", "openai", "anthropic")
VOICE_PROVIDERS = ("nova", "gemini", "grok", "openai")
_KEY = re.compile(r"[A-Za-z0-9_\-.]{16,400}")
_SHOWABLE_NAME = re.compile(r"[A-Za-z]{1,40}")


class SettingsError(ValueError):
    """A message that is safe to show: it names the setting and never repeats what was given for a key."""


def data_dir() -> Path:
    if own := os.environ.get("KIRO_VOICE_DATA_DIR"):
        return Path(own).expanduser()
    home = os.environ.get("KIROCREW_HOME") or "~/.kiro/crew"
    return Path(home).expanduser() / "apps" / APP_NAME / "data"


def write_private(path: Path, text: str) -> None:
    """Replace *path* in one step with a file only its owner can read."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Same folder: a crash must not leave a key outside `secrets`.
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            os.chmod(name, 0o600)
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


# A check returns the value to keep, or raises ValueError with the end of the sentence "<setting> ...".
Check = Callable[[Any], Any]


def _one_of(*allowed: str) -> Check:
    def check(value: Any) -> str:
        if not isinstance(value, str) or value not in allowed:
            raise ValueError(f"must be one of: {', '.join(allowed)}")
        return value
    return check


def _text(pattern: str | re.Pattern[str], hint: str, *, optional: bool = True) -> Check:
    compiled = re.compile(pattern)

    def check(value: Any) -> str:
        if isinstance(value, str) and ((optional and not value) or compiled.fullmatch(value)):
            return value
        raise ValueError(hint)
    return check


def _yes_no(value: Any) -> bool:
    if type(value) is not bool:
        raise ValueError("must be true or false")
    return value


def _whole(low: int, high: int) -> Check:
    def check(value: Any) -> int:
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"must be a whole number from {low} to {high}")
        return value
    return check


_language = _text(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,2}", "must be a language tag such as en-US", optional=False)


def _languages(value: Any) -> list[str]:
    if not isinstance(value, list):
        raise ValueError("must be a list of language tags")
    tags = list(dict.fromkeys(_language(tag) for tag in value))
    if len(tags) > 4:
        raise ValueError("can hold at most 4 languages")
    return tags


MOST_LINE_VOICES = 300


def _voices(value: Any) -> dict[str, str]:
    if not isinstance(value, dict) or not set(value) <= set(VOICE_PROVIDERS):
        raise ValueError(f"must give a voice for: {', '.join(VOICE_PROVIDERS)}")
    voices = dict.fromkeys(VOICE_PROVIDERS, "")
    for provider, name in value.items():
        found = voice_name(provider, name) if isinstance(name, str) else None
        if found is None:
            raise ValueError(f"has a voice that {provider} does not offer")
        voices[provider] = found
    return voices


def _line_voices(value: Any) -> dict[str, dict[str, str]]:
    """For each voice service: the voices that the owner chose for Bots and sessions, by key."""
    if not isinstance(value, dict) or not set(value) <= set(VOICE_PROVIDERS):
        raise ValueError(f"must give voices for: {', '.join(VOICE_PROVIDERS)}")
    out: dict[str, dict[str, str]] = {provider: {} for provider in VOICE_PROVIDERS}
    for provider, chosen in value.items():
        if not isinstance(chosen, dict) or len(chosen) > MOST_LINE_VOICES:
            raise ValueError(f"can hold at most {MOST_LINE_VOICES} voices for each service")
        for key, name in chosen.items():
            found = voice_name(provider, name) if isinstance(name, str) else None
            if found is None or not isinstance(key, str) or not 0 < len(key) <= 200 or not key.isprintable():
                raise ValueError(f"has a voice that {provider} does not offer")
            if found:
                out[provider][key] = found
    return out


_SETTINGS: dict[str, tuple[Any, Check]] = {
    "provider": ("nova", _one_of("nova", "gemini", "grok", "openai", "test")),
    "awsProfile": ("", _text(aws.PROFILE_RE, "is not a valid profile name")),
    "awsRegion": ("us-east-1", _one_of(*aws.REGIONS)),
    "awsAccount": ("", _text(r"[0-9]{12}", "must be a 12-digit account number")),
    "patience": ("patient", _one_of("patient", "balanced", "quick")),
    "workAgent": ("", _text(r"[A-Za-z0-9._\-]{1,120}", "is not a valid agent name")),
    "geminiTier": ("free", _one_of("free", "paid")),
    "language": ("en-US", _language),
    "transcriptionLanguages": ([], _languages),
    "followSpokenLanguage": (True, _yes_no),
    "soundCues": (True, _yes_no),
    "heldTick": (True, _yes_no),
    "greeting": (True, _yes_no),
    "improvePrompts": (True, _yes_no),
    "confirmBeforeSending": (False, _yes_no),
    "onlyMyVoice": (False, _yes_no),
    "voiceMatch": (46, _whole(20, 70)),       # how alike, of 100, a sentence must be to the owner's voice
    "voiceShort": (35, _whole(20, 70)),       # and a short word soon after one
    "allowOtherSessions": (False, _yes_no),
    "audioOutput": ("headset", _one_of("headset", "speakers", "speakers-only")),
    "voice": ("", _text(r"[A-Za-z0-9_\-]{1,64}", "is not a valid voice name")),
    "voiceName": (dict.fromkeys(VOICE_PROVIDERS, ""), _voices),
    "ownVoices": (True, _yes_no),       # each Bot and session that the owner is put through to has its own
    "lineVoices": ({provider: {} for provider in VOICE_PROVIDERS}, _line_voices),
    "outputDeviceId": ("", _text(r"[A-Za-z0-9+/=_.\-]{1,256}", "is not a valid device id")),
    "idleMinutes": (3, _whole(1, 30)),
    "dailyCapMinutes": (60, _whole(1, 600)),
    "debugMode": (False, _yes_no),
    "debugDays": (0, _whole(0, 365)),       # debug logs are deleted after this many days; 0: never
}


def _checked(name: str, value: Any) -> Any:
    try:
        return _SETTINGS[name][1](value)
    except ValueError as exc:
        raise SettingsError(f"{name} {exc}") from None


def _read_object(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


class Settings:
    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root) if root is not None else data_dir()
        self._lock = threading.RLock()
        self._config_file = self.root / "config.json"
        self._usage_file = self.root / "usage.json"
        self._keys_file = self.root / "secrets" / "keys.json"

    # Settings

    def get_config(self) -> dict[str, Any]:
        with self._lock:
            saved = _read_object(self._config_file)
        config = {name: copy.deepcopy(default) for name, (default, _) in _SETTINGS.items()}
        refused = set()
        for name in config.keys() & saved.keys():
            try:
                config[name] = _checked(name, saved[name])
            except SettingsError:
                refused.add(name)
        if "voiceName" not in saved and config["voice"]:
            config["voiceName"] = {p: voice_name(p, config["voice"]) or "" for p in VOICE_PROVIDERS}
        # The confirmation was for one exact profile and region; without them it confirms nothing.
        if not config["awsProfile"] or refused & {"awsProfile", "awsRegion"}:
            config["awsAccount"] = ""
        return config

    def update_config(self, patch: Any) -> dict[str, Any]:
        if not isinstance(patch, dict):
            raise SettingsError("Settings must be sent as an object")
        for name in patch:
            if name == "awsAccount":
                raise SettingsError("awsAccount can only be set by confirming the AWS account")
            if name not in _SETTINGS:
                shown = name if isinstance(name, str) and _SHOWABLE_NAME.fullmatch(name) else "(name not shown)"
                raise SettingsError(f"Unknown setting: {shown}")
        checked = {name: _checked(name, value) for name, value in patch.items()}
        with self._lock:
            config = self.get_config()
            if any(name in checked and checked[name] != config[name] for name in ("awsProfile", "awsRegion")):
                config["awsAccount"] = ""
            config.update(checked)
            self._save_config(config)
            return config

    def confirm_aws(self, profile: str, region: str, account: str) -> dict[str, Any]:
        """The owner agreed that Nova is billed to exactly this account."""
        confirmed = {name: _checked(name, value) for name, value in
                     (("awsProfile", profile), ("awsRegion", region), ("awsAccount", account))}
        for name, value in confirmed.items():
            if not value:
                raise SettingsError(f"{name} must not be empty")
        with self._lock:
            config = self.get_config() | confirmed
            self._save_config(config)
            return config

    def ready(self, provider: str) -> bool:
        if provider == "nova":
            return bool(self.get_config()["awsAccount"])
        return self.get_key(provider) is not None

    def _save_config(self, config: dict[str, Any]) -> None:
        write_private(self._config_file, json.dumps(config, indent=2) + "\n")

    # Keys

    def set_key(self, name: str, key: str) -> None:
        self._check_key_name(name)
        key = key.strip() if isinstance(key, str) else ""
        if not _KEY.fullmatch(key):
            raise SettingsError(f"The {name} key must be 16 to 400 letters, digits, dots, dashes or underscores")
        with self._lock:
            self._save_keys(self.all_keys() | {name: key})

    def delete_key(self, name: str) -> None:
        self._check_key_name(name)
        with self._lock:
            keys = self.all_keys()
            if keys.pop(name, None) is not None:
                self._save_keys(keys)

    def get_key(self, name: str) -> str | None:
        """For the backend only; a page may see `public_view` and nothing else."""
        return self.all_keys().get(name)

    def all_keys(self) -> dict[str, str]:
        """For the log scrubber only."""
        with self._lock:
            saved = _read_object(self._keys_file)
        return {name: key for name in KEY_NAMES
                if isinstance(key := saved.get(name), str) and _KEY.fullmatch(key)}

    def public_view(self) -> dict[str, dict[str, Any]]:
        keys = self.all_keys()
        return {name: {"set": name in keys, "last4": keys.get(name, "")[-4:]} for name in KEY_NAMES}

    def keys_file_mode(self) -> int | None:
        try:
            return stat.S_IMODE(self._keys_file.stat().st_mode)
        except OSError:
            return None

    @staticmethod
    def _check_key_name(name: Any) -> None:
        # Not repeated: a key given in the wrong place would end up in the message.
        if name not in KEY_NAMES:
            raise SettingsError(f"Unknown key name; use one of: {', '.join(KEY_NAMES)}")

    def _save_keys(self, keys: dict[str, str]) -> None:
        folder = self._keys_file.parent
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder.chmod(0o700)
        write_private(self._keys_file, json.dumps(keys))

    # Counts

    def record(self, change: Callable[[Meter, str], object]) -> None:
        with self._lock:
            meter = self.meter()
            change(meter, _today())
            write_private(self._usage_file, json.dumps(meter.data, separators=(",", ":")))

    def meter(self) -> Meter:
        with self._lock:
            return Meter(_read_object(self._usage_file))

    def minutes_today(self) -> float:
        return self.meter().minutes_on(_today())

    def add_seconds(self, seconds: float, model: str = "legacy") -> None:
        if math.isfinite(seconds) and seconds > 0:
            self.record(lambda meter, day: meter.minutes(day, model, seconds / 60))


def _today() -> str:
    return date.today().isoformat()
