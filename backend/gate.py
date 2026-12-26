"""Who may talk to this backend: requests signed by the dashboard proxy, and one-time WebSocket tickets."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

SIGNATURE_HEADER = "X-KiroCrew-Proxy-V2"
NONCE_HEADER = "X-KiroCrew-Proxy-Nonce"
CLAIM_HEADER = "X-KiroCrew-Principal"

WINDOW = 60
MAX_REMEMBERED = 4096
MAX_CLAIM_BYTES = 4096
MAX_OWNER_ID = 256
TICKET_SECONDS = 30.0
MAX_TICKETS = 64

SUBPROTOCOL = "kv.v1"
TICKET_PREFIX = "kv-ticket."

_CLAIM_CONTEXT = "kirocrew-proxy-principal-v1"
_CLAIM_KEYS = {"version", "kind", "ownerId", "issuedAt", "requestId"}
_OWNER_KIND = "owner-session"
_KINDS = (_OWNER_KIND, "app-token", "agent-tool", "none")
_SIGNATURE = re.compile(r"([0-9]{1,12}):([0-9a-f]{64})")
_ID = re.compile(r"[0-9a-f]{32}")
_CLAIM = re.compile(r"([A-Za-z0-9_-]+)\.([0-9a-f]{64})")
_MAX_TIME = 10**12


@dataclass(frozen=True)
class Claim:
    kind: str
    owner_id: str
    issued_at: int
    request_id: str

    @property
    def is_owner(self) -> bool:
        return self.kind == _OWNER_KIND and bool(self.owner_id)


class _Once:
    """Ids already used. Full means no: forgetting early would let an old request be played again."""

    def __init__(self, now: Callable[[], float]) -> None:
        self._now = now
        self._until: dict[str, float] = {}

    def use(self, id: str, stamp: int) -> bool:
        now = self._now()
        if self._until.get(id, now - 1) >= now:
            return False
        if len(self._until) >= MAX_REMEMBERED:
            self._until = {k: until for k, until in self._until.items() if until >= now}
            if len(self._until) >= MAX_REMEMBERED:
                return False
        self._until[id] = stamp + WINDOW
        return True


class Gate:
    def __init__(self, secret: str, gateway_origin: str = "", *, now: Callable[[], float] = time.time,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._secret = secret.encode() if isinstance(secret, str) else b""
        self._origin = _page_origin(gateway_origin)
        self._now, self._clock = now, clock
        self._nonces, self._requests = _Once(now), _Once(now)
        self._tickets: dict[bytes, float] = {}   # SHA-256 of the ticket -> when it ends

    def signed(self, headers: Mapping[str, str], method: str, target: str, body: bytes) -> bool:
        parts = _SIGNATURE.fullmatch(_only(headers, SIGNATURE_HEADER))
        nonce = _only(headers, NONCE_HEADER)
        if not parts or not _ID.fullmatch(nonce):
            return False
        stamp, given = parts.groups()
        message = f"v2:{stamp}:{nonce}:{method}:{target}:{hashlib.sha256(body).hexdigest()}"
        return (self._fresh(int(stamp)) and self._matches(message, given)
                and self._nonces.use(nonce, int(stamp)))

    def claim(self, headers: Mapping[str, str], method: str, target: str, body: bytes) -> Claim | None:
        header = _only(headers, CLAIM_HEADER)
        if len(header) > MAX_CLAIM_BYTES:
            return None
        parts = _CLAIM.fullmatch(header)
        if not parts:
            return None
        payload, given = parts.groups()
        claim = _read_claim(payload)
        if claim is None or not self._fresh(claim.issued_at):
            return None
        message = "\n".join((_CLAIM_CONTEXT, str(claim.issued_at), method, target,
                             hashlib.sha256(body).hexdigest(), payload))
        if not self._matches(message, given) or not self._requests.use(claim.request_id, claim.issued_at):
            return None
        return claim

    def issue_ticket(self) -> str | None:
        """A pass for the direct WebSocket, which the proxy cannot sign."""
        now = self._clock()
        self._tickets = {digest: end for digest, end in self._tickets.items() if end > now}
        if not self._secret or len(self._tickets) >= MAX_TICKETS:
            return None
        ticket = secrets.token_urlsafe(32)
        self._tickets[_digest(ticket)] = now + TICKET_SECONDS
        return ticket

    def redeem_ticket(self, ticket: str) -> bool:
        if not isinstance(ticket, str) or not ticket:
            return False
        end = self._tickets.pop(_digest(ticket), None)
        return end is not None and self._clock() < end

    def origin_ok(self, origin: str | None) -> bool:
        # Compared as text, not parsed: a browser sends exactly this, and anything else is a no.
        return bool(self._origin) and isinstance(origin, str) and origin in (self._origin, self._origin + "/")

    @staticmethod
    def ticket_from(protocols: str | None) -> str:
        offered = [p.strip() for p in protocols.split(",")] if isinstance(protocols, str) else []
        if SUBPROTOCOL not in offered:
            return ""
        return next((p.removeprefix(TICKET_PREFIX) for p in offered if p.startswith(TICKET_PREFIX)), "")

    def _fresh(self, stamp: int) -> bool:
        return abs(self._now() - stamp) <= WINDOW

    def _matches(self, message: str, given: str) -> bool:
        if not self._secret:
            return False
        try:
            data = message.encode("utf-8", "surrogateescape")   # how aiohttp decodes raw request bytes
        except UnicodeEncodeError:
            return False
        expected = hmac.new(self._secret, data, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected.encode(), given.encode())


def _only(headers: Mapping[str, str], name: str) -> str:
    """The value of a header that is there exactly once; "" otherwise."""
    values = [value for key, value in headers.items() if key.lower() == name.lower()]
    return values[0] if len(values) == 1 and isinstance(values[0], str) else ""


def _digest(ticket: str) -> bytes:
    return hashlib.sha256(ticket.encode("utf-8", "surrogatepass")).digest()


def _no_repeats(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    if len({name for name, _ in pairs}) != len(pairs):
        raise ValueError("a name is given twice")
    return dict(pairs)


def _read_claim(payload: str) -> Claim | None:
    try:
        raw = base64.b64decode(payload + "=" * (-len(payload) % 4), altchars=b"-_", validate=True)
        # Python ignores spare bits in the last character; one payload must have one spelling.
        if base64.urlsafe_b64encode(raw).rstrip(b"=").decode() != payload:
            return None
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_repeats)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or data.keys() != _CLAIM_KEYS:
        return None
    kind, owner, issued, request = data["kind"], data["ownerId"], data["issuedAt"], data["requestId"]
    if type(data["version"]) is not int or data["version"] != 1:
        return None
    if not isinstance(kind, str) or kind not in _KINDS:
        return None
    if not isinstance(owner, str) or len(owner) > MAX_OWNER_ID or bool(owner) != (kind == _OWNER_KIND):
        return None
    if type(issued) is not int or not 0 <= issued < _MAX_TIME:
        return None
    if not isinstance(request, str) or not _ID.fullmatch(request):
        return None
    return Claim(kind, owner, issued, request)


def _page_origin(gateway_origin: str) -> str:
    """The one page origin that may open the WebSocket, from the gateway's own address; "" when that is unusable."""
    try:
        url = urlsplit(gateway_origin)
        port = url.port
    except (ValueError, TypeError, AttributeError):
        return ""
    if url.scheme != "http" or not port or url.hostname not in ("localhost", "127.0.0.1"):
        return ""
    if "@" in url.netloc or url.path not in ("", "/") or url.query or url.fragment:
        return ""
    return f"http://localhost:{port}"
