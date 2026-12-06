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
from datetime import date, datetime, time as dt_time
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import httpx
import applicant_intake as intake
import applicant_cases as cases
import booking_pilot as pilot
import passport_pilot as mrz_pilot
import official_schedule_reminders as bls_reminders
import visa_ai
from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

LOG = logging.getLogger("visa_bot")
TZ = ZoneInfo("Europe/Istanbul")
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
FEED_URL = os.getenv("SLOTS_FEED_URL", "").strip()
FEED_KEY = os.getenv("SLOTS_FEED_BEARER", "").strip()
DB_PATH = os.getenv("DB_PATH", "./visa_slots.sqlite3")
CHECK_SECONDS = max(60, int(os.getenv("CHECK_EVERY_SECONDS", "300")))
# Verified Schengen application routes with a submission point in Antalya.
# An official centre does NOT imply appointment availability or eligibility.
COUNTRY_DATA = {
    "Австрия": ("VFS Global", "https://visa.vfsglobal.com/tur/en/aut"),
    "Бельгия": ("VFS Global", "https://visa.vfsglobal.com/tur/en/bel"),
    "Болгария": ("VFS Global", "https://visa.vfsglobal.com/tur/en/bgr"),
    "Хорватия": ("VFS Global", "https://visa.vfsglobal.com/tur/en/hrv"),
    "Чехия": ("VFS Global", "https://visa.vfsglobal.com/tur/en/cze"),
    "Дания": ("VFS Global", "https://visa.vfsglobal.com/tur/en/dnk"),
    "Эстония": ("VFS Global", "https://visa.vfsglobal.com/tur/en/est"),
    "Финляндия": ("VFS Global", "https://visa.vfsglobal.com/tur/en/fin"),
    "Германия": ("iDATA", "https://www.idata.com.tr/deutsch/en"),
    "Греция": ("Kosmos Vize", "https://www.kosmosvize.com.tr/tr-tr/randevual"),
    "Исландия": ("VFS Global", "https://visa.vfsglobal.com/tur/en/dnk"),
    "Италия": ("iDATA", "https://it-tr-appointment.idata.com.tr/en"),
    "Латвия": ("VFS Global", "https://visa.vfsglobal.com/tur/en/lva"),
    "Литва": ("VFS Global", "https://visa.vfsglobal.com/tur/en/ltu"),
    "Люксембург": ("VFS Global", "https://visa.vfsglobal.com/tur/en/lux"),
    "Мальта": ("VFS Global", "https://visa.vfsglobal.com/tur/en/mlt"),
    "Нидерланды": ("VFS Global", "https://visa.vfsglobal.com/tur/en/nld"),
    "Норвегия": ("VFS Global", "https://visa.vfsglobal.com/tur/en/nor"),
    "Польша": ("VFS Global", "https://visa.vfsglobal.com/tur/en/pol"),
    "Словакия": ("BLS International", "https://www.blsslovakiavisa.com/turkey/ankara/"),
    "Словения": ("VFS Global", "https://visa.vfsglobal.com/tur/en/svn"),
    "Испания": ("BLS International", "https://turkey.blsspainvisa.com/istanbul/english/"),
    "Швеция": ("VFS Global", "https://visa.vfsglobal.com/tur/en/swe"),
}
COUNTRY_CENTRES = {country: ("Анталья",) for country in COUNTRY_DATA}
CITY_ALIASES = {"antalya": "Анталья", "анталья": "Анталья", "анталия": "Анталья"}
COUNTRY_CODES = {
    "Австрия": ("Austria", "aut", "at"),
    "Бельгия": ("Belgium", "bel", "be"),
    "Болгария": ("Bulgaria", "bgr", "bg"),
    "Хорватия": ("Croatia", "hrv", "hr"),
    "Чехия": ("Czechia", "Czech Republic", "cze", "cz"),
    "Дания": ("Denmark", "dnk", "dk"),
    "Эстония": ("Estonia", "est", "ee"),
    "Финляндия": ("Finland", "fin", "fi"),
    "Германия": ("Germany", "de"),
    "Греция": ("Greece", "gr"),
    "Исландия": ("Iceland", "isl", "is"),
    "Италия": ("Italy", "it"),
    "Латвия": ("Latvia", "lva", "lv"),
    "Литва": ("Lithuania", "ltu", "lt"),
    "Люксембург": ("Luxembourg", "lux", "lu"),
    "Мальта": ("Malta", "mlt", "mt"),
    "Нидерланды": ("Netherlands", "Holland", "nld", "nl"),
    "Норвегия": ("Norway", "nor", "no"),
    "Польша": ("Poland", "pol", "pl"),
    "Словакия": ("Slovakia", "svk", "sk"),
    "Словения": ("Slovenia", "svn", "si"),
    "Испания": ("Spain", "es"),
    "Швеция": ("Sweden", "swe", "se"),
}
ALIASES = {"все": "Все", "all": "Все", "any": "Все", "любая": "Все"}
for country, aliases in COUNTRY_CODES.items():
    ALIASES[country.casefold()] = country
    for alias in aliases:
        ALIASES[alias.casefold()] = country
