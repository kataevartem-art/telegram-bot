"""Privacy-gated passport document intake for an individual visa applicant.

OFF by default: no passport is downloaded unless a privacy notice, lawful
controller, storage volume, encryption key and explicit user consent exist.
This module does NOT OCR passports, fill provider forms or book appointments.
"""
import logging
import shutil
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
MAX_PUBLIC_DOCUMENTS = 75
MIN_FREE_BYTES = 100 * 1024 * 1024
MAX_PUBLIC_UPLOADS_PER_DAY = 3
MIN_PUBLIC_UPLOAD_INTERVAL_SECONDS = 600


def _utcnow():
    return datetime.now(timezone.utc)


def config():
    return {
        "enabled": os.getenv("PASSPORT_UPLOAD_ENABLED", "").strip().lower() == "true",
        "allowed_users": os.getenv("PASSPORT_ALLOWED_USER_IDS", "").strip(),
        "public_enabled": os.getenv("PASSPORT_PUBLIC_INTAKE_ENABLED", "").strip().lower() == "true",
        "legal_approved": os.getenv("PASSPORT_PUBLIC_LEGAL_APPROVED", "").strip() == "approved",
        "security_approved": os.getenv("PASSPORT_PUBLIC_SECURITY_APPROVED", "").strip() == "approved",
        "transfer_basis": os.getenv("PASSPORT_PUBLIC_TRANSFER_BASIS", "").strip(),
        "transfer_reviewed": os.getenv("PASSPORT_TRANSFER_MECHANISM_REVIEWED", "").strip().lower() == "true",
        "public_notice": os.getenv("PASSPORT_PUBLIC_PRIVACY_NOTICE_URL", "").strip(),
        "key": os.getenv("PASSPORT_ENCRYPTION_KEY", "").strip(),
        "notice": os.getenv("PRIVACY_NOTICE_URL", "").strip(),
        "controller": os.getenv("DATA_CONTROLLER_NAME", "").strip(),
        "contact": os.getenv("DATA_CONTROLLER_CONTACT", "").strip(),
        "storage": os.getenv("PASSPORT_STORAGE_DIR", "").strip(),
        "mount": os.getenv("PASSPORT_VOLUME_MOUNT", "/data").strip(),
    }


def allowed_users():
    return {int(value) for value in re.split(r"[,;\s]+", config()["allowed_users"])
            if value.strip().isdigit() and int(value) > 0}


def public_intake_enabled():
    cfg = config()
    notice = urlparse(cfg["public_notice"])
    return (
        cfg["enabled"] and cfg["public_enabled"] and cfg["transfer_reviewed"]
        and cfg["legal_approved"] and cfg["security_approved"]
        and len(cfg["transfer_basis"]) >= 12
        and notice.scheme == "https" and bool(notice.hostname)
        and notice.hostname not in ("example.org", "localhost")
    )


def allowed(chat_id):
    return chat_id in allowed_users() or public_intake_enabled()


def public_user(chat_id):
    return chat_id not in allowed_users() and public_intake_enabled()


def public_upload_gate(factory, chat_id):
    if public_user(chat_id):
        try:
            if not cases.get_application(factory, chat_id):
                return False, "Сначала создай личную заявку: /register Италия."
        except sqlite3.OperationalError:
            return False, "Невозможно проверить индивидуальную заявку."
    return True, ""


def notice_for(chat_id):
    cfg = config()
    if chat_id in allowed_users():
        return cfg["notice"]
    return cfg["public_notice"] if public_intake_enabled() else cfg["notice"]


def consent_version(chat_id):
    return (PUBLIC_CONSENT_VERSION
            if chat_id not in allowed_users() and public_intake_enabled()
            else CONSENT_VERSION)


def is_ready():
    cfg = config()
    if not cfg["enabled"]:
        return False, "Сбор паспортов выключен администратором."
    if not allowed_users() and not public_intake_enabled():
        return False, "Не настроены пилотные пользователи или законный публичный режим."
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


