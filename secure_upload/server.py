"""Isolated, pilot-only HTTPS upload service.

NOT a mass-passport launch. The browser transfers synthetic files directly to
Railway over HTTPS, bypassing Telegram's document transport. All uploads are
encrypted on a separate volume, one-use, seven-day retention.
"""
import asyncio
import email
import html
import os
import shutil
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager, contextmanager, suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.fernet import Fernet
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from tokens import verify

MAX_FILE = 6 * 1024 * 1024
MAX_BODY = MAX_FILE + 64 * 1024
MAX_FILES = 50
MIN_FREE = 100 * 1024 * 1024
NOTICE = "https://github.com/kataevartem-art/telegram-bot/blob/main/docs/https-upload-pilot-notice.md"


def config():
    return {
        "enabled": os.getenv("UPLOAD_GATEWAY_PILOT_ENABLED") == "true",
        "secret": os.getenv("UPLOAD_GATEWAY_TOKEN_SECRET", ""),
        "key": os.getenv("UPLOAD_GATEWAY_ENCRYPTION_KEY", ""),
        "mount": os.getenv("UPLOAD_GATEWAY_VOLUME_MOUNT", "/data"),
        "dir": os.getenv("UPLOAD_GATEWAY_STORAGE_DIR", "/data/documents"),
        "database": os.getenv("UPLOAD_GATEWAY_DB", "/data/uploader.sqlite3"),
    }


def ready():
    cfg = config()
    if not cfg["enabled"]:
        return False
    if len(cfg["secret"]) < 32:
        return False
    try:
        Fernet(cfg["key"].encode())
    except (ValueError, TypeError, UnicodeError):
        return False
    mount = Path(cfg["mount"])
    store = Path(cfg["dir"])
    db = Path(cfg["database"])
    if not mount.is_absolute() or not mount.is_mount():
        return False
    if not store.is_absolute() or not db.is_absolute():
        return False
    try:
        store.resolve().relative_to(mount.resolve())
        db.resolve().relative_to(mount.resolve())
    except ValueError:
        return False
    return True


