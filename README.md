# Visa Slots Antalya — 23 Schengen destinations

Telegram bot: https://t.me/Visaslotsalertbot

Coverage: 23 Schengen destinations with application-submission points in Antalya (Türkiye). **Each Telegram account subscribes as 1 independent applicant.** Two adults use separate Telegram accounts (they can be on different phones), each sends /start. No group appointment is required.

**Important:** Official centres and links are configured, but NO live availability feed is connected, and the bot does NOT book appointments. Bookings must be completed on official visa provider websites. The Telegram bot's /book command provides quick buttons to open these booking sites.

## Supported countries

| Country | Provider | Official portal |
| --- | --- | --- |
| Austria | VFS Global | https://visa.vfsglobal.com/tur/en/aut |
| Belgium | VFS Global | https://visa.vfsglobal.com/tur/en/bel |
| Bulgaria | VFS Global | https://visa.vfsglobal.com/tur/en/bgr |
| Croatia | VFS Global | https://visa.vfsglobal.com/tur/en/hrv |
| Czechia | VFS Global | https://visa.vfsglobal.com/tur/en/cze |
| Denmark | VFS Global | https://visa.vfsglobal.com/tur/en/dnk |
| Estonia | VFS Global | https://visa.vfsglobal.com/tur/en/est |
| Finland | VFS Global | https://visa.vfsglobal.com/tur/en/fin |
| Germany | iDATA | https://www.idata.com.tr/deutsch/en |
| Greece | Kosmos Vize | https://www.kosmosvize.com.tr/tr-tr/randevual |
| Iceland (via Denmark) | VFS Global | https://visa.vfsglobal.com/tur/en/dnk |
| Italy | iDATA | https://it-tr-appointment.idata.com.tr/en |
| Latvia | VFS Global | https://visa.vfsglobal.com/tur/en/lva |
| Lithuania | VFS Global | https://visa.vfsglobal.com/tur/en/ltu |
| Luxembourg | VFS Global | https://visa.vfsglobal.com/tur/en/lux |
| Malta | VFS Global | https://visa.vfsglobal.com/tur/en/mlt |
| Netherlands | VFS Global | https://visa.vfsglobal.com/tur/en/nld |
| Norway | VFS Global | https://visa.vfsglobal.com/tur/en/nor |
| Poland | VFS Global | https://visa.vfsglobal.com/tur/en/pol |
| Slovakia | BLS International | https://www.blsslovakiavisa.com/turkey/ankara/ |
| Slovenia | VFS Global | https://visa.vfsglobal.com/tur/en/svn |
| Spain | BLS International | https://turkey.blsspainvisa.com/istanbul/english/ |
| Sweden | VFS Global | https://visa.vfsglobal.com/tur/en/swe |

Key official sources checked December 6, 2026:
- Official EU delegation operator list: https://www.eeas.europa.eu/delegations/t%C3%BCrkiye/visa_en
- Italy and Germany offices: https://www.idata.com.tr/en/about
- Finland consular office list: https://finlandabroad.fi/web/tur/where-to-apply-for-a-visa-
- Netherlands government: https://www.netherlandsworldwide.nl/visa-the-netherlands/schengen-visa/apply-turkiye
- Denmark and Iceland via Antalya VFS: https://um.dk/tyrkiet/en/travel-and-residence/How-to-apply-for-a-visa
- Belgium official VFS: https://visa.vfsglobal.com/tur/en/bel/attend-centre
- Czechia official VFS: https://visa.vfsglobal.com/tur/en/cze/attend-centre
- Spain official BLS: https://turkey.blsspainvisa.com/istanbul/english/
- Slovakia consulate: https://www.mzv.sk/uk/web/gkistanbul-en/visa-and-services/visa-information/applying-in-turkey
- Greece Kosmos official: https://web03.kosmosvize.com.tr/tr-tr/anket-formu
- Luxembourg embassy: https://ankara.mae.lu/en/service_citoyens/visa-to-luxembourg.html
- Slovenia VFS: https://visa.vfsglobal.com/tur/tr/svn/attend-centre

France and Switzerland were not added because official sources checked did not list an Antalya application option. Hungary, Portugal and Romania likewise do not have a confirmed local intake route. Availability, consular jurisdiction, residence eligibility and specific visa category must be checked before booking.

## What works today

- /start — individually subscribe for Antalya, **1 applicant**. A second person's Telegram account uses its own /start and can independently choose a country using /country.
- /status — whether live monitoring is configured.
- /countries — the supported destinations.
- /book — menu of all 23 countries with official booking links.
- /book Италия — booking link for one selected country.
- /country Все — select all 23 for notifications, or choose one country.
- /centres — Antalya application centres.
- /links — text list of official links.
- /check — check the authorised feed ONLY if connected.
- /testalert — administrator-only test notification, explicitly not real.
- /id, /stop, /help — additional commands.
- /grantadmin ID, /revokeadmin ID — owner-only access.

A visa application must target the country of the REAL main destination of the planned trip (EU Visa Code). A free appointment somewhere else is NOT a legitimate reason to submit a false itinerary.

