"""Signs requests the way the dashboard proxy does. Written apart from backend/gate.py so the two check each other."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid


def mac(secret: str, text: str) -> str:
    return hmac.digest(secret.encode(), text.encode(), "sha256").hex()


def encode(payload: object) -> str:
    raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    return base64.urlsafe_b64encode(raw).decode().replace("=", "")


def principal(secret: str, method: str, target: str, body: bytes, payload: str, issued_at: object) -> str:
    """The claim header for an already encoded payload, however odd it is."""
    body_hash = hashlib.sha256(body).hexdigest()
    signed = f"kirocrew-proxy-principal-v1\n{issued_at}\n{method}\n{target}\n{body_hash}\n{payload}"
    return payload + "." + mac(secret, signed)


def signed_headers(secret: str, method: str, target: str, body: bytes = b"", *, owner: str = "owner-1",
                   kind: str = "owner-session", now: float | None = None, nonce: str | None = None,
                   request_id: str | None = None) -> dict[str, str]:
    stamp = int(time.time() if now is None else now)
    nonce = nonce or uuid.uuid4().hex
    payload = encode({"version": 1, "kind": kind, "ownerId": owner if kind == "owner-session" else "",
                      "issuedAt": stamp, "requestId": request_id or uuid.uuid4().hex})
    body_hash = hashlib.sha256(body).hexdigest()
    return {
        "X-KiroCrew-Proxy-V2": f"{stamp}:" + mac(secret, f"v2:{stamp}:{nonce}:{method}:{target}:{body_hash}"),
        "X-KiroCrew-Proxy-Nonce": nonce,
        "X-KiroCrew-Principal": principal(secret, method, target, body, payload, stamp),
    }
