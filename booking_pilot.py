"""A private ONE-APPLICANT booking pilot using an already encrypted passport.

This module never transmits passport material outside the Railway bot. It only
checks that the existing encrypted file can be decrypted locally. External
registrations, waitlists and booking require a provider-authorised workflow.
"""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
import applicant_cases as cases
import applicant_intake as intake


def init_db(factory):
    with factory() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS individual_booking_pilots(
            chat_id INTEGER PRIMARY KEY,
            application_id TEXT NOT NULL,
            destination_country TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            consented_at TEXT
        )""")


def _utcnow():
    return datetime.now(timezone.utc)


def encrypted_document_ready(factory, chat_id):
    """Only a yes/no check; decrypted contents never leave the bot process."""
    if not intake.allowed(chat_id):
        return False
    c = intake.config()
    if not c["key"]:
        return False
    with factory() as conn:
        record = conn.execute(
            "SELECT path,expires_at FROM encrypted_passports WHERE chat_id=?",
            (chat_id,)
        ).fetchone()
    if not record:
        return False
    try:
        if datetime.fromisoformat(record["expires_at"]) <= _utcnow():
            return False
        file_path = Path(record["path"]).resolve(strict=True)
        file_path.relative_to(Path(c["storage"]).resolve())
        raw = file_path.read_bytes()
        if not raw or len(raw) > (intake.MAX_DOCUMENT_SIZE * 4 // 3 + 4096):
            return False
        plaintext = Fernet(c["key"].encode("ascii")).decrypt(raw)
        return bool(plaintext and intake._valid_bytes(plaintext))
    except (OSError, ValueError, TypeError, UnicodeError, InvalidToken):
        return False


def get_pilot(factory, chat_id):
    with factory() as conn:
        return conn.execute(
            "SELECT application_id,destination_country,status,created_at,consented_at "
            "FROM individual_booking_pilots WHERE chat_id=?",
            (chat_id,)
        ).fetchone()


async def pilot_start(update, context, factory, countries):
    if update.effective_chat.type != "private":
        return
    chat_id = update.effective_chat.id
    if not intake.allowed(chat_id):
        await update.effective_message.reply_text(
            "Пробный запуск с существующим паспортом доступен только владельцу "
            "закрытого досье. Новые реальные паспорта сюда не присылай."
        )
        return
    application = cases.get_application(factory, chat_id)
    if not application:
        await update.effective_message.reply_text(
            "Существующий паспорт повторно отправлять НЕ нужно. "
            "Сначала укажи страну РЕАЛЬНОЙ основной поездки: /register Италия "
            "(вместо Италии выбери свою страну из /countries). "
            "Затем отправь /visapilot."
        )
        return
    country = application["destination_country"]
    provider, official_url = countries[country]
    if not encrypted_document_ready(factory, chat_id):
        await update.effective_message.reply_text(
            f"Страна: {country}. Существующий файл паспорта не найден, "
            "истёк срок хранения или проверка шифрования не прошла. "
            "Я не могу использовать документ для регистрации. "
            "Проверить состояние: /mycase. Не загружай паспорт повторно."
        )
        return
    now = _utcnow().isoformat()
    with factory() as conn:
        row = conn.execute(
            "SELECT application_id FROM individual_booking_pilots WHERE chat_id=?",
            (chat_id,)
        ).fetchone()
        if row and row["application_id"] != application["application_id"]:
            conn.execute(
                "DELETE FROM individual_booking_pilots WHERE chat_id=?", (chat_id,)
            )
        conn.execute(
            "INSERT OR IGNORE INTO individual_booking_pilots "
            "(chat_id,application_id,destination_country,status,created_at) "
            "VALUES(?,?,?,?,?)",
            (chat_id, application["application_id"], country, "AWAITING_PILOT_CONSENT", now)
        )
    await update.effective_message.reply_text(
        "🧭 ПИЛОТ: ОДИН ЗАЯВИТЕЛЬ / ОДИН СОХРАНЁННЫЙ ПАСПОРТ\n"
        f"Заявка сервиса: {application['application_id']}\n"
        f"Страна: {country}\n"
        f"Официальный оператор: {provider}\n"
        "✅ Зашифрованный паспорт НАЙДЕН и проверен внутри сервера.\n"
        "✅ Повторно загружать документ не требуется.\n\n"
        "Чтобы подтвердить именно этот пилотный процесс (проверку документа "
        "внутри сервиса и подготовку персональной записи), отправь "
        "/pilotconsent СОГЛАСЕН. Согласие не разрешает автоматически "
        "отправлять паспорт третьим лицам или проводить платёж.\n\n"
        "Официальный портал: " + official_url + "\n"
        "⚠️ Регистрация у оператора, просмотр доступных дат и бронирование "
        "пока НЕ завершены. Для них может потребоваться личный вход, "
        "SMS/CAPTCHA и разрешённая интеграция."
    )


async def pilot_consent(update, context, factory):
    if update.effective_chat.type != "private":
        return
    chat_id = update.effective_chat.id
    if not intake.allowed(chat_id):
        await update.effective_message.reply_text("У этого аккаунта нет доступа к закрытому пилоту.")
        return
    if [x.casefold() for x in context.args] != ["согласен"]:
        await update.effective_message.reply_text(
            "Для пилота с уже сохранённым паспортом прочитай /visapilot "
            "и отправь /pilotconsent СОГЛАСЕН."
        )
        return
    pilot = get_pilot(factory, chat_id)
    application = cases.get_application(factory, chat_id)
    if not pilot or not application or pilot["application_id"] != application["application_id"]:
        await update.effective_message.reply_text(
            "Сначала отправь /visapilot для выбранной страны основной поездки."
        )
        return
    if not encrypted_document_ready(factory, chat_id):
        await update.effective_message.reply_text(
            "Зашифрованный паспорт сейчас недоступен. Сначала проверь /mycase."
        )
        return
    with factory() as conn:
        conn.execute(
            "UPDATE individual_booking_pilots "
            "SET status='READY_FOR_OFFICIAL_PROVIDER_LOGIN',consented_at=? "
            "WHERE chat_id=?",
            (_utcnow().isoformat(), chat_id)
        )
    await update.effective_message.reply_text(
        "✅ Согласие на ПИЛОТ принято.\n"
        "Документ проверен внутри сервера, но не передавался третьим лицам.\n"
        "Далее нужен доступ к официальному аккаунту выбранного визового "
        "оператора — обычно с самостоятельным подтверждением почты/телефона "
        "и CAPTCHA. Мы не будем обходить его защиту.\n"
        "Статус и портал: /pilotstatus\n"
        "Отменить пилот: /pilotcancel"
    )


async def pilot_status(update, context, factory, countries):
    if update.effective_chat.type != "private":
        return
    chat_id = update.effective_chat.id
    p = get_pilot(factory, chat_id)
    if not p or not intake.allowed(chat_id):
        await update.effective_message.reply_text("Пилот пока не создан. Отправь /visapilot.")
        return
    country = p["destination_country"]
    if country not in countries:
        await update.effective_message.reply_text("Указанное направление больше не поддерживается.")
        return
    provider, url = countries[country]
    document = encrypted_document_ready(factory, chat_id)
    await update.effective_message.reply_text(
        "🧭 ПИЛОТ ВИЗОВОЙ ЗАПИСИ\n"
        f"Направление: {country} · {provider}\n"
        f"ID: {p['application_id']}\n"
        f"Паспорт внутри Railway: {'✅ ДОСТУПЕН' if document else '❌ НЕДОСТУПЕН'}\n"
        f"Согласие на пилот: {'✅ ПРИНЯТО' if p['consented_at'] else '⏳ НЕ ПОЛУЧЕНО'}\n"
        "Официальная регистрация: ⏳ НЕ ПОДТВЕРЖДЕНА\n"
        "Официальная очередь: ⏳ НЕ ПОДТВЕРЖДЕНА\n"
        "Реальная доступность слотов: ❌ НЕ ПОДКЛЮЧЕНА\n"
        "Подтверждённое бронирование: ❌ НЕТ\n\n"
        f"Официальный сайт: {url}\n"
        "Чтобы начать работу со входом оператора, требуется его разрешённый "
        "способ авторизации. Номер слота и подтверждение не выдумываем."
    )


async def pilot_cancel(update, context, factory):
    if update.effective_chat.type != "private":
        return
    with factory() as conn:
        conn.execute(
            "DELETE FROM individual_booking_pilots WHERE chat_id=?",
            (update.effective_chat.id,)
        )
    await update.effective_message.reply_text(
        "🗑 Пробный процесс закрыт. Сам паспорт и индивидуальная заявка "
        "не удалены. Чтобы удалить паспорт, используй /erasepassport."
    )
