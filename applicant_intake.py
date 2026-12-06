"""Privacy-gated passport document intake for an individual visa applicant.

OFF by default: no passport is downloaded unless a privacy notice, lawful
controller, storage volume, encryption key and explicit user consent exist.
This module does NOT OCR passports, fill provider forms or book appointments.
"""
import logging
import os
import re
import sqlite3
import uuid
import applicant_cases as cases
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken

LOG = logging.getLogger("visa_bot.intake")
MAX_DOCUMENT_SIZE = 6 * 1024 * 1024
MAX_DAYS = 7
CONSENT_VERSION = "2026-12-06-v1"
PUBLIC_CONSENT_VERSION = "2026-12-06-public-v1"
MAX_PUBLIC_UPLOADS_PER_DAY = 3
MIN_PUBLIC_UPLOAD_INTERVAL_SECONDS = 600
MAX_PUBLIC_DOCUMENTS = 1000


def _utcnow():
    return datetime.now(timezone.utc)


def config():
    return {
        "enabled": os.getenv("PASSPORT_UPLOAD_ENABLED", "").strip().lower() == "true",
        "allowed_users": os.getenv("PASSPORT_ALLOWED_USER_IDS", "").strip(),
        "key": os.getenv("PASSPORT_ENCRYPTION_KEY", "").strip(),
        "notice": os.getenv("PRIVACY_NOTICE_URL", "").strip(),
        "controller": os.getenv("DATA_CONTROLLER_NAME", "").strip(),
        "contact": os.getenv("DATA_CONTROLLER_CONTACT", "").strip(),
        "storage": os.getenv("PASSPORT_STORAGE_DIR", "").strip(),
        "mount": os.getenv("PASSPORT_VOLUME_MOUNT", "/data").strip(),
        "public_enabled": os.getenv("PASSPORT_PUBLIC_ENABLED", "").strip().lower() == "true",
        "public_legal_approved": os.getenv("PASSPORT_PUBLIC_LEGAL_APPROVED", "").strip() == "approved",
        "public_security_approved": os.getenv("PASSPORT_PUBLIC_SECURITY_APPROVED", "").strip() == "approved",
        "public_notice": os.getenv("PASSPORT_PUBLIC_PRIVACY_URL", "").strip(),
        "public_transfer_basis": os.getenv("PASSPORT_PUBLIC_TRANSFER_BASIS", "").strip(),
    }


def allowed_users():
    return {int(value) for value in re.split(r"[,;\s]+", config()["allowed_users"])
            if value.strip().isdigit() and int(value) > 0}


def allowed(chat_id):
    return chat_id in allowed_users()


def public_launch_ready():
    """Separate explicit launch gate: do not equate pilot consent with public legality."""
    cfg = config()
    if not cfg["public_enabled"]:
        return False, "Публичная загрузка паспортов ещё не включена."
    if not cfg["public_legal_approved"]:
        return False, "Не подтверждена юридическая проверка публичного сбора и KVKK."
    if not cfg["public_security_approved"]:
        return False, "Не завершена проверка безопасности публичного приёма."
    url = urlparse(cfg["public_notice"])
    if url.scheme != "https" or not url.hostname or url.hostname == "example.org":
        return False, "Не опубликовано уведомление для публичного приёма паспортов."
    if len(cfg["public_transfer_basis"]) < 12:
        return False, "Не указан проверенный механизм трансграничной передачи данных."
    return True, ""


def access_mode(chat_id):
    """Return pilot/public only for applicants actually allowed to upload."""
    if allowed(chat_id):
        return "pilot"
    if public_launch_ready()[0]:
        return "public"
    return None


def public_case_ready(factory, chat_id):
    """A public user must first create an individual local case."""
    try:
        return bool(cases.get_application(factory, chat_id))
    except sqlite3.OperationalError:
        return False


