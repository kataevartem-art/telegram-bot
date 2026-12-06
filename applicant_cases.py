"""Self-service, non-document applicant registration inside Visa Slots Antalya.

This records only Telegram chat ID and destination country. It does NOT
register at any embassy or visa operator; no passport or identity data is read.
"""
import sqlite3
import uuid
from datetime import datetime, timezone

APPLICATION_STAGE = "LOCAL_REGISTRATION"
PUBLIC_NOTICE = "https://visa-slots-antalya-web-production.up.railway.app/privacy"


def init_db(factory):
    with factory() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS visa_applications(
                chat_id INTEGER PRIMARY KEY,
                application_id TEXT UNIQUE NOT NULL,
                destination_country TEXT NOT NULL,
                processing_city TEXT NOT NULL DEFAULT 'Анталья',
                state TEXT NOT NULL DEFAULT 'LOCAL_REGISTRATION',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)


def get_application(factory, chat_id):
    with factory() as conn:
        return conn.execute(
            "SELECT application_id,destination_country,processing_city,state,"
            "created_at,updated_at FROM visa_applications WHERE chat_id=?",
            (chat_id,)
        ).fetchone()


def register(factory, chat_id, country):
    now = datetime.now(timezone.utc).isoformat()
    with factory() as conn:
        record = conn.execute(
            "SELECT application_id,destination_country FROM visa_applications "
            "WHERE chat_id=?", (chat_id,)
        ).fetchone()
        if record:
            return record, False
        application_id = "VSA-" + uuid.uuid4().hex[:12].upper()
        conn.execute(
            "INSERT INTO visa_applications(chat_id,application_id,destination_country,"
            "processing_city,state,created_at,updated_at) VALUES(?,? ,?,'Анталья',?,?,?)",
            (chat_id, application_id, country, APPLICATION_STAGE, now, now)
        )
        record = conn.execute(
            "SELECT application_id,destination_country FROM visa_applications "
            "WHERE chat_id=?", (chat_id,)
        ).fetchone()
    return record, True


def cancel(factory, chat_id):
    with factory() as conn:
        cur = conn.execute(
            "DELETE FROM visa_applications WHERE chat_id=?", (chat_id,)
        )
        return cur.rowcount == 1


async def register_cmd(update, context, factory, aliases, countries):
    if update.effective_chat.type != "private":
        await update.effective_message.reply_text(
            "Для создания индивидуальной заявки открой личный чат с ботом."
        )
        return
    raw = " ".join(context.args).casefold().strip()
    country = aliases.get(raw)
    if country not in countries:
        await update.effective_message.reply_text(
            "🗂 Создание индивидуальной заявки.\n"
            "Отправь /register Италия (или название страны основной поездки).\n"
            "Список стран: /countries.\n\n"
            "Здесь создаётся заявка только В НАШЕМ сервисе, "
            "а не регистрация в визовом центре. Паспорт пока не нужен.\n"
            f"Обработка Telegram ID и выбора страны: {PUBLIC_NOTICE}"
        )
        return
    record, created = register(factory, update.effective_chat.id, country)
    if not created:
        await update.effective_message.reply_text(
            f"📋 Заявка {record['application_id']} уже создана.\n"
            f"Страна: {record['destination_country']}.\n"
            "Один Telegram-аккаунт — одна активная заявка. "
            "Сначала /cancelapplication, если хочешь изменить страну.\n"
            "Состояние: /application"
        )
        return
    await update.effective_message.reply_text(
        f"✅ ТВОЯ ЗАЯВКА В VISA SLOTS ANTALYA СОЗДАНА\n"
        f"Номер: {record['application_id']}\n"
        f"Страна: {country}\n"
        "Город подачи: Анталья\n"
        "👤 Один заявитель\n\n"
        "⚠️ Это ВНУТРЕННЯЯ регистрация, а не запись в консульство.\n"
        "Автоматическая регистрация/очередь/бронирование у оператора "
        "НЕ ПОДКЛЮЧЕНЫ. Для получения слота нужно подтверждение "
        "официального визового оператора.\n"
        "Статус: /application · Отменить: /cancelapplication\n"
        f"Конфиденциальность: {PUBLIC_NOTICE}"
    )


async def application_cmd(update, context, factory, countries):
    if update.effective_chat.type != "private":
        return
    row = get_application(factory, update.effective_chat.id)
    if not row:
        await update.effective_message.reply_text(
            "📋 Активной заявки пока нет. Создай: /register Италия\n"
            "Паспорт для регистрации внутри сервиса не требуется."
        )
        return
    country = row["destination_country"]
    url = countries.get(country, ("", ""))[1]
    await update.effective_message.reply_text(
        "📋 ТВОЯ ЗАЯВКА VISA SLOTS ANTALYA\n"
        f"Номер: {row['application_id']}\n"
        f"Страна: {country}\n"
        "📍 Анталья · 👤 1 заявитель\n"
        "✅ Внутренняя регистрация: СОЗДАНА\n"
        "❌ Учётная запись у визового оператора: НЕ СОЗДАНА\n"
        "❌ Официальная очередь: НЕ ПОДКЛЮЧЕНА\n"
        "❌ Бронирование: НЕ ВЫПОЛНЕНО\n"
        "📡 Источник свободных мест: НЕ ПОДКЛЮЧЁН\n\n"
        f"Официальный портал: {url}\n"
        "Чтобы удалить заявку: /cancelapplication\n"
        "Обращайся в страну реального основного назначения поездки."
    )


async def cancel_cmd(update, context, factory):
    if update.effective_chat.type != "private":
        return
    deleted = cancel(factory, update.effective_chat.id)
    await update.effective_message.reply_text(
        "🗑 Внутренняя заявка удалена из Visa Slots Antalya. "
        "Сохранённые паспортные данные, если были загружены отдельно, "
        "удаляются командой /erasepassport."
        if deleted else
        "Нет активной заявки внутри сервиса. Для начала: /register Италия."
    )