# Official operators are always country-specific; never follow off-site booking links.
APPROVED_HOSTS = {
    "VFS Global": ("vfsglobal.com",),
    "iDATA": ("idata.com.tr",),
    "Kosmos Vize": ("kosmosvize.com.tr",),
    "BLS International": ("blsspainvisa.com", "blsslovakiavisa.com"),
}
WAITLISTS = {
    "Германия": {
        "label": "iDATA: обязательная очередь на шенген",
        "url": "https://idata.com.tr/deutsch/en/faqs",
        "note": "Зарегистрируйтесь в очереди iDATA. Когда назначат время, "
                "нужно подтвердить его в течение 48 часов.",
    },
    "Дания": {
        "label": "VFS: очередь с 17 ноября 2026",
        "url": "https://visa.vfsglobal.com/tur/en/dnk/news/waitlist-for-visa-appointments",
        "note": "Заявители на туристическую краткосрочную визу встают в очередь. "
                "VFS присылает письмо при выделении записи; подтверждение и "
                "оплата сервисного сбора требуются в течение 48 часов.",
    },
    "Швеция": {
        "label": "VFS: туристическая очередь с 25 ноября 2026",
        "url": "https://visa.vfsglobal.com/tur/en/swe/news/tourist-visa-appointments",
        "note": "Для туристической краткосрочной визы запишитесь в очередь. "
                "После письма от VFS даётся 48 часов на подтверждение и оплату.",
    },
    "Нидерланды": {
        "label": "VFS: очередь, если свободных мест нет",
        "url": "https://visa.vfsglobal.com/tur/en/nld/news/waitlist-system",
        "note": "Официальная система VFS позволяет зарегистрироваться в "
                "очереди, когда нет свободных дат.",
    },
    "Чехия": {
        "label": "VFS: очередь для отдельных категорий",
        "url": "https://visa.vfsglobal.com/tur/en/cze/news/waiting-list-process",
        "note": "Для определённых категорий заявок используется очередь. "
                "Точный срок ответа и подходящую категорию проверьте "
                "по письму и на сайте VFS.",
    },
    "Италия": {
        "label": "iDATA: отдельная запись для одного заявителя",
        "url": "https://it-tr-appointment.idata.com.tr/en/membership/register",
        "note": "Один взрослый заявитель создаёт личный кабинет и ищет "
                "индивидуальную запись. Не объединяйте заявки в группу. "
                "Подтверждение и оплату выполняет сам заявитель.",
    },
}

