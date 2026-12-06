"""Isolated encrypted passport portal. Public upload FAILS CLOSED unless legal/security gates pass.

Never share the bot token, private bot database, or bot volume with this service.
A short-lived HMAC token is issued inside the Telegram private chat.
"""
import asyncio
import os
import re
import shutil
import sqlite3
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from cryptography.fernet import Fernet
from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from auth import verify_token

ROOT = Path(__file__).resolve().parent
MAX_SIZE = 6 * 1024 * 1024
MIN_FREE = 100 * 1024 * 1024
MAX_FILES = 75
RETENTION_DAYS = 7


def cfg():
    return {
        "mount": Path(os.getenv("VISA_PORTAL_MOUNT", "/data")),
        "files": Path(os.getenv("VISA_PORTAL_FILES", "/data/passports")),
        "db": Path(os.getenv("VISA_PORTAL_DB", "/data/portal.sqlite3")),
        "key": os.getenv("VISA_PORTAL_ENCRYPTION_KEY", ""),
        "pilot": os.getenv("VISA_PORTAL_PILOT_ENABLED", "").lower() == "true",
        "pilot_ids": os.getenv("PASSPORT_ALLOWED_USER_IDS", ""),
        "public": os.getenv("VISA_PORTAL_PUBLIC_ENABLED", "").lower() == "true",
        "legal": os.getenv("PASSPORT_PUBLIC_LEGAL_APPROVED") == "approved",
        "security": os.getenv("PASSPORT_PUBLIC_SECURITY_APPROVED") == "approved",
        "transfer_reviewed": os.getenv("PASSPORT_TRANSFER_MECHANISM_REVIEWED", "").lower() == "true",
        "transfer_basis": os.getenv("PASSPORT_PUBLIC_TRANSFER_BASIS", ""),
        "public_notice": os.getenv("PASSPORT_PUBLIC_PRIVACY_NOTICE_URL", ""),
        "pilot_notice": os.getenv("PRIVACY_NOTICE_URL", ""),
    }


def _data_ready(c):
    if not c["mount"].is_absolute() or not c["mount"].is_mount():
        return False
    try:
        c["files"].resolve().relative_to(c["mount"].resolve())
        c["db"].resolve().relative_to(c["mount"].resolve())
        Fernet(c["key"].encode("ascii"))
    except (ValueError, TypeError, UnicodeError):
        return False
    return True


def mode_for(uid, c):
    if not _data_ready(c):
        return None
    allowed = {int(x) for x in re.split(r"[;,\s]+", c["pilot_ids"])
               if x.isdecimal() and int(x) > 0}
    if uid in allowed and c["pilot"] and urlparse(c["pilot_notice"]).scheme == "https":
        return "pilot"
    public_url = urlparse(c["public_notice"])
    if (c["public"] and c["legal"] and c["security"] and c["transfer_reviewed"]
            and len(c["transfer_basis"]) >= 12 and public_url.scheme == "https"
            and public_url.hostname and public_url.hostname not in ("example.org", "localhost")):
        return "public"
    return None


def _utc():
    return datetime.now(timezone.utc)


