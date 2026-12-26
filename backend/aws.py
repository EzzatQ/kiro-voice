"""AWS access through a named profile from the person's own AWS files.

The app stores a profile NAME, a region and the account number the person confirmed. It never stores, logs or returns a
credential: botocore resolves the profile (static keys, SSO, credential_process, assume-role) each time a Nova connection
opens, so short-lived credentials are fresh at every renewal.

Every function here blocks; call it through ``asyncio.to_thread``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Regions on the Nova 2.5 Sonic model card, read 2026-12-19.
REGIONS = ("us-east-1", "us-west-2", "eu-north-1", "ap-northeast-1")
PROFILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+@=\-/ ]{0,127}$")


class AwsError(Exception):
    """A message that is safe to show: never a key, a token or a raw SDK response. *code* tells the page which way out to offer."""

    def __init__(self, message: str, code: str = "aws") -> None:
        super().__init__(message)
        self.code = code


_NO_NOVA = re.compile(r"AccessDenied|not authorized|don't have access|do not have access|model access|ResourceNotFound", re.I)
_SIGNED_OUT = re.compile(r"ExpiredToken|token.{0,30}expired|expired.{0,30}token|UnrecognizedClient|InvalidSignature|sign-in for .* has expired|credentials for .* have expired", re.I)
_OFFLINE = re.compile(r"Could not reach|EndpointConnection|ConnectTimeout|TimeoutError|gaierror|AWS_IO|network", re.I)


def trouble(text: str) -> str:
    """Which of the known problems an error text is about: "aws_signin", "no_nova", "offline" or ""."""
    for code, pattern in (("aws_signin", _SIGNED_OUT), ("no_nova", _NO_NOVA), ("offline", _OFFLINE)):
        if pattern.search(text):
            return code
    return ""


@dataclass
class Credentials:
    access_key: str = field(repr=False)
    secret_key: str = field(repr=False)
    token: str | None = field(default=None, repr=False)


def _friendly(exc: Exception, profile: str) -> AwsError:
    name = type(exc).__name__
    if name == "ProfileNotFound":
        return AwsError(f"AWS profile '{profile}' was not found on this machine")
    if name in ("UnauthorizedSSOTokenError", "SSOTokenLoadError", "TokenRetrievalError"):
        return AwsError(f"The AWS sign-in for '{profile}' has expired. Run: aws sso login --profile {profile}", "aws_signin")
    if name in ("NoCredentialsError", "PartialCredentialsError", "CredentialRetrievalError"):
        return AwsError(f"AWS profile '{profile}' has no usable credentials ({name})", "aws_signin")
    if name in ("EndpointConnectionError", "ConnectTimeoutError", "ProxyConnectionError"):
        return AwsError("Could not reach AWS from the machine that runs Kiro Crew", "offline")
    code = ""
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        code = str((response.get("Error") or {}).get("Code") or "")[:60]
    if code in ("ExpiredToken", "ExpiredTokenException"):
        return AwsError(f"The AWS credentials for '{profile}' have expired. Sign in again and retry", "aws_signin")
    return AwsError(f"AWS did not accept profile '{profile}' ({code or name})")


def _session(profile: str, region: str | None = None) -> Any:
    import boto3  # imported late: tests and the other providers never need it

    if not PROFILE_RE.match(profile):
        raise AwsError("Choose an AWS profile first")
    try:
        return boto3.Session(profile_name=profile, region_name=region)
    except Exception as exc:
        raise _friendly(exc, profile) from None


def list_profiles() -> list[str]:
    import botocore.session

    try:
        names = botocore.session.Session().available_profiles
    except Exception:
        return []
    return sorted(n for n in names if PROFILE_RE.match(n))


def account_of(profile: str, region: str) -> str:
    """The 12-digit account behind a profile (sts get-caller-identity)."""
    if region not in REGIONS:
        raise AwsError("Nova 2.5 Sonic is not offered in that region")
    session = _session(profile, region)
    try:
        return str(session.client("sts").get_caller_identity()["Account"])
    except Exception as exc:
        raise _friendly(exc, profile) from None


def credentials_for(profile: str) -> Credentials:
    session = _session(profile)
    try:
        found = session.get_credentials()
        if found is None:
            raise AwsError(f"AWS profile '{profile}' has no usable credentials")
        frozen = found.get_frozen_credentials()
    except AwsError:
        raise
    except Exception as exc:
        raise _friendly(exc, profile) from None
    return Credentials(frozen.access_key, frozen.secret_key, frozen.token)
