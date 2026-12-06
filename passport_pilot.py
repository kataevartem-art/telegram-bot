"""Single-applicant offline passport MRZ inspection. No third-party OCR or storage.

Only the already-authorized pilot Telegram chat can run this after a separate,
purpose-specific consent. Never log, publish or send full passport fields.
"""
import asyncio
import io
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet

import applicant_intake as intake

CONSENT_VERSION = "first-applicant-local-ocr-v1"
MRZ_WEIGHTS = (7, 3, 1)


def init_db(factory):
    with factory() as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS passport_local_ocr_consents(
                chat_id INTEGER PRIMARY KEY, version TEXT NOT NULL,
                consented_at TEXT NOT NULL
            )"""
        )


def has_consent(factory, chat_id):
    with factory() as db:
        row = db.execute(
            "SELECT version FROM passport_local_ocr_consents WHERE chat_id=?",
            (chat_id,)
        ).fetchone()
    return bool(row and row["version"] == CONSENT_VERSION)


def clear_consent(factory, chat_id):
    with factory() as db:
        db.execute("DELETE FROM passport_local_ocr_consents WHERE chat_id=?", (chat_id,))


def _checksum(field):
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ<"
    if any(ch not in alphabet for ch in field):
        return None
    values = [0 if ch == "<" else int(ch) if ch.isdigit() else ord(ch) - 55
              for ch in field]
    return str(sum(v * MRZ_WEIGHTS[i % 3] for i, v in enumerate(values)) % 10)


def parse_td3(lines):
    """Require ICAO checks for number, DOB and expiration (never accept guesswork)."""
    clean = [re.sub(r"[^A-Z0-9<]", "", str(line).upper()) for line in lines]
    for first in clean:
        if len(first) < 40 or not first.startswith("P<"):
            continue
        if len(first) > 44:
            first = first[:44]
        for second in clean:
            if len(second) != 44:
                continue
            if not (second[9].isdigit() and second[19].isdigit()
                    and second[27].isdigit()):
                continue
            if not (
                _checksum(second[0:9]) == second[9]
                and _checksum(second[13:19]) == second[19]
                and _checksum(second[21:27]) == second[27]
            ):
                continue
            name = first[5:44].split("<<", 1)
            if len(name) != 2 or not name[0].strip("<"):
                continue
            surname = name[0].replace("<", " ").strip()
            given = name[1].replace("<", " ").strip()
            if not given or not surname:
                continue
            if not (re.fullmatch(r"[0-9]{6}", second[13:19])
                    and re.fullmatch(r"[0-9]{6}", second[21:27])):
                continue
            return {
                "issuing_country_code": first[2:5],
                "nationality_code": second[10:13],
                "surname": surname,
                "given_names": given,
                "passport_number": second[0:9].replace("<", ""),
                "birth_yyMMdd": second[13:19],
                "expiry_yyMMdd": second[21:27],
                "sex_marker": second[20],
                "source": "ICAO TD3 MRZ; 3 checksum digits verified",
            }
    return None


def _ocr_lines(raw):
    """Run local Tesseract only. Keep bytes and recognized text in process memory."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    Image.MAX_IMAGE_PIXELS = 20_000_000
    import pytesseract

    def scan_img(img):
        if img.width * img.height > 20_000_000:
            img.thumbnail((3200, 3200))
        # ICAO TD3 MRZ is usually in the lower part of the passport page.
        regions = [img.crop((0, int(img.height * .57), img.width, img.height)),
                   img]
        lines = []
        for region in regions:
            greyscale = ImageOps.autocontrast(ImageOps.grayscale(region))
            result = pytesseract.image_to_string(
                greyscale, lang="eng",
                config="--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<",
                timeout=10
            )
            lines.extend(result.splitlines())
        return lines

    if raw.startswith(b"%PDF-"):
        import fitz
        doc = fitz.open(stream=raw, filetype="pdf")
        try:
            if doc.is_encrypted:
                return []
            lines = []
            for index in range(min(2, doc.page_count)):
                page = doc.load_page(index)
                if page.rect.width > 2000 or page.rect.height > 2000:
                    continue
                pixels = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                img = Image.open(io.BytesIO(pixels.tobytes("png")))
                lines.extend(scan_img(img))
            return lines
        finally:
            doc.close()
    if not (raw.startswith(b"\xff\xd8\xff")
            or raw.startswith(b"\x89PNG\r\n\x1a\n")):
        return []
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (UnidentifiedImageError, OSError, ValueError):
        return []
    return scan_img(img)


