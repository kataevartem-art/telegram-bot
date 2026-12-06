"""Self-service, non-document applicant registration inside Visa Slots Antalya.

This records only Telegram chat ID and destination country. It does NOT
register at any embassy or visa operator; no passport or identity data is read.
"""
import sqlite3
import uuid
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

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
        conn.execute("""CREATE TABLE IF NOT EXISTS visa_slot_windows(
            chat_id INTEGER PRIMARY KEY,
            earliest_day TEXT NOT NULL,
            latest_day TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS visa_provider_progress(
            chat_id INTEGER PRIMARY KEY,
            account_self_reported_at TEXT,
            waitlist_self_reported_at TEXT
        )""")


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


def get_progress(factory, chat_id):
    with factory() as conn:
        return conn.execute(
            "SELECT account_self_reported_at,waitlist_self_reported_at "
            "FROM visa_provider_progress WHERE chat_id=?", (chat_id,)
        ).fetchone()


def mark_progress(factory, chat_id, step):
    if step not in ("account", "waitlist"):
        raise ValueError("Unsupported self-reported provider step")
    now = datetime.now(timezone.utc).isoformat()
    with factory() as conn:
        exists = conn.execute(
            "SELECT 1 FROM visa_applications WHERE chat_id=?", (chat_id,)
        ).fetchone()
        if not exists:
            return False
        column = ("account_self_reported_at" if step == "account"
                  else "waitlist_self_reported_at")
        conn.execute(
            "INSERT OR IGNORE INTO visa_provider_progress(chat_id) VALUES(?)",
            (chat_id,)
        )
        conn.execute(
            f"UPDATE visa_provider_progress SET {column}=? WHERE chat_id=?",
            (now, chat_id)
        )
    return True


def clear_progress(factory, chat_id):
    with factory() as conn:
        return conn.execute(
            "DELETE FROM visa_provider_progress WHERE chat_id=?", (chat_id,)
        ).rowcount > 0


def _reported_status(progress, key, yes, no):
    if progress and progress[key]:
        return f"🟡 {yes}: ПОЛЬЗОВАТЕЛЬ СООБЩИЛ; НЕ ПРОВЕРЕНО"
    return f"⚪ {no}: НЕТ ПОДТВЕРЖДЕНИЯ"


async def provider_progress_cmd(update, context, factory, countries):
    if update.effective_chat.type != "private":
        return
    record = get_application(factory, update.effective_chat.id)
    if not record:
        await update.effective_message.reply_text(
            "Создай индивидуальную заявку: /register Италия."
        )
        return
    progress = get_progress(factory, update.effective_chat.id)
    country = record["destination_country"]
    provider, official_url = countries[country]
    await update.effective_message.reply_text(
        f"🧾 ОФИЦИАЛЬНЫЕ ЭТАПЫ — {country} ({provider})\n"
        f"Заявка Visa Slots Antalya: {record['application_id']}\n\n"
        + _reported_status(progress, "account_self_reported_at",
                           "Личный аккаунт у оператора", "Личный аккаунт у оператора")
        + "\n"
        + _reported_status(progress, "waitlist_self_reported_at",
                           "Официальная очередь", "Официальная очередь")
        + "\n"
        "❌ Бронирование через бота: НЕ ПОДКЛЮЧЕНО\n"
        "📡 Источник живых мест: НЕ ПОДКЛЮЧЁН\n\n"
        "1) Открой официальный портал: " + official_url + "\n"
        "2) Пройди регистрацию, проверки личности и встань в очередь, "
        "если она предусмотрена конкретным оператором.\n"
        "3) Если САМ создал аккаунт, отметь /accountdone. "
        "Если САМ встал в официальную очередь, отметь /waitlistdone.\n"
        "Сбросить отметки: /clearprogress.\n\n"
        "⚠️ Отметки записываются только С ТВОИХ СЛОВ и не доказывают "
        "регистрацию или бронь у оператора. Никакие пароли, номера "
        "паспортов, SMS-коды и подтверждения сюда присылать не нужно."
    )


async def mark_progress_cmd(update, context, factory, step):
    if update.effective_chat.type != "private":
        return
    ok = mark_progress(factory, update.effective_chat.id, step)
    if not ok:
        await update.effective_message.reply_text(
            "Активной заявки нет. Сначала /register Италия."
        )
        return
    step_name = ("создание личного аккаунта" if step == "account"
                 else "вступление в официальную очередь")
    await update.effective_message.reply_text(
        f"🟡 Отметила {step_name} — ИСКЛЮЧИТЕЛЬНО С ТВОИХ СЛОВ. "
        "Сервис не проверил и не выполнил это действие. "
        "Статус: /providerprogress. Сброс: /clearprogress."
    )


async def clear_progress_cmd(update, context, factory):
    if update.effective_chat.type != "private":
        return
    clear_progress(factory, update.effective_chat.id)
    await update.effective_message.reply_text(
        "✅ Личные отметки о регистрации и очереди сброшены. "
        "Действия на официальном сайте это НЕ отменяет. "
        "Проверить: /providerprogress."
    )




