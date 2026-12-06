# Visa Slots Antalya — 23 Schengen destinations

Telegram bot: https://t.me/Visaslotsalertbot

Coverage: 23 Schengen destinations with official application-submission points in Antalya (Türkiye), for 2 adult applicants.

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
| Greece | Kosmos Vize | https://web01.kosmosvize.com.tr/ |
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

- /start — subscribe for Antalya, 2 applicants, all 23 countries.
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

Environment variables: TELEGRAM_BOT_TOKEN (required secret), OWNER_IDS (numeric Telegram user ID), SLOTS_FEED_URL (optional, authorised HTTPS JSON endpoint), SLOTS_FEED_BEARER (optional secret), CHECK_EVERY_SECONDS (default 300), DB_PATH (SQLite storage; attach a Railway volume to persist state).

Never put real Telegram tokens or credentials in public GitHub. Previous template OPENAI_API_KEY and AI chat settings are not used here.

## Live slot feed limitation

Without SLOTS_FEED_URL, the app is not querying actual visa appointment inventories. There is currently no officially approved slot feed connected. The bot can send genuine new-slot alerts ONLY when a trusted authorised external provider supplies an HTTPS JSON object with a slots array. Each item must contain country, city=Antalya, date (YYYY-MM-DD), time (HH:MM), pair_available=true, and an official booking_url. pair_available=true must attest availability for two applicants. Alerts are preliminary; the official portal decides whether the appointments are still bookable. The bot itself cannot reserve an appointment.

To test: python -m pip install -r requirements.txt && python -m unittest discover -s tests -v


## Official appointment queues (as of December 2026)

Send `/waitlists` to the Telegram bot to see the official guidance and visit the provider's own website. This is the best way to start real appointment allocation in countries that no longer use a simple open calendar:

- **Germany:** [iDATA queue](https://idata.com.tr/deutsch/en/faqs); appointment assignment must be confirmed within 48 hours, per iDATA FAQ.
- **Denmark:** [VFS waiting list](https://visa.vfsglobal.com/tur/en/dnk/news/waitlist-for-visa-appointments), operating from 17 November 2026; official email requires confirmation and online service-fee payment within 48 hours.
- **Sweden:** [VFS tourist-visa waitlist](https://visa.vfsglobal.com/tur/en/swe/news/tourist-visa-appointments) operating from 25 November 2026; confirmation and payment within 48 hours.
- **Netherlands:** [VFS waitlist](https://visa.vfsglobal.com/tur/en/nld/news/waitlist-system) can be used when there are no appointment slots.
- **Czechia:** [VFS waiting list](https://visa.vfsglobal.com/tur/en/cze/news/waiting-list-process) for certain visa categories.
- **Italy:** [iDATA registration guide](https://www.idata.com.tr/ita/en/appointment-procedures), including adding another applicant using their registration number.

**Security:** The Telegram bot does NOT read email inboxes, register applicants in the waitlist, reserve appointments, make payments, bypass anti-bot checks, or claim that a waitlist registration is a confirmed appointment. The user must register and check official emails, including spam. The `/waitlists` command is instructional; it does not replace live availability feeds.

## Italy: practical first application setup

Official registration: https://it-tr-appointment.idata.com.tr/en/membership/register . iDATA's [official FAQ](https://it-tr-appointment.idata.com.tr/en/faq) states that every adult must open a separate individual profile; complete captcha, SMS and email verification yourself. For a joint booking, enter the second adult's membership number to add them to the same booking and select a date if shown. Only then pay the booking charge through the official site and preserve the confirmation email. iDATA advises checking regularly for new dates and does not expose a documented open appointment-availability API to this bot. Do not put credentials or passport details in GitHub or Telegram.