def scan_existing(factory, chat_id):
    """Decrypt only the requesting pilot account's unexpired encrypted file."""
    with factory() as db:
        row = db.execute(
            "SELECT path,expires_at FROM encrypted_passports WHERE chat_id=?",
            (chat_id,)
        ).fetchone()
    if not row:
        return "missing", None
    if datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
        return "expired", None
    cfg = intake.config()
    folder = Path(cfg["storage"]).resolve()
    path = Path(row["path"]).resolve()
    if path.suffix != ".enc" or not path.is_relative_to(folder) or not path.is_file():
        return "missing", None
    if path.stat().st_size > 10 * 1024 * 1024:
        return "unsupported", None
    blob = path.read_bytes()
    raw = Fernet(cfg["key"].encode("ascii")).decrypt(blob)
    if len(raw) > intake.MAX_DOCUMENT_SIZE:
        return "unsupported", None
    result = parse_td3(_ocr_lines(raw))
    return ("verified", result) if result else ("not_recognized", None)


async def status(update, context, factory):
    if update.effective_chat.type != "private":
        return
    chat_id = update.effective_chat.id
    if chat_id not in intake.allowed_users():
        await update.effective_message.reply_text(
            "🔒 Проверка уже загруженного документа пока доступна "
            "только допущенному участнику закрытого теста."
        )
        return
    if not intake.passport_record(factory, chat_id):
        await update.effective_message.reply_text(
            "Сохранённого паспорта в твоём досье нет. "
            "Проверь /mycase. Не отправляй паспорт повторно без необходимости."
        )
        return
    if not has_consent(factory, chat_id):
        await update.effective_message.reply_text(
            "🔍 ПИЛОТ: локальная проверка уже загруженного паспорта.\n"
            "Сервис расшифрует файл ТОЛЬКО в памяти Railway, попробует "
            "прочитать машинно-считываемую зону (MRZ), проверит контрольные цифры "
            "и покажет частично скрытый результат. Изображение и паспортные поля "
            "НЕ передаются в OpenAI, TinyFish или визовые системы. "
            "Ничего не регистрируется автоматически.\n\n"
            "Если согласен именно на такое распознавание СВОЕГО "
            "документа, отправь /mrzconsent СОГЛАСЕН. "
            "Отозвать разрешение: /mrzreset."
        )
        return
    await update.effective_message.reply_text(
        "🔍 Проверяю сохранённый файл локально. "
        "Данные не передаются в визовые системы."
    )
    try:
        state, result = await asyncio.to_thread(scan_existing, factory, chat_id)
    except Exception:
        await update.effective_message.reply_text(
            "Локальное распознавание не удалось. Файл не изменён. "
            "Не отправляй паспорт в чат повторно."
        )
        return
    if state == "verified":
        suffix = result["passport_number"][-2:] if result["passport_number"] else "??"
        await update.effective_message.reply_text(
            "✅ Машинно-считываемая зона найдена; три контрольные цифры совпали.\n"
            f"Страна выдачи (код): {result['issuing_country_code']}\n"
            f"Гражданство (код): {result['nationality_code']}\n"
            f"Номер документа: ********{suffix}\n"
            "ФИО, дата рождения и срок действия распознаны, "
            "но не публикуются в сообщении.\n"
            "⚠️ Контрольные цифры не гарантируют корректность всего документа. "
            "Перед официальной подачей данные должны быть сверены заявителем. "
            "Никакая запись ещё не создана."
        )
    elif state in ("missing", "expired"):
        await update.effective_message.reply_text(
            "Файл отсутствует или срок его хранения истёк. "
            "Проверь /mycase."
        )
    else:
        await update.effective_message.reply_text(
            "⚠️ Машинно-считываемую зону (MRZ) надёжно распознать не удалось. "
            "Это не означает, что паспорт недействителен. "
            "Исходный зашифрованный файл остаётся без изменений. "
            "Никакие данные не использованы для визовой регистрации."
        )


async def consent(update, context, factory):
    if update.effective_chat.type != "private":
        return
    chat_id = update.effective_chat.id
    if chat_id not in intake.allowed_users():
        return
    if [x.casefold() for x in context.args] != ["согласен"]:
        await update.effective_message.reply_text(
            "Для согласия на локальное чтение MRZ: /mrzconsent СОГЛАСЕН."
        )
        return
    if not intake.passport_record(factory, chat_id):
        await update.effective_message.reply_text(
            "Нет сохранённого документа. Проверь /mycase."
        )
        return
    with factory() as db:
        db.execute(
            "INSERT INTO passport_local_ocr_consents(chat_id,version,consented_at) "
            "VALUES(?,?,?) ON CONFLICT(chat_id) DO UPDATE SET "
            "version=excluded.version,consented_at=excluded.consented_at",
            (chat_id, CONSENT_VERSION, datetime.now(timezone.utc).isoformat())
        )
    await update.effective_message.reply_text(
        "✅ Согласие на локальное чтение MRZ зафиксировано. "
        "Теперь отправь /mrzcheck. Отмена: /mrzreset."
    )


async def reset(update, context, factory):
    if update.effective_chat.type != "private":
        return
    clear_consent(factory, update.effective_chat.id)
    await update.effective_message.reply_text(
        "✅ Согласие на распознавание отозвано. "
        "Сам паспорт можно удалить через /erasepassport."
    )