def has_consent(factory, chat_id):
    with factory() as conn:
        row = conn.execute(
            "SELECT version FROM passport_consents WHERE chat_id=?", (chat_id,)
        ).fetchone()
    return bool(row and row["version"] == consent_version(chat_id))


def capacity_ready(factory, chat_id):
    """Bound the number of stored documents and preserve emergency disk space."""
    cfg = config()
    try:
        free = shutil.disk_usage(cfg["mount"]).free
    except OSError:
        return False, "Не удалось проверить свободное место на диске."
    if free < MIN_FREE_BYTES + MAX_DOCUMENT_SIZE * 2:
        return False, "Временно нет свободного места в защищённом хранилище."
    with factory() as conn:
        existing = conn.execute(
            "SELECT 1 FROM encrypted_passports WHERE chat_id=?", (chat_id,)
        ).fetchone()
        count = conn.execute("SELECT COUNT(*) FROM encrypted_passports").fetchone()[0]
    if not existing and count >= MAX_PUBLIC_DOCUMENTS:
        return False, "Хранилище заполнено. Администратор должен расширить ёмкость."
    return True, ""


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
    if not allowed(update.effective_chat.id):
        await update.effective_message.reply_text(
            "🔒 Публичная загрузка паспортов ещё не открыта: "
            "требуется проверенный правовой механизм обработки и "
            "международной передачи, отдельное уведомление и защита инфраструктуры. "
            "Внутреннюю заявку можно создать командой /register Италия. "
            "Не отправляй паспорт в этот чат."
        )
        return
    permitted, why = public_upload_gate(factory, update.effective_chat.id)
    if not permitted:
        await update.effective_message.reply_text(why)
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
    pilot = update.effective_chat.id in allowed_users()
    heading = ("🧪 ЗАКРЫТОЕ ТЕСТИРОВАНИЕ" if pilot
               else "🔐 ПРИЁМ ДОКУМЕНТОВ")
    warning = ("Это пилот, не полноценный запуск для других заявителей. "
               if pilot else
               "Загружай только СОБСТВЕННЫЙ паспорт и только если тебе есть 18 лет. "
               "Если не согласен с хранением в Telegram и облаке, не загружай. ")
    await update.effective_message.reply_text(
        f"{heading}: личное досье одного заявителя.\n"
        f"Ответственный: {cfg['controller']}\n"
        f"Контакт: {cfg['contact']}\n"
        f"Условия обработки: {notice_for(update.effective_chat.id)}\n"
        f"Срок действия паспорта: {MAX_DAYS} дней; удаление по ближайшей ежечасной проверке.\n\n" +
        warning +
        "Передача скана паспорта через Telegram несёт риски. "
        "Сообщения Telegram с ботами НЕ защищены сквозным шифрованием. "
        "После получения бот удаляет исходное сообщение, а паспорт "
        "хранит зашифрованно на постоянном диске Railway. Это не исключает "
        "хранение копий на стороне Telegram.\n\n"
        "Если прочитал условия и добровольно согласен, отправь " +
        ("/consent СОГЛАСЕН СВОЙ 18+" if not pilot else "/consent СОГЛАСЕН") +
        ", затем отправь изображение паспорта "
        "файлом (JPG, PNG или PDF, до 6 МБ).\n"
        "Для удаления файла и согласия: /erasepassport.\n"
        "⚠️ Даже после загрузки регистрация и бронирование пока не "
        "выполняются автоматически."
    )