Denmark uses an appointment waitlist as of November 17, 2026 (https://um.dk/tyrkiet/en/travel-and-residence/information-about-the-waiting-list). Some German categories also use a queue. Spain requires facial liveness verification and separate individual appointments for adults. Slovakia has additional tourist visa appointment restrictions for certain third-country nationals. No credential, CAPTCHA or facial check is bypassed.

## Hosting in Railway

https://railway.com/dashboard → telegram-bot → Variables.

Environment variables: TELEGRAM_BOT_TOKEN (required secret), OWNER_IDS (numeric Telegram owner ID), SUBSCRIBER_IDS (optional comma-separated Telegram chat IDs, e.g. the ID from each phone's /id; used to re-add subscriptions on Railway restarts), SLOTS_FEED_URL (optional, authorised HTTPS JSON endpoint), SLOTS_FEED_BEARER (optional secret), CHECK_EVERY_SECONDS (default 300), DB_PATH (SQLite storage; attach a Railway volume to persist subscriptions and country filters).

Never put real Telegram tokens or credentials in public GitHub. Previous template OPENAI_API_KEY and AI chat settings are not used here.

## Live slot feed limitation

Without SLOTS_FEED_URL, the app is not querying actual visa appointment inventories. There is currently no officially approved slot feed connected. The bot can send genuine new-slot alerts ONLY when a trusted authorised external provider supplies an HTTPS JSON object with a slots array. Each item must contain country, city=Antalya, date (YYYY-MM-DD), time (HH:MM) and official booking_url. A single appointment can be signalled with available=true or available_count=1 (positive integer), while legacy pair_available=true is also accepted. Never assume that one available appointment can satisfy two subscribers. Alerts are preliminary; the official portal decides whether the appointments are still bookable. The bot itself cannot reserve an appointment.

To test: python -m pip install -r requirements.txt && python -m unittest discover -s tests -v


## Official appointment queues (as of December 2026)

Send `/waitlists` to the Telegram bot to see the official guidance and visit the provider's own website. This is the best way to start real appointment allocation in countries that no longer use a simple open calendar:

- **Germany:** [iDATA queue](https://idata.com.tr/deutsch/en/faqs); appointment assignment must be confirmed within 48 hours, per iDATA FAQ.
- **Denmark:** [VFS waiting list](https://visa.vfsglobal.com/tur/en/dnk/news/waitlist-for-visa-appointments), operating from 17 November 2026; official email requires confirmation and online service-fee payment within 48 hours.
- **Sweden:** [VFS tourist-visa waitlist](https://visa.vfsglobal.com/tur/en/swe/news/tourist-visa-appointments) operating from 25 November 2026; confirmation and payment within 48 hours.
- **Netherlands:** [VFS waitlist](https://visa.vfsglobal.com/tur/en/nld/news/waitlist-system) can be used when there are no appointment slots.
- **Czechia:** [VFS waiting list](https://visa.vfsglobal.com/tur/en/cze/news/waiting-list-process) for certain visa categories.
- **Italy:** [iDATA registration guide](https://www.idata.com.tr/ita/en/appointment-procedures). Each applicant uses a separate individual account; group booking is not required.

**Security:** The Telegram bot does NOT read email inboxes, register applicants in the waitlist, reserve appointments, make payments, bypass anti-bot checks, or claim that a waitlist registration is a confirmed appointment. The user must register and check official emails, including spam. The `/waitlists` command is instructional; it does not replace live availability feeds.

## Italy: practical first application setup

Official registration: https://it-tr-appointment.idata.com.tr/en/membership/register . iDATA's [official FAQ](https://it-tr-appointment.idata.com.tr/en/faq) states that every adult must open a separate individual profile; complete captcha, SMS and email verification yourself. Each adult independently selects a date and confirms their own appointment, without grouping applications. Only then pay the booking charge through the official site and preserve the confirmation email. iDATA advises checking regularly for new dates and does not expose a documented open appointment-availability API to this bot. Do not put credentials or passport details in GitHub or Telegram.


## One applicant per phone — current configuration

- Each applicant uses a **different Telegram account**. Two phones logged in to the **same** account are still one subscriber.
- First person: open https://t.me/Visaslotsalertbot and send `/start`, then `/status` and `/country Все`.
- Second person: open the same bot from their **own Telegram account**, send `/start`, and choose their independent filter using `/country Все` or a country name.
- Each person runs `/id`. Optionally add BOTH numeric IDs to Railway Variables -> `SUBSCRIBER_IDS` (comma-separated) to restore subscriptions after an ephemeral Railway restart. Prefer a Railway volume for full persistence of subscriptions and preferences.
- With a permitted source of appointment availability, **a single available slot** can trigger an alert to both users. This is not a hold or reservation. Only one user may successfully reserve a one-slot appointment; this bot does not automatically book it.
- **Automatic joining of provider queues or booking is NOT implemented.** It requires a specific provider's authorisation and supported booking interface, as well as each applicant's required login and consent. Never share account passwords, passport data, or one-time codes in Telegram or public GitHub. Any facial check, CAPTCHA, or payment must be completed personally as required.


## Greece booking link (Kosmos Vize)

The Greece button uses the [official Kosmos Vize appointment page](https://www.kosmosvize.com.tr/tr-tr/randevual) instead of the older web01 subdomain. Kosmos says the application form must be completed **before** creating a booking; choose Antalya under the Izmir consular jurisdiction. This means appointment booking without prior form entry is not possible in this route. If the Kosmos server itself is unavailable, a link change cannot fix that outage. Source: https://www.kosmosvize.com.tr/tr-tr/randevual (reviewed Dec 6, 2026).