@contextmanager
def connect():
    db = config()["database"]
    conn = sqlite3.connect(db, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def initialise():
    if not ready():
        return False
    cfg = config()
    path = Path(cfg["dir"])
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS issued_tokens(
            nonce TEXT PRIMARY KEY, chat_id INTEGER NOT NULL,
            used_at TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS documents(
            chat_id INTEGER PRIMARY KEY, path TEXT NOT NULL,
            stored_at TEXT NOT NULL, expires_at TEXT NOT NULL
        )""")
    return True


def cleanup():
    if not ready():
        return 0
    now = datetime.now(timezone.utc)
    deleted = 0
    with connect() as db:
        db.execute("DELETE FROM issued_tokens WHERE used_at < ?",
                   ((now - timedelta(days=1)).isoformat(),))
        for row in db.execute("SELECT chat_id,path,expires_at FROM documents").fetchall():
            try:
                expired = datetime.fromisoformat(row["expires_at"]) <= now
            except (ValueError, TypeError):
                expired = True
            if expired:
                Path(row["path"]).unlink(missing_ok=True)
                db.execute("DELETE FROM documents WHERE chat_id=?", (row["chat_id"],))
                deleted += 1
    return deleted


@asynccontextmanager
async def lifespan(app):
    if ready():
        initialise()
    async def housekeeping():
        while True:
            await asyncio.sleep(3600)
            try:
                await asyncio.to_thread(cleanup)
            except Exception:
                print("Secure gateway cleanup failed (no personal data in log)", flush=True)
    job = asyncio.create_task(housekeeping())
    try:
        yield
    finally:
        job.cancel()
        with suppress(asyncio.CancelledError):
            await job


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.middleware("http")
async def protected_headers(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
        "form-action 'self'; frame-ancestors 'none'"
    )
    response.headers["Permissions-Policy"] = "camera=(),microphone=(),geolocation=()"
    response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.get("/healthz")
async def health():
    return JSONResponse({"status": "ok" if ready() else "disabled",
                         "accepting": False if not ready() else "pilot-synthetic-only"})


@app.get("/", response_class=HTMLResponse)
async def home():
    return _page(
        "Visa Slots Antalya — защищённый шлюз",
        "Публичный приём паспортов закрыт. "
        "Это отдельный технический сервис для ограниченной проверки "
        "прямой HTTPS-загрузки без передачи файла через Telegram."
    )


def _page(title, body, *, form=""):
    return HTMLResponse(
        '<!doctype html><html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>' + html.escape(title) + '</title></head>'
        '<body style="margin:0;background:#081b2d;color:#eafdf9;'
        'font-family:-apple-system,Arial,sans-serif">'
        '<main style="max-width:540px;margin:8vh auto;padding:28px">'
        '<h1>' + html.escape(title) + '</h1><p style="line-height:1.7">'
        + html.escape(body) + '</p>' + form +
        '<p><a style="color:#9bf2da" href="' + NOTICE +
        '">Полное уведомление для закрытого теста</a></p>'
        '<p style="color:#a7b8c9;font-size:12px">'
        'Visa Slots Antalya · Независимый сервис · Без бронирования виз</p>'
        '</main></body></html>'
    )


def _valid_token(token):
    if not ready():
        return None
    payload = verify(config()["secret"], token)
    if not payload:
        return None
    if not initialise():
        return None
    with connect() as db:
        used = db.execute(
            "SELECT 1 FROM issued_tokens WHERE nonce=?", (payload["n"],)
        ).fetchone()
    return payload if not used else None


@app.get("/u/{token}", response_class=HTMLResponse)
async def upload_form(token: str):
    if not ready():
        raise HTTPException(503, "Upload pilot is currently disabled.")
    payload = _valid_token(token)
    if not payload:
        raise HTTPException(403, "This link is invalid, expired or already used.")
    form = (
        '<form method="post" action="/upload" enctype="multipart/form-data">'
        '<input type="hidden" name="token" value="' + html.escape(token, quote=True) + '">'
        '<p><label>Выбери только ВЫМЫШЛЕННЫЙ тестовый JPG/PNG/PDF '
        '<input type="file" name="document" accept=".jpg,.jpeg,.png,.pdf" required></label></p>'
        '<p><label><input type="checkbox" name="consent" value="yes" required>'
        ' Прочитал условия, мне 18+, это синтетический файл, '
        'я согласен на тестовую обработку через HTTPS.</label></p>'
        '<button type="submit" style="background:#9bf2da;color:#092d3d;'
        'border:0;padding:14px 22px;border-radius:10px;font-weight:bold">'
        'Загрузить тестовый документ</button></form>'
    )
    return _page("Защищённая тестовая загрузка",
                 "Действует 10 минут. Только синтетические документы. "
                 "Настоящий паспорт пока НЕ загружай.", form=form)


def parse_multipart(content_type, data):
    if not content_type.startswith("multipart/form-data;"):
        raise HTTPException(415, "Expected multipart/form-data")
    safe_header = content_type.encode("ascii", "strict")
    if b"\r" in safe_header or b"\n" in safe_header or len(safe_header) > 300:
        raise HTTPException(400, "Invalid form")
    envelope = (b"MIME-Version: 1.0\r\nContent-Type: " + safe_header +
                b"\r\n\r\n" + data)
    message = email.message_from_bytes(envelope)
    if not message.is_multipart():
        raise HTTPException(400, "Invalid multipart content")
    fields = {}
    parts = message.get_payload()
    if len(parts) > 4:
        raise HTTPException(400, "Too many form fields")
    for part in parts:
        name = part.get_param("name", header="content-disposition")
        if name not in ("token", "consent", "document") or name in fields:
            raise HTTPException(400, "Invalid form field")
        data_part = part.get_payload(decode=True)
        if not isinstance(data_part, bytes):
            raise HTTPException(400, "Invalid field")
        fields[name] = (data_part, part.get_content_type())
    if set(fields) != {"token", "consent", "document"}:
        raise HTTPException(400, "Missing required fields")
    try:
        token = fields["token"][0].decode("ascii")
        consent = fields["consent"][0].decode("ascii")
    except UnicodeDecodeError:
        raise HTTPException(400, "Invalid token encoding")
    file_bytes, mime = fields["document"]
    if consent != "yes":
        raise HTTPException(400, "Consent required")
    if not (0 < len(file_bytes) <= MAX_FILE):
        raise HTTPException(413, "File size limit is 6MB")
    if mime not in ("image/jpeg", "image/png", "application/pdf",
                    "application/octet-stream"):
        raise HTTPException(415, "Unsupported document type")
    if not (file_bytes.startswith(b"\xff\xd8\xff")
            or file_bytes.startswith(b"\x89PNG\r\n\x1a\n")
            or file_bytes.startswith(b"%PDF-")):
        raise HTTPException(415, "Invalid JPG, PNG or PDF file")
    return token, file_bytes


def save_encrypted(payload, raw):
    """One-use token check, capacity and disk writes in a single transaction."""
    cfg = config()
    encrypted = Fernet(cfg["key"].encode()).encrypt(raw)
    now = datetime.now(timezone.utc)
    path = Path(cfg["dir"]) / (uuid.uuid4().hex + ".enc")
    previous = None
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM issued_tokens WHERE nonce=?",
                      (payload["n"],)).fetchone():
            raise HTTPException(409, "Upload link has already been used.")
        current = db.execute(
            "SELECT path FROM documents WHERE chat_id=?", (payload["u"],)
        ).fetchone()
        count = db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        if not current and count >= MAX_FILES:
            raise HTTPException(503, "Pilot storage is full.")
        if shutil.disk_usage(cfg["mount"]).free < MIN_FREE + len(encrypted) * 2:
            raise HTTPException(503, "Secure storage capacity unavailable.")
        previous = current["path"] if current else None
        try:
            fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(encrypted)
            db.execute(
                "INSERT INTO issued_tokens(nonce,chat_id,used_at) VALUES(?,?,?)",
                (payload["n"], payload["u"], now.isoformat())
            )
            db.execute(
                "INSERT INTO documents(chat_id,path,stored_at,expires_at) "
                "VALUES(?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET "
                "path=excluded.path,stored_at=excluded.stored_at,"
                "expires_at=excluded.expires_at",
                (payload["u"], str(path), now.isoformat(),
                 (now + timedelta(days=7)).isoformat())
            )
        except Exception:
            path.unlink(missing_ok=True)
            raise
    if previous:
        Path(previous).unlink(missing_ok=True)
    return now + timedelta(days=7)


@app.post("/upload")
async def upload(request: Request):
    if not ready():
        raise HTTPException(503, "Upload pilot is currently disabled.")
    length_header = request.headers.get("content-length")
    if not length_header or not length_header.isdecimal():
        raise HTTPException(411, "Content length required")
    if int(length_header) > MAX_BODY:
        raise HTTPException(413, "Body exceeds 6MB file limit")
    chunks = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_BODY:
            raise HTTPException(413, "Body exceeds 6MB file limit")
        chunks.append(chunk)
    token, file_bytes = parse_multipart(request.headers.get("content-type", ""),
                                        b"".join(chunks))
    payload = _valid_token(token)
    if not payload:
        raise HTTPException(403, "Invalid or already-used invitation.")
    try:
        expires = await asyncio.to_thread(save_encrypted, payload, file_bytes)
    except HTTPException:
        raise
    except Exception:
        print("Secure upload write failed without logging payload", flush=True)
        raise HTTPException(503, "Secure storage is temporarily unavailable")
    return _page("Тестовый файл защищён",
                 "Синтетический документ получен напрямую по HTTPS "
                 "и зашифрован на отдельном диске Railway. "
                 "Срок удаления: " + expires.strftime("%d.%m.%Y") +
                 " (UTC). Это не регистрация в визовом центре и не бронь.")