async def consent(update, context, factory):
    if update.effective_chat.type != "private":
        return
    if not allowed(update.effective_chat.id):
        await update.effective_message.reply_text("🔒 Приём данных пока не открыт для этого аккаунта.")
        return
    permitted, why = public_upload_gate(factory, update.effective_chat.id)
    if not permitted:
        await update.effective_message.reply_text(why)
        return
    ready, reason = is_ready()
    if not ready:
        await update.effective_message.reply_text(
            "Нельзя принять согласие: " + reason + " Отправь /apply."
        )
        return
    required = ["согласен", "свой", "18+"] if public_user(update.effective_chat.id) else ["согласен"]
    if [arg.casefold() for arg in context.args] != required:
        await update.effective_message.reply_text(
            "Прочитай /apply и уведомление по ссылке. "
            "Для явного согласия отправь " +
            ("/consent СОГЛАСЕН СВОЙ 18+" if public_user(update.effective_chat.id)
             else "/consent СОГЛАСЕН")
        )
        return
    with factory() as conn:
        conn.execute(
            "INSERT INTO passport_consents(chat_id,version,consented_at) "
            "VALUES(?,?,?) ON CONFLICT(chat_id) DO UPDATE SET "
            "version=excluded.version,consented_at=excluded.consented_at",
            (update.effective_chat.id, consent_version(update.effective_chat.id),
             _utcnow().isoformat()),
        )
    await update.effective_message.reply_text(
        "✅ Согласие принято для индивидуального досье. "
        "Теперь отправь ОДНО фото или файл паспорта "
        "в личный чат (JPG/PNG/PDF, до 6 МБ). "
        "Telegram получает файл до его шифрования на сервере; "
        "это не запускает регистрацию в визовых системах."
    )


def reserve_public_upload(factory, chat_id):
    """Rate-limit attempts before downloading a passport from Telegram."""
    now = _utcnow()
    cutoff = (now - timedelta(hours=24)).isoformat()
    with factory() as conn:
        conn.execute("DELETE FROM passport_upload_attempts WHERE attempted_at < ?", (cutoff,))
        attempts = list(conn.execute(
            "SELECT attempted_at FROM passport_upload_attempts "
            "WHERE chat_id=? ORDER BY attempted_at DESC", (chat_id,)
        ))
        if len(attempts) >= MAX_PUBLIC_UPLOADS_PER_DAY:
            return False, "Не более трёх попыток загрузки за 24 часа."
        if attempts and (now - datetime.fromisoformat(
                attempts[0]["attempted_at"])).total_seconds() < MIN_PUBLIC_UPLOAD_INTERVAL_SECONDS:
            return False, "Между загрузками должно пройти 10 минут."
        conn.execute(
            "INSERT INTO passport_upload_attempts(chat_id,attempted_at) VALUES(?,?)",
            (chat_id, now.isoformat())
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
    if not allowed(update.effective_chat.id):
        await update.effective_message.reply_text(
            "🔒 Для этого Telegram-аккаунта приём паспортов выключен. "
            "Файл не скачан и не сохранён."
        )
        return
    permitted, why = public_upload_gate(factory, update.effective_chat.id)
    if not permitted:
        await update.effective_message.reply_text("Паспорт НЕ скачан: " + why)
        return
    ready, reason = is_ready()
    if not ready:
        await update.effective_message.reply_text(
            "Паспорт НЕ скачан и НЕ сохранён: " + reason + " Отправь /apply."
        )
        return
    chat_id = update.effective_chat.id
    if not has_consent(factory, chat_id):
        await update.effective_message.reply_text(
            "Паспорт НЕ скачан и НЕ сохранён. Сначала прочитай /apply и "
            "предоставь явное согласие через /consent СОГЛАСЕН."
        )
        return
    can_store, limit_reason = capacity_ready(factory, chat_id)
    if not can_store:
        await update.effective_message.reply_text(
            "Паспорт НЕ скачан и НЕ сохранён. " + limit_reason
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
    if public_user(chat_id):
        accepted, why = reserve_public_upload(factory, chat_id)
        if not accepted:
            await msg.reply_text("Файл НЕ скачан: " + why)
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
        LOG.error("Failed to store encrypted applicant document; no applicant details logged")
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
    personal_access = (ready and allowed(update.effective_chat.id)
                       and public_upload_gate(factory, update.effective_chat.id)[0])
    await update.effective_message.reply_text(
        "🗂 Состояние досье: 1 заявитель\n"
        f"🔐 Паспорт: {state}\n"
        f"⚙️ Приём документов для этого аккаунта: {'доступен' if personal_access else 'закрыт'}\n"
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
        cutoff = (now - timedelta(hours=24)).isoformat()
        conn.execute("DELETE FROM passport_upload_attempts WHERE attempted_at < ?", (cutoff,))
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
