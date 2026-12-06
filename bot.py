#!/usr/bin/env python3
"""Telegram visa appointment alerts for Antalya-priority applicants.

The application does not scrape protected portals, bypass identification, or
claim it can book appointments. Real alerts require an authorised JSON feed.
"""
import asyncio
import hashlib
import logging
import os
import re
import sqlite3
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import httpx
from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, ContextTypes

LOG = logging.getLogger("visa_bot")
TZ = ZoneInfo("Europe/Istanbul")
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
FEED_URL = os.getenv("SLOTS_FEED_URL", "").strip()
FEED_KEY = os.getenv("SLOTS_FEED_BEARER", "").strip()
DB_PATH = os.getenv("DB_PATH", "./visa_slots.sqlite3")
CHECK_SECONDS = max(60, int(os.getenv("CHECK_EVERY_SECONDS", "300")))
COUNTRY_DATA = {
    "Франция": ("VFS Global", "https://visa.vfsglobal.com/tur/en/fra"),
    "Швейцария": ("VFS Global", "https://visa.vfsglobal.com/tur/en/che"),
    "Италия": ("iDATA", "https://www.idata.com.tr/ita/en"),
    "Бельгия": ("VFS Global", "https://visa.vfsglobal.com/tur/en/bel"),
}
# Cities refer to official visa application centres, not real slot availability.
# France jurisdiction for Antalya residence: Ankara/Gaziantep. Switzerland:
# Ankara/Istanbul, applicant should independently verify consular jurisdiction.
COUNTRY_CENTRES = {
    "Франция": ("Анкара", "Газиантеп"),
    "Швейцария": ("Анкара", "Стамбул"),
    "Италия": ("Анталья",),
    "Бельгия": ("Анталья",),
}
CITY_ALIASES = {
    "antalya": "Анталья", "анталья": "Анталья", "анталия": "Анталья",
    "ankara": "Анкара", "анкара": "Анкара",
    "gaziantep": "Газиантеп", "газиантеп": "Газиантеп",
    "istanbul": "Стамбул", "i̇stanbul": "Стамбул", "стамбул": "Стамбул",
}
ALIASES = {
    "все": "Все", "all": "Все", "any": "Все", "любая": "Все",
    "франция": "Франция", "france": "Франция", "fr": "Франция",
    "швейцария": "Швейцария", "switzerland": "Швейцария", "ch": "Швейцария",
    "италия": "Италия", "italy": "Италия", "it": "Италия",
    "бельгия": "Бельгия", "belgium": "Бельгия", "be": "Бельгия",
}
ALLOWED_HOSTS = ("idata.com.tr", "vfsglobal.com")
_last = {"time": "Не выполнялась", "result": "Источник реальных слотов не подключён"}
_lock = asyncio.Lock()

def ids_from_env(*names):
    found = set()
    for name in names:
        for val in re.split(r"[,;\s]+", os.getenv(name, "")):
            if val.strip().isdigit():
                found.add(int(val))
    return found

OWNER_IDS = ids_from_env("OWNER_IDS", "ALLOWED_USER_IDS")