def get_slot_window(factory, chat_id):
    with factory() as conn:
        return conn.execute(
            "SELECT earliest_day,latest_day FROM visa_slot_windows WHERE chat_id=?",
            (chat_id,)
        ).fetchone()


def choose_slot_window(factory, chat_id, earliest, latest):
    with factory() as conn:
        if not conn.execute(
            "SELECT 1 FROM visa_applications WHERE chat_id=?", (chat_id,)
        ).fetchone():
            return False
        conn.execute(
            "INSERT INTO visa_slot_windows(chat_id,earliest_day,latest_day,updated_at)"
            " VALUES(?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET"
            " earliest_day=excluded.earliest_day,"
            " latest_day=excluded.latest_day,updated_at=excluded.updated_at",
            (chat_id, earliest, latest, datetime.now(timezone.utc).isoformat())
        )
    return True


def slot_date_allowed(factory, chat_id, slot_country, slot_day):
    """Apply only the applicant's own case-country date window, if one exists."""
    row = get_application(factory, chat_id)
    if not row or row["destination_country"] != slot_country:
        return True
    preference = get_slot_window(factory, chat_id)
    if not preference:
        return True
    return preference["earliest_day"] <= slot_day <= preference["latest_day"]


async def slotwindow_cmd(update, context, factory):
    if update.effective_chat.type != "private":
        return
    if len(context.args) != 2:
        await update.effective_message.reply_text(
            "Выбери диапазон дат ПОДАЧИ В ВИЗОВЫЙ ЦЕНТР (не дат поездки):\n"
            "/slotwindow 2027-02-01 2027-04-15\n"
            "Для сброса: /clearwindow.\n"
            "Даты сохраняются только внутри Visa Slots Antalya и "
            "не создают запись у оператора."
        )
        return
    try:
        from_day = date.fromisoformat(context.args[0])
        to_day = date.fromisoformat(context.args[1])
    except ValueError:
        await update.effective_message.reply_text(
            "Неверный формат. Пример: /slotwindow 2027-02-01 2027-04-15."
        )
        return
    today = datetime.now(ZoneInfo("Europe/Istanbul")).date()
    if from_day < today or to_day < from_day or (to_day - from_day).days > 365:
        await update.effective_message.reply_text(
            "Начальная дата не может быть в прошлом, конечная — раньше начальной; "
            "максимальный диапазон — 365 дней."
        )
        return
    if not choose_slot_window(factory, update.effective_chat.id,
                              from_day.isoformat(), to_day.isoformat()):
        await update.effective_message.reply_text(
            "Сначала создай заявку: /register Италия."
        )
        return
    await update.effective_message.reply_text(
        f"✅ Диапазон желаемой ПОДАЧИ: {from_day:%d.%m.%Y} — {to_day:%d.%m.%Y}.\n"
        "Если появится разрешённый источник настоящих слотов, "
        "бот не будет присылать уведомления по датам вне этого периода "
        "для выбранной страны заявки. Источник слотов сейчас не подключён.\n"
        "Изменить: /slotwindow ДАТА ДАТА · Сброс: /clearwindow."
    )


async def clearwindow_cmd(update, context, factory):
    if update.effective_chat.type != "private":
        return
    with factory() as conn:
        conn.execute(
            "DELETE FROM visa_slot_windows WHERE chat_id=?",
            (update.effective_chat.id,)
        )
    await update.effective_message.reply_text(
        "✅ Фильтр дат подачи удалён. Это не отменяет никакие записи у оператора."
    )

def cancel(factory, chat_id):
    with factory() as conn:
        conn.execute("DELETE FROM visa_provider_progress WHERE chat_id=?", (chat_id,))
        conn.execute("DELETE FROM visa_slot_windows WHERE chat_id=?", (chat_id,))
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
    progress = get_progress(factory, update.effective_chat.id)
    slot_window = get_slot_window(factory, update.effective_chat.id)
    window_text = (f"{slot_window['earliest_day']} — {slot_window['latest_day']}"
                   if slot_window else "не указан")
    account_note = (_reported_status(progress, "account_self_reported_at",
                                    "Аккаунт оператора", "Аккаунт оператора"))
    waitlist_note = (_reported_status(progress, "waitlist_self_reported_at",
                                     "Официальная очередь", "Официальная очередь"))
    await update.effective_message.reply_text(
        "📋 ТВОЯ ЗАЯВКА VISA SLOTS ANTALYA\n"
        f"Номер: {row['application_id']}\n"
        f"Страна: {country}\n"
        "📍 Анталья · 👤 1 заявитель\n"
        "✅ Внутренняя регистрация: СОЗДАНА\n"
        f"📅 Даты желаемой подачи: {window_text}\n"
        f"{account_note}\n"
        f"{waitlist_note}\n"
        "❌ Бронирование: НЕ ВЫПОЛНЕНО\n"
        "📡 Источник свободных мест: НЕ ПОДКЛЮЧЁН\n\n"
        f"Официальный портал: {url}\n"
        "Проверить официальные шаги: /providerprogress\n"
        "Указать желаемые даты подачи: /slotwindow ГГГГ-ММ-ДД ГГГГ-ММ-ДД\n"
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
