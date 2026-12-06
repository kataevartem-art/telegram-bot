"""Process the existing encrypted passport LOCALLY for one permitted pilot user.

No passport bytes or full extracted fields are sent to OpenAI, TinyFish,
GitHub, public web servers or visa operators.
OCR is opt-in for this new purpose; no external booking is performed.
"""
import asyncio
import io
import json
import logging
import re
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from PIL import Image, ImageOps

import applicant_intake as intake
import applicant_cases as cases

LOG = logging.getLogger("visa_bot.passport_pilot")
Image.MAX_IMAGE_PIXELS = 24_000_000
MRZ_NOTICE = (
    "https://github.com/kataevartem-art/telegram-bot/"
    "blob/main/docs/one-passport-processing-pilot.md"
)
MRZ_PURPOSE_VERSION = "2026-12-06-mrz-pilot-v1"
MAX_SOURCE_BYTES = 7 * 1024 * 1024
MAX_ENCRYPTED_BYTES = 10 * 1024 * 1024


def init_db(factory):
    with factory() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS passport_mrz_consents (
              chat_id INTEGER PRIMARY KEY,
              version TEXT NOT NULL,
              consented_at TEXT NOT NULL
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS passport_mrz_drafts (
              chat_id INTEGER PRIMARY KEY,
              encrypted_json BLOB NOT NULL,
              passport_upload_at TEXT NOT NULL,
              created_at TEXT NOT NULL,
              confirmed_at TEXT
            )"""
        )


def _active_document(factory, chat_id):
    with factory() as conn:
        row = conn.execute(
            "SELECT path, uploaded_at, expires_at FROM encrypted_passports WHERE chat_id=?",
            (chat_id,)
        ).fetchone()
    if not row:
        return None
    try:
        if datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
            return None
        storage = Path(intake.config()["storage"]).resolve()
        path = Path(row["path"]).resolve()
        path.relative_to(storage)
        if not path.is_file() or path.stat().st_size > MAX_ENCRYPTED_BYTES:
            return None
    except (ValueError, OSError):
        return None
    return row


def _eligible(factory, chat_id):
    # Never silently enable this for public intake or other person's passport.
    if chat_id not in intake.allowed_users():
        return False, "Доступно только владельцу документа в закрытом пилоте."
    ready, why = intake.is_ready()
    if not ready:
        return False, "Защищённое хранилище недоступно: " + why
    if not intake.has_consent(factory, chat_id):
        return False, "Нет исходного согласия на хранение. Открой /apply."
    if not _active_document(factory, chat_id):
        return False, "Не найден действующий зашифрованный документ. Проверь /mycase."
    return True, ""


def _check_digit(text):
    total = 0
    weights = (7, 3, 1)
    for i, char in enumerate(text):
        if "0" <= char <= "9":
            n = ord(char) - 48
        elif "A" <= char <= "Z":
            n = ord(char) - 55
        elif char == "<":
            n = 0
        else:
            return None
        total += n * weights[i % 3]
    return str(total % 10)


def _decode_birth(raw):
    if not re.fullmatch(r"\d{6}", raw):
        return None
    yy, mm, dd = int(raw[:2]), int(raw[2:4]), int(raw[4:6])
    today = date.today()
    for century in (2000, 1900):
        try:
            result = date(century + yy, mm, dd)
        except ValueError:
            continue
        age = (today - result).days / 365.2425
        if 18 <= age <= 119:
            return result.isoformat()
    return None


def _decode_expiry(raw):
    if not re.fullmatch(r"\d{6}", raw):
        return None
    yy, mm, dd = int(raw[:2]), int(raw[2:4]), int(raw[4:6])
    for year in (2000 + yy, 2100 + yy):
        try:
            d = date(year, mm, dd)
        except ValueError:
            continue
        if year <= date.today().year + 20:
            return d.isoformat()
    return None


def parse_td3(first, second):
    """Require 2 ICAO TD3 MRZ lines, both 44 chars, with 3 valid check digits."""
    first = first.strip().upper()
    second = second.strip().upper()
    if len(first) != 44 or len(second) != 44 or not first.startswith("P<"):
        return None
    if not re.fullmatch(r"[A-Z0-9<]{44}", first + ""):
        return None
    if not re.fullmatch(r"[A-Z0-9<]{44}", second):
        return None
    if (second[9] != _check_digit(second[:9]) or
            second[19] != _check_digit(second[13:19]) or
            second[27] != _check_digit(second[21:27])):
        return None
    birth = _decode_birth(second[13:19])
    expiry = _decode_expiry(second[21:27])
    if not birth or not expiry or date.fromisoformat(expiry) < date.today():
        return None
    if not re.fullmatch(r"[A-Z]{3}", second[10:13]):
        return None
    pieces = first[5:].split("<<", 1)
    if len(pieces) != 2:
        return None
    surname = pieces[0].replace("<", " ").strip()
    given_names = pieces[1].replace("<", " ").strip()
    if not surname or not given_names:
        return None
    return {
        "issuing_country": first[2:5],
        "surname_latin": surname,
        "given_names_latin": given_names,
        "passport_number": second[:9].replace("<", ""),
        "nationality": second[10:13],
        "birth_date": birth,
        "sex": second[20],
        "expiry_date": expiry,
        "document_type": "P",
        "verified_by": "ICAO_TD3_BASIC_CHECK_DIGITS",
    }


def _mrz_from_text(text):
    candidates = []
    for line in text.splitlines():
        # OCR may insert spaces or punctuation; preserve only valid MRZ chars.
        normalized = re.sub(r"[^A-Z0-9<]", "", line.upper())
        if len(normalized) == 44:
            candidates.append(normalized)
    for i, line1 in enumerate(candidates):
        if not line1.startswith("P<"):
            continue
        for line2 in candidates[i + 1:i + 4]:
            found = parse_td3(line1, line2)
            if found:
                return found
    return None


def _image_from_raw(raw):
    if raw.startswith(b"%PDF-"):
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(raw)
        try:
            if len(doc) < 1:
                raise ValueError("Empty PDF")
            page = doc[0]
            try:
                w, h = page.get_size()
                if w <= 0 or h <= 0 or w * h > 25_000_000:
                    raise ValueError("Oversized PDF")
                bitmap = page.render(scale=min(2.0, (20_000_000 / (w * h)) ** 0.5))
                try:
                    img = bitmap.to_pil().copy()
                finally:
                    bitmap.close()
            finally:
                page.close()
        finally:
            doc.close()
    else:
        with Image.open(io.BytesIO(raw)) as source:
            if source.width * source.height > 24_000_000:
                raise ValueError("Oversized image")
            img = ImageOps.exif_transpose(source).copy()
    if img.width < 600 or img.height < 350:
        raise ValueError("Image resolution too low for MRZ")
    img.thumbnail((3600, 3600), Image.Resampling.LANCZOS)
    return ImageOps.autocontrast(ImageOps.grayscale(img))


def _tesseract(image, psm):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    process = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", str(psm),
         "-c", "tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<"],
        input=buffer.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=18, check=False,
    )
    if process.returncode != 0:
        return ""
    return process.stdout.decode("utf-8", errors="replace")


def recognize_mrz(raw):
    """Run entirely on the bot server, never use network OCR."""
    img = _image_from_raw(raw)
    for rotation in (0, 180):
        rotated = img if rotation == 0 else img.rotate(180, expand=True)
        height = rotated.height
        crops = [
            rotated.crop((0, int(height * .58), rotated.width, height)),
            rotated.crop((0, int(height * .38), rotated.width, height)),
        ]
        for crop in crops:
            for psm in (6, 11):
                parsed = _mrz_from_text(_tesseract(crop, psm))
                if parsed:
                    return parsed
    return None


def _redacted(parsed):
    passport = parsed["passport_number"]
    masked = "•" * max(0, len(passport) - 4) + passport[-4:]
    last = parsed["surname_latin"]
    visible_surname = last[:2] + "…" if len(last) > 2 else last[:1] + "…"
    return (
        f"Гражданство по MRZ: {parsed['nationality']}\n"
        f"Фамилия: {visible_surname}\n"
        f"Паспорт: {masked}\n"
        f"Год рождения: {parsed['birth_date'][:4]}\n"
        f"Год окончания: {parsed['expiry_date'][:4]}\n"
        "Контрольные цифры MRZ: ПРОШЛИ ПРОВЕРКУ"
    )


def _get_draft(factory, chat_id):
    row = _active_document(factory, chat_id)
    if not row:
        return None, None
    with factory() as conn:
        saved = conn.execute(
            "SELECT encrypted_json,passport_upload_at,confirmed_at "
            "FROM passport_mrz_drafts WHERE chat_id=?", (chat_id,)
        ).fetchone()
    if not saved or saved["passport_upload_at"] != row["uploaded_at"]:
        return row, None
    try:
        raw = Fernet(intake.config()["key"].encode("ascii")).decrypt(
            saved["encrypted_json"]
        )
        data = json.loads(raw)
    except (InvalidToken, ValueError, TypeError):
        return row, None
    return row, (data, saved["confirmed_at"])


async def prepare_cmd(update, context, factory):
    if update.effective_chat.type != "private":
        return
    chat_id = update.effective_chat.id
    valid, why = _eligible(factory, chat_id)
    if not valid:
        await update.effective_message.reply_text("🔒 " + why)
        return
    row, saved = _get_draft(factory, chat_id)
    case = cases.get_application(factory, chat_id)
    if saved:
        parsed, confirmed_at = saved
        status = ("Проверка владельцем: ПОДТВЕРЖДЕНА"
                  if confirmed_at else "Проверка владельцем: НЕ ПОДТВЕРЖДЕНА")
        await update.effective_message.reply_text(
            "🔐 Паспорт обработан внутри защищённого сервера.\n"
            + _redacted(parsed) + "\n"
            + status + "\n"
            + (f"Заявка: {case['destination_country']}\n" if case else
               "Выбор страны назначения: через /register Страна.\n")
            + "Подтверждение по собственному паспорту: /confirmprofile\n"
            "Это ещё не регистрация и не бронирование у визового оператора."
        )
        return
    await update.effective_message.reply_text(
        "🛂 ПОДГОТОВКА ОДНОГО ПАСПОРТА К ВИЗОВОЙ ЗАЯВКЕ\n"
        "Нашёл зашифрованный файл в твоём личном досье.\n"
        f"Хранение до: {row['expires_at'][:10]} (UTC).\n"
        "Для локального извлечения машиночитаемой зоны (MRZ) "
        "нужно отдельное согласие: это новая цель обработки.\n"
        f"Условия: {MRZ_NOTICE}\n"
        "OCR выполняется на самом сервере; паспорт не передаётся в ChatGPT, "
        "TinyFish или визовый центр. Данные результата будут зашифрованы, "
        "удалятся вместе с паспортом. Чат Telegram не E2E.\n"
        "Если согласен, отправь: /consentmrz СОГЛАСЕН\n"
        "Для выбора официального оператора: /register Страна."
    )


async def consent_mrz_cmd(update, context, factory):
    if update.effective_chat.type != "private":
        return
    valid, why = _eligible(factory, update.effective_chat.id)
    if not valid:
        await update.effective_message.reply_text("🔒 " + why)
        return
    if [a.casefold() for a in context.args] != ["согласен"]:
        await update.effective_message.reply_text(
            "Прочитай /preparepassport и уведомление. Затем отправь /consentmrz СОГЛАСЕН."
        )
        return
    chat_id = update.effective_chat.id
    row = _active_document(factory, chat_id)
    if row is None:
        await update.effective_message.reply_text("Документ уже удалён или срок хранения истёк.")
        return
    with factory() as conn:
        conn.execute(
            "INSERT INTO passport_mrz_consents(chat_id,version,consented_at) "
            "VALUES(?,?,?) ON CONFLICT(chat_id) DO UPDATE SET "
            "version=excluded.version,consented_at=excluded.consented_at",
            (chat_id, MRZ_PURPOSE_VERSION, datetime.now(timezone.utc).isoformat())
        )
    await update.effective_message.reply_text(
        "Согласие принято. Проверяю MRZ в зашифрованном файле локально."
    )
    try:
        encrypted = Path(row["path"]).read_bytes()
        if len(encrypted) > MAX_ENCRYPTED_BYTES:
            raise ValueError("Encrypted file too large")
        plaintext = Fernet(intake.config()["key"].encode("ascii")).decrypt(encrypted)
        try:
            parsed = await asyncio.wait_for(
                asyncio.to_thread(recognize_mrz, plaintext), timeout=150
            )
        finally:
            del plaintext
        if not parsed:
            await update.effective_message.reply_text(
                "MRZ автоматически не распознана с достаточной точностью. "
                "Документ никуда не отправлен; данные не сохранялись повторно. "
                "Возможно, нужен более чёткий снимок или ручная проверка. "
                "Пожалуйста, не присылай номер паспорта в текстовом чате."
            )
            return
        fresh = _active_document(factory, chat_id)
        if fresh is None or fresh["uploaded_at"] != row["uploaded_at"]:
            await update.effective_message.reply_text(
                "Файл был заменён во время распознавания. Перезапусти /preparepassport."
            )
            return
        cipher = Fernet(intake.config()["key"].encode("ascii"))
        sealed = cipher.encrypt(json.dumps(parsed, sort_keys=True).encode("utf-8"))
        with factory() as conn:
            conn.execute(
                "INSERT INTO passport_mrz_drafts("
                "chat_id,encrypted_json,passport_upload_at,created_at,confirmed_at)"
                " VALUES(?,?,?,?,NULL) ON CONFLICT(chat_id) DO UPDATE SET"
                " encrypted_json=excluded.encrypted_json,"
                " passport_upload_at=excluded.passport_upload_at,"
                " created_at=excluded.created_at,confirmed_at=NULL",
                (chat_id, sealed, row["uploaded_at"], datetime.now(timezone.utc).isoformat())
            )
        await update.effective_message.reply_text(
            "✅ MRZ распознана ЛОКАЛЬНО. ФИО/номер полностью не пересылаю.\n"
            + _redacted(parsed) + "\n\n"
            "Сравни сведения с документом. Три основные контрольные цифры "
            "проверены алгоритмом ICAO, но ошибка всё ещё возможна.\n"
            "Если совпадает, отправь /confirmprofile. "
            "Если не совпадает — не подтверждай, запроси ручную проверку.\n"
            "⚠️ Никаких данных пока не передавалось в визовые системы."
        )
    except Exception as exc:
        LOG.warning("Local passport OCR unavailable: %s", type(exc).__name__)
        await update.effective_message.reply_text(
            "Локальное распознавание сейчас не получилось. "
            "Исходный зашифрованный паспорт остаётся в хранилище. "
            "Повторно его загружать не нужно. Проверь /mycase."
        )


async def confirm_cmd(update, context, factory):
    if update.effective_chat.type != "private":
        return
    chat_id = update.effective_chat.id
    valid, why = _eligible(factory, chat_id)
    if not valid:
        await update.effective_message.reply_text("🔒 " + why)
        return
    _, record = _get_draft(factory, chat_id)
    if not record:
        await update.effective_message.reply_text(
            "Сначала выполни /preparepassport и /consentmrz СОГЛАСЕН."
        )
        return
    with factory() as conn:
        conn.execute(
            "UPDATE passport_mrz_drafts SET confirmed_at=? WHERE chat_id=?",
            (datetime.now(timezone.utc).isoformat(), chat_id)
        )
    case = cases.get_application(factory, chat_id)
    await update.effective_message.reply_text(
        "✅ Ты подтвердил распознанные поля по собственному паспорту.\n"
        + ("Направление заявки: " + case["destination_country"] + "\n"
           if case else "Далее выбери страну основной поездки: /register Страна.\n")
        + "Это готовность внутренней анкеты, НЕ официальная регистрация "
          "и НЕ бронирование. Операторы могут запрашивать подтверждение "
          "email/SMS, проверку личности, цель поездки и оплату."
    )


async def status_cmd(update, context, factory):
    if update.effective_chat.type != "private":
        return
    chat_id = update.effective_chat.id
    valid, why = _eligible(factory, chat_id)
    if not valid:
        await update.effective_message.reply_text("🔒 " + why)
        return
    _, draft = _get_draft(factory, chat_id)
    case = cases.get_application(factory, chat_id)
    if draft:
        parsed, approved = draft
        text = (
            "🔐 Черновик MRZ: " + ("ПОДТВЕРЖДЁН\n" if approved else "ЖДЁТ ПРОВЕРКИ\n")
            + _redacted(parsed) + "\n"
        )
    else:
        text = "🔐 Данные паспорта не извлечены. Начни с /preparepassport.\n"
    text += (
        "Заявка: " + case["destination_country"] + "\n" if case else
        "Заявка: ещё нет, нужна /register Страна.\n"
    )
    text += (
        "Официальный аккаунт/очередь: НЕ ПОДТВЕРЖДЕНЫ.\n"
        "Бронирование: НЕ ВЫПОЛНЕНО.\n"
        "Паспортные данные не отправлены оператору."
    )
    await update.effective_message.reply_text(text)


async def pilot_cmd(update, context, factory, aliases, countries):
    """Choose a real primary destination; never register randomly everywhere."""
    if update.effective_chat.type != "private":
        return
    valid, why = _eligible(factory, update.effective_chat.id)
    if not valid:
        await update.effective_message.reply_text("🔒 " + why)
        return
    chat_id = update.effective_chat.id
    raw = " ".join(context.args).casefold().strip()
    if not raw:
        await status_cmd(update, context, factory)
        await update.effective_message.reply_text(
            "Для одного реального визового направления отправь /pilot Италия "
            "(либо страну основной поездки). Не создавай заявления "
            "в странах, в которые поездка не планируется."
        )
        return
    country = aliases.get(raw)
    if country not in countries:
        await update.effective_message.reply_text(
            "Неизвестное направление. Список: /countries. "
            "Укажи только фактическую страну основной поездки."
        )
        return
    current = cases.get_application(factory, chat_id)
    if current and current["destination_country"] != country:
        await update.effective_message.reply_text(
            "Активная индивидуальная заявка уже есть на "
            + current["destination_country"]
            + ". Для корректировки сначала /cancelapplication. "
            "Паспорта повторно отправлять не нужно."
        )
        return
    if not current:
        current, _ = cases.register(factory, chat_id, country)
    _, record = _get_draft(factory, chat_id)
    profile_state = (
        "MRZ подтверждена владельцем" if record and record[1] else
        "MRZ распознана, но ожидает проверки через /confirmprofile"
        if record else
        "MRZ не извлечена; начни с /preparepassport"
    )
    provider, url = countries[country]
    await update.effective_message.reply_text(
        f"🧭 ПИЛОТ ОДНОЙ ВИЗОВОЙ ЗАЯВКИ\n"
        f"Внутренний номер: {current['application_id']}\n"
        f"Страна основной поездки: {country}\n"
        f"Оператор: {provider}\n"
        f"Паспорт: файл существует в защищённом хранилище\n"
        f"Поля: {profile_state}\n\n"
        f"Официальный портал: {url}\n"
        "Вход, SMS/email, CAPTCHA и оплата (если применимы) "
        "требуют участия заявителя.\n"
        "Подлинная регистрация/очередь у оператора: НЕ ПОДТВЕРЖДЕНЫ.\n"
        "Свободные слоты: НЕТ ПОДКЛЮЧЁННОГО ИСТОЧНИКА.\n"
        "Бронь: НЕ СОЗДАНА.\n\n"
        "После собственной регистрации можно отметить её: /accountdone. "
        "Это только твоя отметка, без внешней проверки."
    )


def purge(factory, chat_id):
    with factory() as conn:
        conn.execute("DELETE FROM passport_mrz_drafts WHERE chat_id=?", (chat_id,))
        conn.execute("DELETE FROM passport_mrz_consents WHERE chat_id=?", (chat_id,))


def purge_expired(factory):
    # Also purge drafts when the original passport has expired, changed, or been erased.
    with factory() as conn:
        stale = list(conn.execute(
            "SELECT d.chat_id FROM passport_mrz_drafts d "
            "LEFT JOIN encrypted_passports p ON p.chat_id=d.chat_id "
            "WHERE p.chat_id IS NULL OR p.uploaded_at!=d.passport_upload_at "
            "OR p.expires_at <= ?",
            (datetime.now(timezone.utc).isoformat(),)
        ))
        for row in stale:
            conn.execute("DELETE FROM passport_mrz_drafts WHERE chat_id=?", (row["chat_id"],))
            conn.execute("DELETE FROM passport_mrz_consents WHERE chat_id=?", (row["chat_id"],))
        conn.execute(
            "DELETE FROM passport_mrz_consents WHERE chat_id NOT IN "
            "(SELECT chat_id FROM encrypted_passports)"
        )
