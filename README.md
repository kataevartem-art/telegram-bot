# Visa Slots Antalya — Telegram bot

Bot: https://t.me/Visaslotsalertbot

**Selected countries (only):** France, Switzerland, Italy and Belgium. Two applicants, **Antalya first** where an official submission centre accepts the applications. Spain is excluded.

## Which cities can be considered?

| Country | Official operator | Submission centres considered |
| --- | --- | --- |
| France | [VFS Global](https://visa.vfsglobal.com/tur/en/fra) | Ankara and Gaziantep for Antalya residents; **no France VFS centre in Antalya** |
| Switzerland | [VFS Global](https://visa.vfsglobal.com/tur/en/che) | Ankara and Istanbul; jurisdiction must be verified |
| Italy | [iDATA](https://www.idata.com.tr/ita/en) | **Antalya** |
| Belgium | [VFS Global](https://visa.vfsglobal.com/tur/en/bel) | **Antalya** |

Verified in December 2026 from official visa-centre and consular sources:
- France: https://www.france-visas.gouv.fr/en/turquie
- France residency jurisdiction: https://visa.vfsglobal.com/tur/en/fra/apply-visa
- Switzerland: https://visa.vfsglobal.com/tur/en/che/attend-centre
- Italy: https://idata.com.tr/ita/en/information
- Belgium: https://visa.vfsglobal.com/tur/en/bel/attend-centre

Choosing an appointment centre depends on residence, legal status, the destination and consular jurisdiction. A Schengen application is made to the country of the **actual main destination**, not just whichever appointment becomes free first.

## Current status — key limitation

The Telegram bot responds to commands, stores subscriptions and can send test notifications. **It is not yet connected to any live visa-slot availability source**, so it cannot currently find real appointment openings. The app never claims that a sample alert is live. It does not book appointments or circumvent login, CAPTCHA, face verification, identity checks or payment.

When a trustworthy **authorised** HTTPS JSON feed is made available, it can deliver real notifications explicitly reporting two matching appointment places. The feed source must supply validated availability.

## Telegram commands

- `/start` — subscribe to notifications for 2 applicants, all four countries
- `/status` — confirm whether a real slot feed is connected
- `/countries` — list the four configured destinations
- `/centres` — supported visa application cities per country
- `/country Все` — monitor all four countries
- `/country Франция`, `/country Швейцария`, `/country Италия`, `/country Бельгия` — select one
- `/links` — official websites
- `/check` — query the connected authorised source (when configured)
- `/id` — show numeric Telegram ID
- `/stop` — unsubscribe
- `/testalert` — administrator-only, clearly labelled test
- `/grantadmin ID` and `/revokeadmin ID` — owner only

## Railway configuration

The GitHub repo is connected to Railway. Updates merged to `main` can be deployed automatically.

Open Railway: https://railway.com/dashboard then `telegram-bot → Variables`.

| Variable | Required | Notes |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | yes | Secret from @BotFather; never place in GitHub |
| `OWNER_IDS` | recommended | Numeric Telegram owner ID(s), comma-separated |
| `SLOTS_FEED_URL` | for live data | HTTPS endpoint from a permitted provider |
| `SLOTS_FEED_BEARER` | optional | Authentication secret for feed |
| `CHECK_EVERY_SECONDS` | optional | Default 300 seconds, minimum 60 |
| `DB_PATH` | optional | SQLite path, e.g. `/data/visa_slots.sqlite3` on Railway volume |
| `LOG_LEVEL` | optional | `INFO` |

`OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, and `SYSTEM_PROMPT` are from the old AI-chat template and are **not used** by this bot; remove those variables if unneeded to reduce credential exposure.

The SQLite database stores subscriptions and previous alert identifiers. An ephemeral Railway instance can lose its SQLite state on redeployment. Owner IDs specified in `OWNER_IDS` are automatically added as subscribers if missing. For other subscribers and state persistence, attach a Railway volume and set `DB_PATH` under the volume mount.

**Do not run two processes with the same Telegram token.**

## Authorised slot-feed format

Example only; all values fictional, not live availability:

```json
{
  "slots": [
    {
      "country": "Italy",
      "city": "Antalya",
      "date": "2099-02-14",
      "time": "09:30",
      "pair_available": true,
      "booking_url": "https://www.idata.com.tr/ita/en"
    }
  ]
}
```

Fields are required. `pair_available: true` means the provider *explicitly attests availability for two applicants*, not merely one time slot. Supported country/city combinations are validated against the official centre list. Notification messages are preliminary and must be reconfirmed on official sites.

To run tests on a Python 3.11+ environment:

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```
