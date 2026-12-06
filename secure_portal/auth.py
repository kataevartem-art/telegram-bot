"""Short-lived authenticated HTTPS handoff tokens issued only by the Telegram bot.

Never send passports, bot tokens or the signing secret through the browser URL.
A token proves only possession of an authenticated private-chat link, not identity.
"""
import base64
import hashlib
import hmac
import json
import os
import time


TOKEN_TTL_SECONDS = 600


def _secret():
    key = os.getenv("VISA_PORTAL_SHARED_SECRET", "")
    if len(key) < 48:
        raise ValueError("Portal signing key has not been configured securely")
    return key.encode("utf-8")


def _b64(raw):
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64(raw):
    return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))


def issue_token(telegram_user_id, *, now=None):
    issued = int(time.time() if now is None else now)
    if not isinstance(telegram_user_id, int) or telegram_user_id <= 0:
        raise ValueError("Invalid Telegram user")
    payload = _b64(json.dumps({
        "uid": telegram_user_id, "iat": issued, "exp": issued + TOKEN_TTL_SECONDS,
    }, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signature = _b64(hmac.new(_secret(), payload.encode("ascii"), hashlib.sha256).digest())
    return payload + "." + signature


def verify_token(token, *, now=None):
    if not isinstance(token, str) or len(token) > 4096:
        raise ValueError("Invalid token")
    try:
        payload, sig = token.split(".")
        expected = _b64(hmac.new(_secret(), payload.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(expected, sig):
            raise ValueError("Invalid token signature")
        body = json.loads(_unb64(payload))
        current = int(time.time() if now is None else now)
        uid = body["uid"]
        if not isinstance(uid, int) or uid < 1:
            raise ValueError("Invalid Telegram account")
        if not isinstance(body["iat"], int) or not isinstance(body["exp"], int):
            raise ValueError("Invalid token time")
        if body["iat"] > current + 30 or body["exp"] < current or body["exp"] > body["iat"] + TOKEN_TTL_SECONDS:
            raise ValueError("Expired or invalid token")
        return uid
    except (ValueError, TypeError, KeyError, UnicodeError, json.JSONDecodeError, base64.binascii.Error) as exc:
        raise ValueError("Invalid or expired link; request /secureupload again") from exc
