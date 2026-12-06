"""Opt-in calendar reminders for the officially published BLS Spain release schedule.

This NEVER checks availability or books appointments.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

TZ = ZoneInfo("Europe/Istanbul")
BLS_OFFICIAL = "https://turkey.blsspainvisa.com/istanbul/english/"
RELEASE_DAYS = {1, 16}


def init_db(factory):
    with factory() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS bls_reminder_subscribers("
            "chat_id INTEGER PRIMARY KEY)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS bls_reminders_sent("
            "chat_id INTEGER NOT NULL, reminder_day TEXT NOT NULL, "
            "PRIMARY KEY(chat_id,reminder_day))"
        )


def subscribed(factory, chat_id):
    with factory() as conn:
        return bool(conn.execute(
            "SELECT 1 FROM bls_reminder_subscribers WHERE chat_id=?", (chat_id,)
        ).fetchone())


async def enable(update, context, factory):
    if update.effective_chat.type != "private":
        return
    with factory() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO bls_reminder_subscribers(chat_id) VALUES(?)",
            (update.effective_chat.id,)
        )
    await update.effective_message.reply_text(
        "✅ Напоминания BLS Испания включены. "
        "Согласно опубликованному расписанию BLS даты открытия записей — "
        "1 и 16 числа каждого месяца в 09:00 по Турции. "
        "Бот напомнит в 08:50, если работает в это время.\n\n"
        "⚠️ Это информация о плановом времени публикации, а НЕ найденные места "
        "и НЕ бронь. Запись выполняется самим заявителем на официальном сайте. "
        "Выбирай Испанию только если это основная страна поездки.\n"
        f"{BLS_OFFICIAL}\n"
        "Выключить: /stopspainreminders"
    )


async def disable(update, context, factory):
    if update.effective_chat.type != "private":
        return
    with factory() as conn:
        conn.execute(
            "DELETE FROM bls_reminder_subscribers WHERE chat_id=?",
            (update.effective_chat.id,)
        )
    await update.effective_message.reply_text(
        "🔕 Напоминания BLS Испания выключены."
    )


async def send_scheduled_reminders(app, factory, now=None):
    """Call at 08:50 Europe/Istanbul every day, idempotent per date/user."""
    now = now or datetime.now(TZ)
    if now.day not in RELEASE_DAYS:
        return 0
    day = now.strftime("%Y-%m-%d")
    with factory() as conn:
        subscribers = [r["chat_id"] for r in conn.execute(
            "SELECT chat_id FROM bls_reminder_subscribers"
        )]
    count = 0
    for chat_id in subscribers:
        with factory() as conn:
            if conn.execute(
                "SELECT 1 FROM bls_reminders_sent WHERE chat_id=? "
                "AND reminder_day=?", (chat_id, day)
            ).fetchone():
                continue
        try:
            await app.bot.send_message(
                chat_id=chat_id,
                text=(
                    "⏰ НАПОМИНАНИЕ: BLS ИСПАНИЯ\n"
                    "Согласно опубликованному расписанию BLS, "
                    "сегодня в 09:00 по Турции ожидается плановая публикация "
                    "визовых записей. Правила могут измениться.\n\n"
                    "❗ Мы НЕ проверяли наличие мест. Это НЕ сигнал "
                    "о свободном слоте и НЕ подтверждение брони. "
                    "Личное подтверждение и проверка лица обязательны "
                    "по правилам оператора.\n"
                    "Официальная запись: кнопка ниже.\n"
                    "Выключить напоминания: /stopspainreminders"
                ),
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("BLS Испания — официальный сайт",
                                         url=BLS_OFFICIAL)
                ]])
            )
        except Exception:
            # Delivery failures are not confirmations and will be retried next cycle.
            continue
        with factory() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO bls_reminders_sent(chat_id,reminder_day) "
                "VALUES(?,?)", (chat_id, day)
            )
        count += 1
    with factory() as conn:
        conn.execute(
            "DELETE FROM bls_reminders_sent WHERE reminder_day < ?",
            (now.replace(day=1).strftime("%Y-%m-%d"),)
        )
    return count
