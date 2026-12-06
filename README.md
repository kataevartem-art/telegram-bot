# Visa Slots Antalya — Telegram bot

Bot: https://t.me/Visaslotsalertbot

A Russian-language Telegram bot for appointment **notifications for 2 applicants in Antalya, Türkiye**. The code supports subscribing, choosing a country, administrator assignment, test alerts, de-duplication, and a configurable authorised HTTPS JSON slot feed.

**Important: this project does not currently obtain live appointments from BLS, iDATA, VFS, or consulates.** It **does not book appointments**, bypass face checks, CAPTCHA, login, or other protections. Real alerts only start when a trustworthy, permitted data source is connected via `SLOTS_FEED_URL`. Never represent test alerts as real.

## What users can do

- `/start` — subscribe to alerts for 2 applicants
- `/status` — see whether real monitoring is configured
- `/nextspain` — next published BLS Spain slot-release date (not live availability)
- Automatic Spain reminder on the 1st and 16th at 08:45 Türkiye time, 15 minutes before the officially announced release time. Applies to subscribers to Spain or All countries; notifications are reminders, NOT confirmations of available slots.
- `/countries` — see currently prepared country filters
- `/country Все` or `/country Италия` — choose alerts
- `/links` — official informational/booking websites
- `/check` — manually check configured authorised feed
- `/id` — show Telegram numeric user ID
- `/stop` — turn off alerts
- `/testalert` — admin-only message explicitly marked as test
- `/grantadmin 123456789` / `/revokeadmin 123456789` — owner only

The prepared filters are **Spain, Italy, Netherlands, Greece, Germany, Slovakia**. They are *not* a guarantee that any country currently offers local submission in Antalya or that appointments are open. Check the consular jurisdiction and applicant eligibility for each country. Apply through the country that is the **main destination** of the actual itinerary.

## Railway deployment

This GitHub repository is connected to a Railway service. After the changes are merged into `main`, Railway may deploy automatically.

In **Railway → telegram-bot → Variables**:

| Variable | Required | Example / purpose |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | yes | New token from @BotFather, **secret** |
| `OWNER_IDS` | recommended | Numeric Telegram ID from `/id`, e.g. `123456789` |
| `SLOTS_FEED_URL` | only for live alerts | Trustworthy, authorised HTTPS endpoint |
| `SLOTS_FEED_BEARER` | optional | Bearer token to access the feed, **secret** |
| `CHECK_EVERY_SECONDS` | optional | `300`, minimum 60 |
| `DB_PATH` | optional | `/data/visa_slots.sqlite3` with a Railway volume mounted at `/data` |
| `LOG_LEVEL` | optional | `INFO` |

Do **not** place tokens, passwords, passport details or personal data in GitHub. The old AI-chat variables `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL` are unused by this implementation and can be removed from Railway if they are no longer needed.

**Persistent data:** SQLite stores subscriptions, admins, and previously delivered alerts. Without a mounted Railway volume, redeployments may erase this database. For owner Telegram IDs specified in `OWNER_IDS`, the service recreates a subscription after a reset, but non-owner subscriptions and past delivered-alert keys are not persisted. To persist it, add a Railway volume and set `DB_PATH` to a file under its mount path. A single instance of this bot should poll the Telegram token at a time.

## Authorised data feed

Configure a permitted endpoint that returns:

```json
{
  "slots": [
    {
      "country": "Italy",
      "city": "Antalya",
      "date": "2099-01-15",
      "time": "10:30",
      "pair_available": true,
      "booking_url": "https://www.idata.com.tr/"
    }
  ]
}
```

The sample is **fictional**, not a real availability claim. The upstream feed must attest explicitly that **two appointments** are available. Only future dates, supported countries, and Antalya entries are considered. User-visible messages state that live availability requires confirmation on the official booking website.

Official entry points:
- Spain: https://turkey.blsspainvisa.com/
- Italy: https://www.idata.com.tr/
- Netherlands: https://visa.vfsglobal.com/tur/en/nld/
- Greece: https://web01.kosmosvize.com.tr/
- Germany: https://www.idata.com.tr/
- Slovakia: https://www.mzv.sk/

## Local development

Requires Python 3.11 or later.

```sh
python -m pip install -r requirements.txt
export TELEGRAM_BOT_TOKEN='YOUR_NEW_SECRET_TOKEN'
export OWNER_IDS='YOUR_NUMERIC_TELEGRAM_ID'
python bot.py
```

Do not start the same token simultaneously on Railway and locally: Telegram long polling cannot be shared between two instances. Run unit tests without a Telegram token:

```sh
python -m unittest discover -s tests
```

## Official reminder source

The official BLS Spain website publishes a release schedule: 1st and 16th of each month at 09:00 Türkiye local time (as checked 2026-12-06): https://turkey.blsspainvisa.com/istanbul/english/ . The bot reminds subscribers at 08:45. This is **not** a claim that slots have been made available or that the office in Antalya has two appointments. Adults must arrange individual appointments per the BLS instructions; personal facial verification remains with the applicants.