async def waitlists(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lines = [
        "📨 ОФИЦИАЛЬНЫЕ ОЧЕРЕДИ И ПРИГЛАШЕНИЯ НА ЗАПИСЬ",
        "📍 Анталья · 👤 Один заявитель на каждый Telegram-аккаунт",
        "",
        "Для нескольких стран доступ к записи организован через "
        "официальную очередь, а не поиск свободной даты в календаре. "
        "Каждый заявитель регистрируется самостоятельно.",
        "Зарегистрируйте нужного заявителя через официальный сайт "
        "и проверяйте электронную почту, включая папку «Спам».",
        "",
    ]
    keyboard = []
    for country, details in WAITLISTS.items():
        lines.append(f"• {country}: {details['label']}. {details['note']}")
        keyboard.append([InlineKeyboardButton(
            f"Инструкция: {country}", url=details["url"]
        )])
    lines.extend([
        "",
        "⚠️ Это официальные инструкции, НЕ подтверждение свободных слотов. "
        "Письма о назначении записи приходят непосредственно от визового "
        "оператора. Наш бот не читает вашу почту и не бронирует за вас.",
        "Заявление подают в страну реального основного назначения поездки.",
    ])
    await update.message.reply_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


APPOINTMENT_NOTES = {
    "Греция": "Kosmos Vize требует сначала заполнить индивидуальную визовую "
               "анкету, затем оформлять запись. Выбирай центр Антальи "
               "в консульском округе Измира; запись без анкеты недоступна. "
               "Работу сайта и наличие дат проверяй непосредственно у оператора.",
    "Италия": "Каждый заявитель регистрируется отдельно и оформляет "
               "одну индивидуальную запись в iDATA. Не создавайте групповую "
               "заявку. Логины, пароли и паспортные данные не пересылайте в бота.",
    "Испания": "BLS может потребовать распознавание лица. Каждому взрослому нужна отдельная запись.",
    "Дания": "Для некоторых типов виз действует очередь VFS; проверь условия перед записью.",
    "Германия": "Для некоторых категорий запись через очередь iDATA.",
    "Исландия": "Для Исландии запись проходит через датский VFS Global.",
    "Словакия": "Для ряда заявителей действуют отдельные правила записи через посольство.",
}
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
# Optional extra chat IDs restore non-owner subscribers on ephemeral Railway restarts.
SUBSCRIBER_IDS = ids_from_env("SUBSCRIBER_IDS")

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
        provider = COUNTRY_DATA[country][0]
        permitted_hosts = APPROVED_HOSTS[provider]
        # BLS operates different official systems for Spain and Slovakia.
        if country == "Испания":
            permitted_hosts = ("blsspainvisa.com",)
        elif country == "Словакия":
            permitted_hosts = ("blsslovakiavisa.com",)
        if parsed.scheme == "https" and any(
            host == name or host.endswith("." + name) for name in permitted_hosts
        ):
            return url
    except (ValueError, TypeError):
        pass
    return fallback

def normalise_slot(item):
    """Accept verified availability for at least one individual applicant."""
    if not isinstance(item, dict):
        return None
    country = ALIASES.get(str(item.get("country", "")).casefold().strip())
    if country not in COUNTRY_DATA:
        return None
    city = CITY_ALIASES.get(str(item.get("city", "")).casefold().strip())
    if city not in COUNTRY_CENTRES[country]:
        return None
    count = item.get("available_count")
    count_valid = type(count) is int and count >= 1
    # Also support a single-appointment boolean and legacy group feeds.
    # Do not mistake an absent flag, a string or bool-as-integer for availability.
    if not (item.get("available") is True or count_valid
            or item.get("pair_available") is True):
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
        "url": booking_url, "provider": provider, "key": unique,
        "available_count": count if count_valid else None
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
                if not cases.slot_date_allowed(connection, chat, slot["country"], slot["day"]):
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
                    f"📍 {slot['city']} · 👤 Индивидуальная запись\n"
                    f"📅 {slot['day']} · 🕐 {slot['time']} (Турция)\n"
                    + (f"Источник показывает мест: {slot['available_count']}\n"
                       if slot["available_count"] is not None else "")
                    + "\nЭто предварительный сигнал, НЕ бронь. "
                    "Каждый подписчик записывается самостоятельно: одно место "
                    "может достаться только одному человеку. Личные проверки "
                    "и оплату выполняет сам заявитель."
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
        _last["result"] = f"Получено вариантов индивидуальной записи: {len(slots)}; уведомлений: {sent}"
        return _last["result"]

async def job(context: ContextTypes.DEFAULT_TYPE):
    await run_check(context.application)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subscribe(update.effective_chat.id)
    await update.message.reply_text(
        "🇪🇺 Visa Slots Antalya\n\n"
        "✅ Подписка включена.\n"
        "📍 Только Анталья · 👤 1 заявитель на аккаунт\n"
        "📱 Каждый человек нажимает /start со своего Telegram-аккаунта.\n"
        f"🌍 {len(COUNTRY_DATA)} направления Шенгена с подтверждённым пунктом подачи.\n\n"
        "🗓 /book — открыть официальную запись по любой стране.\n"
        "🇪🇸 /spainreminders — напоминания о плановых публикациях BLS.\n"
        "🤖 /ask Вопрос — GPT-консультант по визам.\n"
        "📝 /register Италия — создать индивидуальную заявку в сервисе.\n"
        "🧭 /visapilot — запустить опыт с уже загруженным паспортом.\n"
        "🛂 /preparepassport — обработать сохранённый паспорт внутри сервера.\n"
        "🧾 /providerprogress — ручные отметки регистрации у оператора.\n"
        "📋 /application — посмотреть заявку и статус записи.\n"
        "📅 /slotwindow — задать подходящие даты подачи.\n"
        "📨 /waitlists — действующие официальные очереди.\n"
        "🗂 /apply — защищённое досье (после настройки оператором).\n"
        "🔎 /countries — все направления.\n"
        "⚠️ Текстовые вопросы GPT передаются в OpenAI. Не пишите паспортные "
        "номера, контакты и платёжные реквизиты в сообщениях.\n"
        "⚠️ Данные о свободных датах ЕЩЁ НЕ ПОДКЛЮЧЕНЫ. "
        "Бот не регистрирует в очередях, не бронирует "
        "и не обходит проверки сайтов."
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "/start — индивидуальная подписка с отдельного аккаунта\n"
        "/ask Вопрос — задать вопрос GPT по визам, без персональных данных\n"
        "/stop — отключить уведомления\n"
        "/status — состояние мониторинга\n"
        "/countries — список стран Шенгена с подачей в Анталье\n"
        "/country Все — получать сигналы по всем странам\n"
        "/country Италия — выбрать одну страну\n"
        "/book — ссылки на запись с кнопками\n"
        "/waitlists — официальные очереди ожидания\n"
        "/spainreminders — напоминания BLS (1 и 16 числа)\n"
        "/stopspainreminders — выключить напоминания\n"
        "/apply — подготовить индивидуальное досье\n"
        "/register Италия — зарегистрировать заявку в нашем сервисе\n"
        "/application — номер заявки и статус внешней регистрации\n"
        "/visapilot — проверить сохранённый паспорт для одной заявки\n"
        "/pilotconsent СОГЛАСЕН — согласие на индивидуальный пилот\n"
        "/pilotstatus — статус пилотного бронирования\n"
        "/preparepassport — новая цель: локальное распознавание существующего паспорта\n"
        "/consentmrz СОГЛАСЕН — отдельное согласие на распознавание MRZ\n"
        "/confirmprofile — проверить и подтвердить черновик паспортных полей\n"
        "/mrzstatus — состояние зашифрованного черновика\n"
        "/pilotcancel — отменить пилот, не удаляя паспорт\n"
        "/slotwindow ГГГГ-ММ-ДД ГГГГ-ММ-ДД — желаемый период подачи\n"
        "/clearwindow — снять фильтр периода подачи\n"
        "/providerprogress — этапы личной регистрации и официальной очереди\n"
        "/accountdone — отметить созданный тобой аккаунт оператора\n"
        "/waitlistdone — отметить твоё вступление в официальную очередь\n"
        "/clearprogress — удалить личные отметки об этих этапах\n"
        "/cancelapplication — удалить заявку из сервиса\n"
        "/mycase — статус и срок хранения паспорта\n"
        "/erasepassport — удалить паспорт и согласие\n"
        "/book Италия — открыть ссылку для конкретной страны\n"
        "/centres — центры подачи\n"
        "/links — официальные сайты\n"
        "/check — проверить подключённый источник (если есть)\n"
        "/id — Telegram ID\n"
        "Администратор: /testalert\n"
        "Владелец: /grantadmin ID, /revokeadmin ID\n\n"
        "Визу следует оформлять в страну реальной основной поездки. "
        "Бот не обходит CAPTCHA, биометрию и другие проверки."
    )

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    sub = subscription(update.effective_chat.id)
    country = sub["country"] if sub else "Все"
    if country not in COUNTRY_DATA and country != "Все":
        country = "Все"
    await update.message.reply_text(
        f"📍 Анталья · 👤 1 заявитель · 🌍 {len(COUNTRY_DATA)} направлений\n"
        f"🔔 Подписка: {'включена' if sub and sub['enabled'] else 'выключена'}\n"
        f"Страна: {country}\n"
        f"📡 Источник реальных слотов: {'подключён' if FEED_URL else 'НЕ ПОДКЛЮЧЁН'}\n"
        f"🕒 Последняя проверка: {_last['time']}\n"
        f"Результат: {_last['result']}\n"
        f"Интервал после подключения: {CHECK_SECONDS} сек.\n"
        "➡️ Для самостоятельной записи используй /book"
    )

async def countries(update: Update, context: ContextTypes.DEFAULT_TYPE):
    entries = "\n".join(
        f"• {country} — {provider}" for country, (provider, _) in COUNTRY_DATA.items()
    )
    await update.message.reply_text(
        f"🇪🇺 {len(COUNTRY_DATA)} стран с подтверждённой подачей в Анталье:\n" + entries +
        "\n\nЭто НЕ означает наличие свободных дат. "
        "Подавайте заявление только в страну основной поездки. "
        "Некоторые центры ограничивают категории и консульскую юрисдикцию. "
        "Официальная запись: /book"
    )

async def choose_country(update: Update, context: ContextTypes.DEFAULT_TYPE):
    requested = " ".join(context.args).casefold().strip() or "все"
    country = ALIASES.get(requested)
    if not country:
        await update.message.reply_text(
            "Неизвестная страна. Отправь /countries или /country Все."
        )
        return
    subscribe(update.effective_chat.id)
    with connection() as conn:
        conn.execute("UPDATE subscriptions SET country=? WHERE chat_id=?",
                     (country, update.effective_chat.id))
    await update.message.reply_text(
        f"✅ Личный фильтр: {country}. Анталья · 1 заявитель.\n"
        "Открой официальную запись: /book"
    )

async def centres(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"📍 Анталья — подтверждённая точка подачи для {len(COUNTRY_DATA)} направлений.\n"
        "Визовые операторы: VFS Global, iDATA, Kosmos Vize, BLS International.\n"
        "Наличие офиса не гарантирует конкретную категорию визы, свободное место "
        "или право подачи независимо от адреса проживания. /book — запись."
    )


async def links(update: Update, context: ContextTypes.DEFAULT_TYPE):
    entries = "\n".join(f"{name}: {url}" for name, (_, url) in COUNTRY_DATA.items())
    await update.message.reply_text(
        "Официальные страницы оператора по каждой стране:\n"
        + entries + "\n\nОткрытие сайта не означает наличия свободной записи."
    )


async def book(update: Update, context: ContextTypes.DEFAULT_TYPE):
    requested = " ".join(context.args).casefold().strip()
    if requested:
        country = ALIASES.get(requested)
        if country not in COUNTRY_DATA:
            await update.message.reply_text("Страна не найдена. Отправь /countries или /book.")
            return
        provider, url = COUNTRY_DATA[country]
        caveat = APPOINTMENT_NOTES.get(country, "")
        await update.message.reply_text(
            f"🌍 {country} · 📍 Анталья · 👤 1 заявитель\n"
            f"Оператор: {provider}\n"
            "Нажми ниже, чтобы перейти на официальный сайт и проверить запись.\n"
            "Бот НЕ забронировал время. Подтверждение личности, регистрацию "
            "и оплату выполняете самостоятельно.\n"
            + (f"\n⚠️ {caveat}\n" if caveat else ""),
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(f"Запись — {country}", url=url)
            ]]),
        )
        return
    countries = list(COUNTRY_DATA.items())
    keyboard = [
        [
            InlineKeyboardButton(country, url=url)
            for country, (_, url) in countries[index:index + 2]
        ]
        for index in range(0, len(countries), 2)
    ]
    await update.message.reply_text(
        "🇪🇺 Выбери страну для подачи в Анталье.\n"
        "Кнопки ведут на официальные сайты визовых операторов, "
        "где можно проверить доступность и оформить запись.\n\n"
        "⚠️ Это не автоматическая бронь и не подтверждение наличия слотов. "
        "Каждый человек оформляет отдельную запись со своего аккаунта. "
        "Одно свободное место не означает две записи. "
        "Выбирай страну реальной основной поездки.",
        reply_markup=InlineKeyboardMarkup(keyboard),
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
        "🇪🇺 Анталья · 1 заявитель на аккаунт\n✅ Telegram-уведомления работают."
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

async def register_application(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cases.register_cmd(update, context, connection, ALIASES, COUNTRY_DATA)


async def slotwindow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cases.slotwindow_cmd(update, context, connection)


async def clear_slotwindow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cases.clearwindow_cmd(update, context, connection)


async def application_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cases.application_cmd(update, context, connection, COUNTRY_DATA)


async def cancel_application(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cases.cancel_cmd(update, context, connection)


async def external_provider_progress(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cases.provider_progress_cmd(update, context, connection, COUNTRY_DATA)


async def report_provider_account(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cases.mark_progress_cmd(update, context, connection, "account")


async def report_provider_waitlist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cases.mark_progress_cmd(update, context, connection, "waitlist")


async def clear_provider_progress(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cases.clear_progress_cmd(update, context, connection)


async def prepare_existing_passport(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mrz_pilot.prepare_cmd(update, context, connection)


async def consent_for_mrz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mrz_pilot.consent_mrz_cmd(update, context, connection)


async def confirm_extracted_profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mrz_pilot.confirm_cmd(update, context, connection)


async def local_mrz_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mrz_pilot.status_cmd(update, context, connection)


async def visa_pilot_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await pilot.pilot_start(update, context, connection, COUNTRY_DATA)


async def visa_pilot_consent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await pilot.pilot_consent(update, context, connection)


async def visa_pilot_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await pilot.pilot_status(update, context, connection, COUNTRY_DATA)


async def visa_pilot_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await pilot.pilot_cancel(update, context, connection)


async def spain_reminders_enable(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await bls_reminders.enable(update, context, connection)


async def spain_reminders_disable(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await bls_reminders.disable(update, context, connection)


async def bls_reminder_job(context: ContextTypes.DEFAULT_TYPE):
    try:
        count = await bls_reminders.send_scheduled_reminders(
            context.application, connection
        )
        if count:
            LOG.info("BLS calendar reminders sent: %s", count)
    except Exception:
        LOG.exception("Unable to send schedule reminders")


async def begin_application(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await intake.apply(update, context, connection)


async def accept_privacy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await intake.consent(update, context, connection)


async def passport_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await intake.passport_upload(update, context, connection)


async def mycase(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await intake.mycase(update, context, connection)


async def erasepassport(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != "private":
        return
    mrz_pilot.purge(connection, update.effective_chat.id)
    await intake.erasepassport(update, context, connection)


async def ask_ai(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Answer text-only questions; never forward passport files to OpenAI."""
    if not update.effective_message or not update.effective_user:
        return
    if not update.effective_chat or update.effective_chat.type != "private":
        await update.effective_message.reply_text(
            "Для общения с GPT напишите боту в личные сообщения."
        )
        return
    message = update.effective_message
    question = message.text or ""
    if question.startswith("/ask"):
        question = question.partition(" ")[2]
    answer = await visa_ai.reply(question, update.effective_user.id)
    await message.reply_text(answer)


async def cleanup_passports(context: ContextTypes.DEFAULT_TYPE):
    try:
        n = intake.expire_old_documents(connection)
        mrz_pilot.purge_expired(connection)
        if n:
            LOG.info("Purged expired encrypted applicant documents: %s", n)
    except Exception:
        LOG.exception("Unable to purge expired applicant documents")


async def configure_commands(app: Application):
    await app.bot.set_my_commands([
        BotCommand("start", "Включить уведомления"),
        BotCommand("ask", "Спросить GPT о визе"),
        BotCommand("status", "Состояние мониторинга"),
        BotCommand("countries", "Доступные направления"),
        BotCommand("centres", "Города подачи виз"),
        BotCommand("book", "Записаться на подачу"),
        BotCommand("waitlists", "Очереди ожидания записи"),
        BotCommand("spainreminders", "Напоминания BLS Испания"),
        BotCommand("stopspainreminders", "Отменить напоминания BLS"),
        BotCommand("apply", "Защищённое досье заявителя"),
        BotCommand("register", "Создать индивидуальную заявку"),
        BotCommand("application", "Состояние моей заявки"),
        BotCommand("visapilot", "Проба с моим сохранённым паспортом"),
        BotCommand("preparepassport", "Локально обработать уже загруженный паспорт"),
        BotCommand("consentmrz", "Согласие на MRZ-распознавание"),
        BotCommand("confirmprofile", "Подтвердить данные паспорта"),
        BotCommand("mrzstatus", "Статус локального распознавания"),
        BotCommand("pilotconsent", "Подтверждение личного визового пилота"),
        BotCommand("pilotstatus", "Статус пробного бронирования"),
        BotCommand("pilotcancel", "Отменить пилот"),
        BotCommand("slotwindow", "Период желаемой подачи на визу"),
        BotCommand("clearwindow", "Сбросить фильтр дат"),
        BotCommand("providerprogress", "Мои этапы у визового оператора"),
        BotCommand("accountdone", "Я сам зарегистрировался у оператора"),
        BotCommand("waitlistdone", "Я сам вступил в официальную очередь"),
        BotCommand("clearprogress", "Сбросить мои отметки"),
        BotCommand("cancelapplication", "Удалить заявку"),
        BotCommand("mycase", "Состояние досье"),
        BotCommand("erasepassport", "Удалить данные паспорта"),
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
    intake.init_db(connection)
    cases.init_db(connection)
    pilot.init_db(connection)
    mrz_pilot.init_db(connection)
    bls_reminders.init_db(connection)
    # Restore owner notifications if Railway uses temporary disk storage.
    with connection() as conn:
        valid_countries = list(COUNTRY_DATA) + ["Все"]
        placeholders = ",".join("?" for _ in valid_countries)
        conn.execute(
            f"UPDATE subscriptions SET country='Все' WHERE country NOT IN ({placeholders})",
            valid_countries,
        )
        for chat_id in OWNER_IDS | SUBSCRIBER_IDS:
            conn.execute(
                "INSERT OR IGNORE INTO subscriptions(chat_id,country,enabled) "
                "VALUES(?,'Все',1)", (chat_id,)
            )
    app = Application.builder().token(TOKEN).post_init(configure_commands).build()
    commands = {
        "start": start, "help": help_cmd, "ask": ask_ai,
        "status": status, "countries": countries,
        "country": choose_country, "centres": centres, "book": book,
        "waitlists": waitlists, "apply": begin_application,
        "preparepassport": prepare_existing_passport,
        "consentmrz": consent_for_mrz,
        "confirmprofile": confirm_extracted_profile,
        "mrzstatus": local_mrz_status,
        "spainreminders": spain_reminders_enable,
        "stopspainreminders": spain_reminders_disable,
        "register": register_application, "application": application_status,
        "visapilot": visa_pilot_start,
        "pilotconsent": visa_pilot_consent,
        "pilotstatus": visa_pilot_status,
        "pilotcancel": visa_pilot_cancel,
        "slotwindow": slotwindow, "clearwindow": clear_slotwindow,
        "providerprogress": external_provider_progress,
        "accountdone": report_provider_account,
        "waitlistdone": report_provider_waitlist,
        "clearprogress": clear_provider_progress,
        "cancelapplication": cancel_application,
        "consent": accept_privacy, "mycase": mycase,
        "erasepassport": erasepassport,
        "links": links, "id": identity,
        "stop": stop, "check": check, "testalert": testalert,
        "grantadmin": grantadmin, "revokeadmin": revokeadmin,
    }
    for name, handler in commands.items():
        app.add_handler(CommandHandler(name, handler))
    app.add_handler(MessageHandler(filters.Document.ALL | filters.PHOTO, passport_file))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, ask_ai))
    if FEED_URL:
        app.job_queue.run_repeating(job, interval=CHECK_SECONDS, first=10)
    app.job_queue.run_repeating(cleanup_passports, interval=3600, first=60)
    app.job_queue.run_daily(
        bls_reminder_job,
        time=dt_time(hour=8, minute=50, tzinfo=TZ),
        name="bls-spain-appointment-release-calendar"
    )
    LOG.info("Starting Antalya visa alerts. Feed configured: %s. Owner IDs: %s",
             bool(FEED_URL), bool(OWNER_IDS))
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
