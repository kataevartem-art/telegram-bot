"""Short-lived HMAC upload links. No personal document content in tokens."""
import base64
import hashlib
import hmac
import json
import secrets
import time


def _b64(data):
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(value):
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def mint(secret, chat_id, *, expires_in=600, now=None):
    if not isinstance(chat_id, int) or chat_id <= 0:
        raise ValueError("Invalid Telegram ID")
    if len(secret) < 32:
        raise ValueError("Upload token secret too short")
    issued = int(time.time() if now is None else now)
    if not 60 <= expires_in <= 900:
        raise ValueError("Invalid token lifetime")
    payload = {"v": 1, "u": chat_id, "exp": issued + expires_in,
               "n": secrets.token_urlsafe(20), "scope": "pilot"}
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    sig = _b64(hmac.digest(secret.encode(), body.encode(), "sha256"))
    return body + "." + sig


def verify(secret, token, *, now=None):
    if not secret or len(secret) < 32 or not isinstance(token, str) or len(token) > 2048:
        return None
    try:
        body, signature = token.split(".")
        calc = _b64(hmac.digest(secret.encode(), body.encode(), "sha256"))
        if not hmac.compare_digest(calc, signature):
            return None
        payload = json.loads(_unb64(body))
        timestamp = int(time.time() if now is None else now)
        if not (payload.get("v") == 1
                and payload.get("scope") == "pilot"
                and isinstance(payload.get("u"), int)
                and payload["u"] > 0
                and isinstance(payload.get("n"), str)
                and len(payload["n"]) >= 20
                and isinstance(payload.get("exp"), int)
                and timestamp < payload["exp"] <= timestamp + 900):
            return None
        return payload
    except (TypeError, ValueError, KeyError, UnicodeDecodeError):
        return None
