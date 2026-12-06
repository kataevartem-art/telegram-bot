"""Text-only, rate-limited OpenAI help for the Visa Slots Antalya Telegram bot.

Documents, passport scans and applicant data are never passed to this module.
It is intentionally stateless: no chat transcripts are saved by this app.
"""
import logging
import os
import re
import time
from collections import defaultdict, deque

import httpx

LOG = logging.getLogger("visa_bot.ai")
WINDOW_SECONDS = 3600
USER_LIMIT = 12
GLOBAL_LIMIT = 250
MAX_QUESTION = 1400
MAX_ANSWER = 3500
_user_requests = defaultdict(deque)
_all_requests = deque()

VISA_INSTRUCTIONS = (
    "Ты виртуальный консультант Visa Slots Antalya. Отвечай по-русски, "
    "если пользователь не просит другой язык. Помогай с информацией о "
    "шенгенских визах, подготовке документов, записи на подачу и "
    "официальных процедурах подачи из Турции. "
    "Не выдумывай свободные даты, тарифы, требования, сроки, успешные "
    "регистрации или бронирования. Если нет проверки реального времени, "
    "прямо скажи об этом и предложи проверку на официальном сайте. "
    "Бот не оформляет визы, не подтверждает бронирования, "
    "не проходит CAPTCHA и не обходит правила визовых центров. "
    "Не проси присылать паспорта, номера документов, пароли, коды "
    "подтверждения или платёжные реквизиты в текстовые сообщения. "
    "Для заявки предлагай команду /register, для досье — /apply, "
    "для официальных ссылок — /book. "
    "Отвечай кратко, практично, без гарантии получения визы. "
    "Не утверждай, что имеешь доступ к переписке пользователя с ChatGPT."
)

# Prevent common passport IDs, national IDs and personal contacts from
# accidentally entering a model request. Attachments are handled elsewhere.
SENSITIVE = re.compile(
    r"(?<!\\d)\\d{9,11}(?!\\d)|[A-ZА-Я]{2}\\s?\\d{7}\\b|"
    r"\\b[\\w.+-]+@[\\w.-]+\\.[A-Za-z]{2,}\\b",
    re.IGNORECASE,
)


def configured():
    return bool(os.getenv("OPENAI_API_KEY", "").strip()) and (
        os.getenv("GPT_ENABLED", "true").lower() in ("1", "yes", "on", "true")
    )


def _limit_for(user_id):
    now = time.monotonic()
    mine = _user_requests[user_id]
    while mine and mine[0] < now - WINDOW_SECONDS:
        mine.popleft()
    while _all_requests and _all_requests[0] < now - WINDOW_SECONDS:
        _all_requests.popleft()
    if len(mine) >= USER_LIMIT or len(_all_requests) >= GLOBAL_LIMIT:
        return False
    mine.append(now)
    _all_requests.append(now)
    return True


async def reply(question, user_id):
    """Return answer text, without retaining the question or chat history."""
    question = (question or "").strip()
    if not question:
        return "Напишите вопрос после /ask. Например: /ask Как записаться на визу Италии в Анталье?"
    if len(question) > MAX_QUESTION:
        return "Вопрос слишком длинный. Сократите его до 1400 символов."
    if SENSITIVE.search(question):
        return ("Не отправляйте в GPT паспортные номера, персональные идентификаторы "
                "или электронные адреса. Переформулируйте вопрос без личных данных.")
    if not configured():
        return "GPT-консультант пока недоступен. Используйте /book, /register или /help."
    if not _limit_for(user_id):
        return "Лимит вопросов к GPT достигнут. Повторите попытку через час."

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    if not base_url.startswith("https://"):
        LOG.warning("Rejected non-HTTPS OPENAI_BASE_URL")
        return "Сервис GPT временно недоступен. Попробуйте позже."
    model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip() or "gpt-4.1-mini"
    custom_prompt = os.getenv("SYSTEM_PROMPT", "").strip()
    system = (custom_prompt + "\n\n" if custom_prompt else "") + VISA_INSTRUCTIONS
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": question},
        ],
        "max_completion_tokens": 600,
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(35.0, connect=8.0)) as client:
            response = await client.post(
                base_url + "/chat/completions",
                headers={"Authorization": "Bearer " + api_key},
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        answer = data["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            return "Не удалось получить ответ. Попробуйте сформулировать вопрос иначе."
        return answer.strip()[:MAX_ANSWER]
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        # Do not log user messages, authentication headers or API response bodies.
        status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        LOG.warning("GPT answer failed (HTTP status %s; kind %s)",
                    status, type(exc).__name__)
        return "Сейчас GPT не отвечает. Попробуйте позже или используйте /book."