def connection():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS subscriptions(
                chat_id INTEGER PRIMARY KEY, country TEXT NOT NULL DEFAULT 'Все',
                enabled INTEGER NOT NULL DEFAULT 1)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS admins(user_id INTEGER PRIMARY KEY)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS alerts_sent(
                chat_id INTEGER NOT NULL, slot_key TEXT NOT NULL,
                sent_at TEXT NOT NULL, PRIMARY KEY(chat_id, slot_key))
        """)

def admin(user_id):
    if user_id in OWNER_IDS:
        return True
    with connection() as conn:
        return conn.execute("SELECT 1 FROM admins WHERE user_id=?", (user_id,)).fetchone() is not None

def subscribe(chat_id):
    with connection() as conn:
        conn.execute(
            "INSERT INTO subscriptions(chat_id,country,enabled) VALUES(?,'Все',1) "
            "ON CONFLICT(chat_id) DO UPDATE SET enabled=1", (chat_id,))

def subscription(chat_id):
    with connection() as conn:
        return conn.execute(
            "SELECT country,enabled FROM subscriptions WHERE chat_id=?", (chat_id,)
        ).fetchone()

def safe_booking_url(url, country):
    fallback = COUNTRY_DATA[country][1]
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme == "https" and any(
            host == d or host.endswith("." + d) for d in ALLOWED_HOSTS
        ):
            return url
    except (ValueError, TypeError):
        pass
    return fallback

def normalise_slot(item):
    """Only accept feed entries explicitly attesting 2 adjacent appointments."""
    if not isinstance(item, dict):
        return None
    country = ALIASES.get(str(item.get("country", "")).casefold().strip())
    if country not in COUNTRY_DATA:
        return None
    city = CITY_ALIASES.get(str(item.get("city", "")).casefold().strip())
    if city not in COUNTRY_CENTRES[country]:
        return None
    if item.get("pair_available") is not True:
        return None
    day, clock = str(item.get("date", "")), str(item.get("time", ""))
    try:
        parsed_day = datetime.strptime(day, "%Y-%m-%d").date()
        datetime.strptime(clock, "%H:%M")
    except ValueError:
        return None
    if parsed_day < datetime.now(TZ).date():
        return None
    booking_url = safe_booking_url(str(item.get("booking_url", "")), country)
    provider = COUNTRY_DATA[country][0]
    unique = hashlib.sha256(
        f"{country}|{city}|{day}|{clock}|{booking_url}".encode("utf-8")
    ).hexdigest()
    return {
        "country": country, "city": city, "day": day, "time": clock,
        "url": booking_url, "provider": provider, "key": unique
    }

async def fetch_slots():
    if not FEED_URL:
        raise RuntimeError("Нет SLOTS_FEED_URL — реальные проверки не выполняются")
    parsed = urlparse(FEED_URL)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("SLOTS_FEED_URL должен быть HTTPS адресом доверенного источника")
    headers = {"Authorization": f"Bearer {FEED_KEY}"} if FEED_KEY else {}
    async with httpx.AsyncClient(timeout=25, follow_redirects=False) as client:
        response = await client.get(FEED_URL, headers=headers)
        response.raise_for_status()
        data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("slots"), list):
        raise ValueError("Неверный формат источника: ожидается {\"slots\": [...]}")
    return [slot for raw in data["slots"][:200] if (slot := normalise_slot(raw))]

async def run_check(app):
    async with _lock:
        now = datetime.now(TZ).strftime("%d.%m.%Y %H:%M")
        _last["time"] = now
        try:
            slots = await fetch_slots()
        except Exception as exc:
            _last["result"] = "Источник недоступен или не настроен"
            LOG.warning("Visa feed check failed: %s", type(exc).__name__)
            return _last["result"]
        with connection() as conn:
            subscribers = list(conn.execute(
                "SELECT chat_id,country FROM subscriptions WHERE enabled=1"
            ))
        sent = 0
        for slot in slots:
            for sub in subscribers:
                chat = sub["chat_id"]
                if sub["country"] not in ("Все", slot["country"]):
                    continue
                with connection() as conn:
                    exists = conn.execute(
                        "SELECT 1 FROM alerts_sent WHERE chat_id=? AND slot_key=?",
                        (chat, slot["key"])
                    ).fetchone()
                if exists:
                    continue
                msg = (
                    "🔔 ИСТОЧНИК СООБЩИЛ О СВОБОДНОЙ ЗАПИСИ\n"
                    f"🌍 {slot['country']} — {slot['provider']}\n"
                    f"📍 {slot['city']} · 👥 2 человека\n"
                    f"📅 {slot['day']} · 🕐 {slot['time']} (Турция)\n\n"
                    "Это предварительный сигнал, а не подтверждённая бронь. "
                    "Наличие проверяется на сайте оператора. "
                    "Проверки лица, CAPTCHA и оплату проходит сам заявитель."
                )
                button = InlineKeyboardMarkup([[
                    InlineKeyboardButton("Перейти к официальной записи", url=slot["url"])
                ]])
                try:
                    await app.bot.send_message(chat_id=chat, text=msg, reply_markup=button)
                except Exception as exc:
                    LOG.warning("Delivery failed for chat %s: %s", chat, type(exc).__name__)
                    continue
                with connection() as conn:
                    conn.execute(
                        "INSERT OR IGNORE INTO alerts_sent(chat_id,slot_key,sent_at) "
                        "VALUES(?,?,?)", (chat, slot["key"], now)
                    )
                sent += 1
        _last["result"] = f"Получено слотов на двоих: {len(slots)}; новых уведомлений: {sent}"
        return _last["result"]

async def job(context: ContextTypes.DEFAULT_TYPE):
    await run_check(context.application)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subscribe(update.effective_chat.id)
    await update.message.reply_text(
        "🇪🇺 Visa Slots Antalya\n\n"
        "✅ Подписка на уведомления включена.\n"
        "📍 Приоритет: Анталья · 👥 2 человека\n"
        "🌍 Франция, Швейцария, Италия, Бельгия.\n"
        "Франция и Швейцария: другие доступные центры по юрисдикции.\n\n"
        "⚠️ Реальные визовые слоты пока НЕ подключены. "
        "Сейчас это работающий Telegram-бот с подготовленной системой оповещений.\n\n"
        "Команды: /status /countries /country /links /check /id /help"
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "/start — включить уведомления\n"
        "/stop — отключить уведомления\n"
        "/status — состояние мониторинга\n"
        "/countries — список направлений\n"
        "/country Все — все направления\n"
        "/country Италия — выбрать страну (также Франция, Швейцария, Бельгия)\n"
        "/centres — доступные города подачи по странам\n"
        "/links — официальные ссылки\n"
        "/check — проверить подключённый источник\n"
        "/id — ваш цифровой Telegram ID\n"
        "Администратор: /testalert\n"
        "Владелец: /grantadmin ID, /revokeadmin ID\n\n"
        "Бот не обходит защиту визовых центров и пока не бронирует записи."
    )

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    sub = subscription(update.effective_chat.id)
    await update.message.reply_text(
        "📍 Приоритет: Анталья · 👥 2 заявителя\n"
        "Франция: Анкара/Газиантеп, Швейцария: Анкара/Стамбул\n"
        f"🌍 Страна: {sub['country'] if sub else 'Все'}\n"
        f"🔔 Подписка: {'включена' if sub and sub['enabled'] else 'выключена'}\n"
        f"📡 Реальный источник слотов: {'подключён' if FEED_URL else 'НЕ ПОДКЛЮЧЁН'}\n"
        f"🕒 Последняя проверка: {_last['time']}\n"
        f"Результат: {_last['result']}\n"
        f"Интервал проверок после подключения: {CHECK_SECONDS} сек."
    )

async def countries(update: Update, context: ContextTypes.DEFAULT_TYPE):
    entries = "\n".join(f"• {country} — {provider}" for country, (provider, _) in COUNTRY_DATA.items())
    await update.message.reply_text(
        "Направления, для которых подготовлен фильтр:\n" + entries +
        "\n\nИталия и Бельгия: Анталья. "
        "Франция: Анкара/Газиантеп. Швейцария: Анкара/Стамбул. "
        "Проверяйте консульскую юрисдикцию и допустимость подачи."
    )

async def choose_country(update: Update, context: ContextTypes.DEFAULT_TYPE):
    requested = " ".join(context.args).casefold().strip() or "все"
    country = ALIASES.get(requested)
    if not country:
        await update.message.reply_text(
            "Выбери: /country Все, /country Франция, /country Швейцария, "
            "/country Италия или /country Бельгия"
        )
        return
    subscribe(update.effective_chat.id)
    with connection() as conn:
        conn.execute("UPDATE subscriptions SET country=? WHERE chat_id=?",
                     (country, update.effective_chat.id))
    await update.message.reply_text(
        f"✅ Выбрано: {country}. Запись для двух человек. "
        "Города подачи: " + (
            "Анталья в приоритете, подходящие центры по странам."
            if country == "Все" else ", ".join(COUNTRY_CENTRES[country])
        )
    )

async def centres(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lines = ["📍 Центры подачи по четырём странам:"]
    for country, cities in COUNTRY_CENTRES.items():
        lines.append(f"{country}: {', '.join(cities)}")
    lines.append(
        "\nАнталья — приоритет там, где есть официальный центр. "
        "Выбор другого города зависит от консульской юрисдикции "
        "и места законного проживания заявителя."
    )
    await update.message.reply_text("\n".join(lines))


async def links(update: Update, context: ContextTypes.DEFAULT_TYPE):
    entries = "\n".join(
        f"{country}: {url}" for country, (_, url) in COUNTRY_DATA.items()
    )
    await update.message.reply_text(
        "Ссылки на официальных операторов/консульскую информацию:\n" +
        entries + "\n\nСсылка не означает наличие свободных мест."
    )

async def identity(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"Твой Telegram ID: {update.effective_user.id}"
    )

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with connection() as conn:
        conn.execute(
            "UPDATE subscriptions SET enabled=0 WHERE chat_id=?",
            (update.effective_chat.id,)
        )
    await update.message.reply_text("Уведомления выключены. /start — включить снова.")

async def check(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not FEED_URL:
        await update.message.reply_text(
            "⚠️ Источник реальных визовых слотов ещё не подключён. "
            "Проверять наличие записей сейчас нельзя."
        )
        return
    result = await run_check(context.application)
    await update.message.reply_text(result)

async def testalert(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin(update.effective_user.id):
        await update.message.reply_text(
            "Команда для администратора. Владелец указывает OWNER_IDS в Railway."
        )
        return
    await update.message.reply_text(
        "🧪 ТЕСТОВОЕ УВЕДОМЛЕНИЕ — НЕ РЕАЛЬНЫЙ СЛОТ.\n"
        "🇪🇺 Анталья · 2 человека\n✅ Telegram-уведомления работают."
    )

async def grantadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in OWNER_IDS:
        await update.message.reply_text("Только владелец может назначать администраторов.")
        return
    if len(context.args) != 1 or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /grantadmin 123456789")
        return
    user_id = int(context.args[0])
    with connection() as conn:
        conn.execute("INSERT OR IGNORE INTO admins(user_id) VALUES(?)", (user_id,))
    await update.message.reply_text(
        f"✅ Администратор {user_id} добавлен. "
        "Он должен сам открыть бота и отправить /start."
    )

async def revokeadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in OWNER_IDS:
        await update.message.reply_text("Только владелец может убрать администратора.")
        return
    if len(context.args) != 1 or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /revokeadmin 123456789")
        return
    with connection() as conn:
        conn.execute("DELETE FROM admins WHERE user_id=?", (int(context.args[0]),))
    await update.message.reply_text("Права администратора отозваны.")

async def configure_commands(app: Application):
    await app.bot.set_my_commands([
        BotCommand("start", "Включить уведомления"),
        BotCommand("status", "Состояние мониторинга"),
        BotCommand("countries", "Доступные направления"),
        BotCommand("centres", "Города подачи виз"),
        BotCommand("links", "Официальные сайты записи"),
        BotCommand("check", "Проверить наличие источника"),
        BotCommand("id", "Мой Telegram ID"),
        BotCommand("stop", "Отключить уведомления"),
        BotCommand("help", "Все команды"),
    ])

def main():
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if not TOKEN:
        raise SystemExit("TELEGRAM_BOT_TOKEN не задан в Railway Variables")
    init_db()
    # Restore owner notifications if Railway uses temporary disk storage.
    with connection() as conn:
        for owner_id in OWNER_IDS:
            conn.execute(
                "INSERT OR IGNORE INTO subscriptions(chat_id,country,enabled) "
                "VALUES(?,'Все',1)", (owner_id,)
            )
    app = Application.builder().token(TOKEN).post_init(configure_commands).build()
    commands = {
        "start": start, "help": help_cmd, "status": status, "countries": countries,
        "country": choose_country, "centres": centres, "links": links, "id": identity,
        "stop": stop, "check": check, "testalert": testalert,
        "grantadmin": grantadmin, "revokeadmin": revokeadmin,
    }
    for name, handler in commands.items():
        app.add_handler(CommandHandler(name, handler))
    if FEED_URL:
        app.job_queue.run_repeating(job, interval=CHECK_SECONDS, first=10)
    LOG.info("Starting Antalya visa alerts. Feed configured: %s. Owner IDs: %s",
             bool(FEED_URL), bool(OWNER_IDS))
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