def _connect(c):
    conn = sqlite3.connect(str(c["db"]), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("""CREATE TABLE IF NOT EXISTS documents (
        user_id INTEGER PRIMARY KEY,
        file_name TEXT NOT NULL,
        uploaded_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        consent_version TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS upload_attempts (
        user_id INTEGER NOT NULL, attempted_at TEXT NOT NULL
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS attempt_user_idx ON upload_attempts(user_id,attempted_at)")
    conn.commit()
    return conn


def _auth(header):
    if not header or not header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Request a new /secureupload link from your bot")
    try:
        return verify_token(header[7:])
    except ValueError:
        raise HTTPException(status_code=401, detail="Expired link; request /secureupload again")


def _doc_path(c, file_name):
    if not re.fullmatch(r"[0-9a-f]{32}\.enc", file_name):
        raise ValueError("Unsafe stored filename")
    return c["files"] / file_name


def _delete(c, name):
    try:
        _doc_path(c, name).unlink(missing_ok=True)
    except (OSError, ValueError):
        pass


def _cleanup():
    c = cfg()
    if not _data_ready(c) or not c["db"].exists():
        return
    try:
        with _connect(c) as conn:
            now = _utc().isoformat()
            entries = conn.execute("SELECT user_id,file_name FROM documents WHERE expires_at <= ?", (now,)).fetchall()
            for entry in entries:
                _delete(c, entry["file_name"])
                conn.execute("DELETE FROM documents WHERE user_id=?", (entry["user_id"],))
            cutoff = (_utc() - timedelta(hours=24)).isoformat()
            conn.execute("DELETE FROM upload_attempts WHERE attempted_at < ?", (cutoff,))
    except (sqlite3.Error, OSError):
        # Do not log user IDs or file content.
        pass


@asynccontextmanager
async def lifespan(app):
    async def janitor():
        while True:
            await asyncio.to_thread(_cleanup)
            await asyncio.sleep(3600)
    task = asyncio.create_task(janitor())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self'; "
        "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    )
    return response


@app.get("/")
def home():
    return FileResponse(ROOT / "index.html", media_type="text/html")


@app.get("/app.js")
def frontend():
    return FileResponse(ROOT / "app.js", media_type="application/javascript")


@app.get("/healthz")
def health():
    return {"status": "ok", "public_upload": "disabled_by_default"}


@app.get("/api/state")
def state(authorization: str = Header(default="")):
    uid = _auth(authorization)
    c = cfg()
    mode = mode_for(uid, c)
    record = None
    if _data_ready(c):
        try:
            with _connect(c) as conn:
                record = conn.execute("SELECT expires_at FROM documents WHERE user_id=?", (uid,)).fetchone()
        except (OSError, sqlite3.Error):
            pass
    notice = c["pilot_notice"] if mode == "pilot" else c["public_notice"] if mode == "public" else None
    return {"upload_enabled": mode is not None, "mode": mode, "notice": notice,
            "stored": bool(record), "expires_at": record["expires_at"] if record else None,
            "limit_mb": 6}


@app.post("/api/upload")
async def upload(
    file: UploadFile = File(...),
    accepted: str = Form(...),
    authorization: str = Header(default=""),
):
    uid = _auth(authorization)
    c = cfg()
    mode = mode_for(uid, c)
    if not mode:
        raise HTTPException(403, "Passport upload is disabled pending approval; do not send documents")
    if accepted != "my-own-passport-adult":
        raise HTTPException(400, "Explicit adult and ownership consent required")
    if file.content_type not in ("image/jpeg", "image/png", "application/pdf"):
        raise HTTPException(415, "Only PDF/JPG/PNG accepted")
    if file.size is not None and file.size > MAX_SIZE:
        raise HTTPException(413, "Maximum file size is 6 MB")
    # Read strictly bounded bytes; never forward plaintext to ChatGPT or visa operators.
    content = await file.read(MAX_SIZE + 1)
    if len(content) == 0 or len(content) > MAX_SIZE:
        raise HTTPException(413, "Invalid document size")
    if not (content.startswith(b"%PDF-") or content.startswith(b"\xff\xd8\xff")
            or content.startswith(b"\x89PNG\r\n\x1a\n")):
        raise HTTPException(415, "Document content does not match JPG/PNG/PDF")
    try:
        if shutil.disk_usage(c["mount"]).free < MIN_FREE + MAX_SIZE * 2:
            raise HTTPException(507, "Protected storage is nearly full")
        c["files"].mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(c["files"], 0o700)
        new_name = uuid.uuid4().hex + ".enc"
        new_path = _doc_path(c, new_name)
        encrypted = Fernet(c["key"].encode("ascii")).encrypt(content)
        now = _utc()
        consent_version = "pilot-2026-12" if mode == "pilot" else "public-2026-12"
        with _connect(c) as conn:
            conn.execute("BEGIN IMMEDIATE")
            cutoff = (now - timedelta(hours=24)).isoformat()
            conn.execute("DELETE FROM upload_attempts WHERE attempted_at < ?", (cutoff,))
            attempts = conn.execute(
                "SELECT attempted_at FROM upload_attempts WHERE user_id=? ORDER BY attempted_at DESC",
                (uid,)
            ).fetchall()
            if len(attempts) >= 3:
                raise HTTPException(429, "Three uploads per day maximum")
            if attempts and (now - datetime.fromisoformat(attempts[0]["attempted_at"])).total_seconds() < 600:
                raise HTTPException(429, "Try again in 10 minutes")
            old = conn.execute("SELECT file_name FROM documents WHERE user_id=?", (uid,)).fetchone()
            total = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            if not old and total >= MAX_FILES:
                raise HTTPException(507, "Secure file store has reached its limit")
            fd = os.open(new_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                with os.fdopen(fd, "wb") as dest:
                    dest.write(encrypted)
                conn.execute(
                    "INSERT INTO documents(user_id,file_name,uploaded_at,expires_at,consent_version) "
                    "VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
                    "file_name=excluded.file_name, uploaded_at=excluded.uploaded_at, "
                    "expires_at=excluded.expires_at, consent_version=excluded.consent_version",
                    (uid, new_name, now.isoformat(),
                     (now + timedelta(days=RETENTION_DAYS)).isoformat(), consent_version)
                )
                conn.execute("INSERT INTO upload_attempts(user_id,attempted_at) VALUES(?,?)",
                             (uid, now.isoformat()))
            except Exception:
                new_path.unlink(missing_ok=True)
                raise
        if old:
            _delete(c, old["file_name"])
    except HTTPException:
        raise
    except (OSError, sqlite3.Error, ValueError):
        raise HTTPException(503, "Encrypted storage is unavailable")
    finally:
        del content
    return {"stored": True, "encrypted": True, "retention_days": RETENTION_DAYS,
            "official_booking": False}


@app.post("/api/delete")
def delete(authorization: str = Header(default="")):
    uid = _auth(authorization)
    c = cfg()
    if not _data_ready(c):
        raise HTTPException(503, "Secure storage is unavailable")
    try:
        with _connect(c) as conn:
            rec = conn.execute("SELECT file_name FROM documents WHERE user_id=?", (uid,)).fetchone()
            conn.execute("DELETE FROM documents WHERE user_id=?", (uid,))
        if rec:
            _delete(c, rec["file_name"])
    except (OSError, sqlite3.Error, ValueError):
        raise HTTPException(503, "Secure deletion unavailable")
    return {"deleted": True, "telegram_platform_copies": "not_controlled"}