def is_ready():
    cfg = config()
    if not cfg["enabled"]:
        return False, "Сбор паспортов выключен администратором."
    if not allowed_users() and not public_launch_ready()[0]:
        return False, "Не настроен список участников закрытого пилотного тестирования."
    if not cfg["controller"] or not cfg["contact"] or "@" not in cfg["contact"]:
        return False, "Не указаны ответственный за обработку и контакт для вопросов."
    parsed = urlparse(cfg["notice"])
    if parsed.scheme != "https" or not parsed.hostname:
        return False, "Не опубликовано защищённое уведомление о персональных данных."
    try:
        Fernet(cfg["key"].encode("ascii"))
    except (ValueError, TypeError, UnicodeError):
        return False, "Не настроен корректный ключ шифрования документов."
    mount = Path(cfg["mount"])
    if not mount.is_absolute() or not mount.is_mount():
        return False, "Нет подключённого постоянного диска Railway для паспортов."
    storage = Path(cfg["storage"])
    if not storage.is_absolute():
        return False, "Неверный путь защищённого каталога для паспортов."
    try:
        storage.resolve().relative_to(mount.resolve())
    except ValueError:
        return False, "Хранилище паспорта должно находиться на отдельном постоянном диске."
    return True, ""


def init_db(factory):
    with factory() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS passport_consents(
                chat_id INTEGER PRIMARY KEY, version TEXT NOT NULL,
                consented_at TEXT NOT NULL
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS passport_upload_attempts(
                chat_id INTEGER NOT NULL, attempted_at TEXT NOT NULL
            )"""
        )
        conn.execute(
            """CREATE INDEX IF NOT EXISTS passport_upload_attempts_idx
               ON passport_upload_attempts(chat_id,attempted_at)"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS encrypted_passports(
                chat_id INTEGER PRIMARY KEY, path TEXT NOT NULL,
                uploaded_at TEXT NOT NULL, expires_at TEXT NOT NULL
            )"""
        )


def has_consent(factory, chat_id, mode="pilot"):
    with factory() as conn:
        row = conn.execute(
            "SELECT version FROM passport_consents WHERE chat_id=?", (chat_id,)
        ).fetchone()
    required = PUBLIC_CONSENT_VERSION if mode == "public" else CONSENT_VERSION
    return bool(row and row["version"] == required)


def passport_record(factory, chat_id):
    with factory() as conn:
        return conn.execute(
            "SELECT uploaded_at,expires_at FROM encrypted_passports WHERE chat_id=?",
            (chat_id,),
        ).fetchone()


async def apply(update, context, factory):
    if update.effective_chat.type != "private":
        await update.effective_message.reply_text(
            "Досье доступно только в личном чате с ботом."
        )
        return
    mode = access_mode(update.effective_chat.id)
    if mode is None:
        await update.effective_message.reply_text(
            "🔒 Массовый приём паспортов пока не открыт. Не присылай паспорт. "
            "Сначала можно создать индивидуальную заявку: /register Италия. "
            "Для удаления ранее сохранённых данных: /erasepassport."
        )
        return
    if mode == "public" and not public_case_ready(factory, update.effective_chat.id):
        await update.effective_message.reply_text(
            "Сначала создай личную заявку: /register Италия (или страну основной поездки). "
            "Для этого паспорт не нужен."
        )
        return
    ready, reason = is_ready()
    if not ready:
        await update.effective_message.reply_text(
            "🗂 Личное визовое досье — подготовлено, но приём паспортов "
            "ЕЩЁ НЕ ОТКРЫТ.\n"
            f"Причина: {reason}\n\n"
            "❗ Не присылай паспорт или персональные данные в этот чат.\n"
            "Когда защищённый приём будет настроен, команда /apply "
            "покажет порядок согласия и загрузки.\n\n"
            "Автоматическая регистрация и бронирование у визовых операторов "
            "пока НЕ ПОДКЛЮЧЕНЫ."
        )
        return
    cfg = config()
    notice = cfg["public_notice"] if mode == "public" else cfg["notice"]
    heading = ("🌍 ПРИЁМ ДОКУМЕНТОВ: личное досье одного взрослого заявителя.\n"
               if mode == "public" else
               "🧪 ЗАКРЫТОЕ ТЕСТИРОВАНИЕ: личное досье одного заявителя.\n")
    consent_command = ("/consent СОГЛАСЕН СВОЙ 18+" if mode == "public"
                       else "/consent СОГЛАСЕН")
    await update.effective_message.reply_text(
        heading + f"Ответственный: {cfg['controller']}\n"
        f"Контакт: {cfg['contact']}\n"
        f"Условия обработки: {notice}\n"
        f"Срок действия паспорта: {MAX_DAYS} дней; удаление по ближайшей ежечасной проверке.\n\n"
        "Принимай решение добровольно. Загружай только СВОЙ паспорт, "
        "если тебе исполнилось 18 лет. Не отправляй паспорта других людей. "
        "Передача скана паспорта через Telegram несёт риски. "
        "Сообщения Telegram с ботами НЕ защищены сквозным шифрованием. "
        "После получения бот удаляет исходное сообщение, а паспорт "
        "хранит зашифрованно на постоянном диске Railway. Это не исключает "
        "хранение копий на стороне Telegram.\n\n"
        "Если прочитал условия и добровольно согласен, отправь "
        f"{consent_command}, затем отправь изображение паспорта "
        "файлом (JPG, PNG или PDF, до 6 МБ).\n"
        "Для удаления файла и согласия: /erasepassport.\n"
        "⚠️ Даже после загрузки регистрация и бронирование пока не "
        "выполняются автоматически."
    )


async def consent(update, context, factory):
    if update.effective_chat.type != "private":
        return
    mode = access_mode(update.effective_chat.id)
    if mode is None:
        await update.effective_message.reply_text("🔒 Массовый приём паспортов пока не открыт для этого аккаунта.")
        return
    if mode == "public" and not public_case_ready(factory, update.effective_chat.id):
        await update.effective_message.reply_text("Сначала создай личную заявку через /register Италия.")
        return
    ready, reason = is_ready()
    if not ready:
        await update.effective_message.reply_text(
            "Нельзя принять согласие: " + reason + " Отправь /apply."
        )
        return
    required_args = (["согласен", "свой", "18+"] if mode == "public"
                     else ["согласен"])
    if [arg.casefold() for arg in context.args] != required_args:
        await update.effective_message.reply_text(
            "Прочитай /apply и уведомление по ссылке. "
            "Для подтверждения добровольного согласия и того, что "
            "документ принадлежит совершеннолетнему заявителю, отправь "
            + ("/consent СОГЛАСЕН СВОЙ 18+" if mode == "public"
               else "/consent СОГЛАСЕН")
        )
        return
    with factory() as conn:
        conn.execute(
            "INSERT INTO passport_consents(chat_id,version,consented_at) "
            "VALUES(?,?,?) ON CONFLICT(chat_id) DO UPDATE SET "
            "version=excluded.version,consented_at=excluded.consented_at",
            (update.effective_chat.id,
             PUBLIC_CONSENT_VERSION if mode == "public" else CONSENT_VERSION,
             _utcnow().isoformat()),
        )
    await update.effective_message.reply_text(
        "✅ Согласие принято для загрузки одного собственного паспорта. "
        "Теперь отправь ОДНО фото или файл паспорта "
        "в личный чат (JPG/PNG/PDF, до 6 МБ). "
        "Исходный файл проходит через Telegram, затем хранится "
        "в зашифрованном виде на сервере; "
        "это не запускает регистрацию в визовых системах."
    )




def reserve_public_upload(factory, chat_id):
    """Rate-limit sensitive uploads before downloading the Telegram file."""
    now = _utcnow()
    cutoff = (now - timedelta(days=1)).isoformat()
    with factory() as conn:
        conn.execute("DELETE FROM passport_upload_attempts WHERE attempted_at < ?", (cutoff,))
        attempts = list(conn.execute(
            "SELECT attempted_at FROM passport_upload_attempts "
            "WHERE chat_id=? ORDER BY attempted_at DESC", (chat_id,)
        ))
        if len(attempts) >= MAX_PUBLIC_UPLOADS_PER_DAY:
            return False, "не более трёх попыток загрузки в сутки."
        if attempts:
            last = datetime.fromisoformat(attempts[0]["attempted_at"])
            if (now - last).total_seconds() < MIN_PUBLIC_UPLOAD_INTERVAL_SECONDS:
                return False, "между загрузками должно пройти 10 минут."
        stored = conn.execute("SELECT COUNT(*) FROM encrypted_passports").fetchone()[0]
        already = conn.execute(
            "SELECT 1 FROM encrypted_passports WHERE chat_id=?", (chat_id,)
        ).fetchone()
        if stored >= MAX_PUBLIC_DOCUMENTS and not already:
            return False, "хранилище временно заполнено. Попробуй позже."
        conn.execute(
            "INSERT INTO passport_upload_attempts(chat_id,attempted_at) VALUES(?,?)",
            (chat_id, now.isoformat()),
        )
    return True, ""


def _valid_bytes(data):
    return (
        data.startswith(b"\xff\xd8\xff")
        or data.startswith(b"\x89PNG\r\n\x1a\n")
        or data.startswith(b"%PDF-")
    )


async def passport_upload(update, context, factory):
    if update.effective_chat.type != "private":
        await update.effective_message.reply_text(
            "Нельзя отправлять паспорт в группу. Используй личный чат."
        )
        return
    mode = access_mode(update.effective_chat.id)
    if mode is None:
        await update.effective_message.reply_text(
            "🔒 Публичная загрузка паспортов пока не открыта. "
            "Файл не скачан и не сохранён."
        )
        return
    if mode == "public" and not public_case_ready(factory, update.effective_chat.id):
        await update.effective_message.reply_text(
            "Файл не скачан: сначала создай заявку /register Италия."
        )
        return
    ready, reason = is_ready()
    if not ready:
        await update.effective_message.reply_text(
            "Паспорт НЕ скачан и НЕ сохранён: " + reason + " Отправь /apply."
        )
        return
    chat_id = update.effective_chat.id
    if not has_consent(factory, chat_id, mode):
        await update.effective_message.reply_text(
            "Паспорт НЕ скачан и НЕ сохранён. Сначала прочитай /apply и "
            "подтверди согласие командой, указанной в /apply."
        )
        return
    msg = update.effective_message
    doc = msg.document
    photo = msg.photo[-1] if msg.photo else None
    if not doc and not photo:
        return
    size = doc.file_size if doc else photo.file_size
    if size is None or size <= 0 or size > MAX_DOCUMENT_SIZE:
        await msg.reply_text("Допускается JPG, PNG или PDF не более 6 МБ.")
        return
    if doc:
        if doc.mime_type not in ("image/jpeg", "image/png", "application/pdf"):
            await msg.reply_text("Формат не поддерживается. Пришли JPG, PNG или PDF.")
            return
        file_id = doc.file_id
    else:
        file_id = photo.file_id
    if mode == "public":
        accepted, why = reserve_public_upload(factory, chat_id)
        if not accepted:
            await msg.reply_text("Файл не скачан: " + why)
            return
    cfg = config()
    new_path = None
    try:
        data = await (await context.bot.get_file(file_id)).download_as_bytearray()
        if len(data) > MAX_DOCUMENT_SIZE or not _valid_bytes(data):
            await msg.reply_text("Формат документа не распознан; файл не сохранён.")
            return
        cipher = Fernet(cfg["key"].encode("ascii"))
        encrypted = cipher.encrypt(bytes(data))
        storage = Path(cfg["storage"]).resolve()
        storage.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(storage, 0o700)
        # The opaque file name does not contain user ID, name or passport number.
        new_path = storage / (uuid.uuid4().hex + ".enc")
        fd = os.open(new_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(encrypted)
        now = _utcnow()
        expires = now + timedelta(days=MAX_DAYS)
        with factory() as conn:
            previous = conn.execute(
                "SELECT path FROM encrypted_passports WHERE chat_id=?", (chat_id,)
            ).fetchone()
            conn.execute(
                "INSERT INTO encrypted_passports(chat_id,path,uploaded_at,expires_at) "
                "VALUES(?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET "
                "path=excluded.path, uploaded_at=excluded.uploaded_at, "
                "expires_at=excluded.expires_at",
                (chat_id, str(new_path), now.isoformat(), expires.isoformat()),
            )
        if previous:
            Path(previous["path"]).unlink(missing_ok=True)
    except Exception:
        if new_path is not None:
            new_path.unlink(missing_ok=True)
        LOG.error("Failed to store encrypted applicant document; no document details logged")
        await msg.reply_text(
            "Ошибка защищённого хранения. Не отправляй документ повторно, "
            "пока администратор не проверит настройки."
        )
        return
    # The sent Telegram message can still have platform-side retention.
    try:
        await context.bot.delete_message(chat_id=chat_id, message_id=msg.message_id)
    except Exception:
        LOG.warning("Unable to delete passport submission message")
    await context.bot.send_message(
        chat_id=chat_id,
        text=(
            "🔐 Файл получен и зашифрован на сервере.\n"
            f"Автоматическое удаление: {expires:%d.%m.%Y} (UTC).\n"
            "Данные пока НЕ отправлялись в визовые центры. "
            "Регистрация и бронирование не запущены.\n"
            "Удалить раньше: /erasepassport."
        ),
    )


async def mycase(update, context, factory):
    if update.effective_chat.type != "private":
        return
    row = passport_record(factory, update.effective_chat.id)
    if row and datetime.fromisoformat(row["expires_at"]) > _utcnow():
        state = f"Файл зашифрован, автоматическое удаление: {row['expires_at'][:10]}"
    else:
        state = "Паспорт не загружен или срок хранения завершён"
    ready, reason = is_ready()
    ready = ready and access_mode(update.effective_chat.id) is not None
    await update.effective_message.reply_text(
        "🗂 Состояние досье: 1 заявитель\n"
        f"🔐 Паспорт: {state}\n"
        f"⚙️ Приём документов: {'включён' if ready else 'не настроен'}\n"
        "🛑 Авторегистрация в визовых центрах: НЕ ПОДКЛЮЧЕНА\n"
        "🛑 Автобронирование: НЕ ПОДКЛЮЧЕНО\n"
        "📡 Реальные слоты: проверяются только при наличии разрешённого источника.\n"
        "Для полного удаления файла и согласия: /erasepassport."
    )


def erase(factory, chat_id):
    with factory() as conn:
        row = conn.execute(
            "SELECT path FROM encrypted_passports WHERE chat_id=?", (chat_id,)
        ).fetchone()
        conn.execute("DELETE FROM encrypted_passports WHERE chat_id=?", (chat_id,))
        conn.execute("DELETE FROM passport_consents WHERE chat_id=?", (chat_id,))
        # Minimal anti-abuse timestamps expire after 24h, even when the passport is deleted.
    if row:
        Path(row["path"]).unlink(missing_ok=True)


async def erasepassport(update, context, factory):
    if update.effective_chat.type != "private":
        return
    erase(factory, update.effective_chat.id)
    await update.effective_message.reply_text(
        "🗑 Зашифрованный файл паспорта и запись о согласии удалены "
        "из хранилища бота. Копии на стороне Telegram этим действием "
        "не удаляются; исходное сообщение можно удалить из чата. "
        "Отменить уже выполненные действия у визового оператора "
        "можно только через его собственный сервис."
    )


def expire_old_documents(factory):
    now = _utcnow()
    count = 0
    with factory() as conn:
        rows = list(conn.execute("SELECT chat_id,path,expires_at FROM encrypted_passports"))
        for row in rows:
            try:
                expired = datetime.fromisoformat(row["expires_at"]) <= now
            except (ValueError, TypeError):
                expired = True
            if expired:
                Path(row["path"]).unlink(missing_ok=True)
                conn.execute("DELETE FROM encrypted_passports WHERE chat_id=?", (row["chat_id"],))
                conn.execute("DELETE FROM passport_consents WHERE chat_id=?", (row["chat_id"],))
                count += 1
    return count
