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

## Secure application intake — implemented, OFF by default

The `/apply` command has been added to support an individual applicant dossier, optional passport image upload, data retention and a deletion command. **Do not send passports to this bot yet.** Upload is intentionally **disabled** until a named data controller, a separately published and reviewed privacy notice, a private encryption key, and a persistent Railway volume are configured.

Supported commands:
- `/apply` — show whether private intake has been enabled and explain conditions and risks.
- `/consent СОГЛАСЕН` — opt in **only** after reviewing the controller's privacy notice.
- Send one JPG, PNG, or PDF passport image (6MB maximum) in a private chat — **only after secure upload is enabled and consent recorded**.
- `/mycase` — check encrypted passport storage and show **actual** automation status.
- `/erasepassport` — erase stored encrypted file and consent record.

Files are encrypted in memory with Fernet before writing to a disk directory. File names are random opaque UUIDs, not names or passport numbers. The bot attempts to delete the originally submitted message after encrypted storage. Passport files expire automatically after seven days and can be deleted sooner by the applicant.

**Warning:** Telegram bots do not have end-to-end encrypted chats. Copies may remain on Telegram systems; the bot cannot control their retention. Never send a document unless aware of this. For a production service handling passports of third-party users, a separate HTTPS secure intake portal (with access logging, data processing policies and breach management) is preferable.

### Required Railway setup BEFORE accepting any passport

Railway https://railway.com/dashboard → telegram-bot → Volumes. Attach a persistent volume at `/data`. In Variables, set:

- `PASSPORT_UPLOAD_ENABLED=true` **last, after every other safety step**. Default is OFF.
- `PASSPORT_VOLUME_MOUNT=/data`
- `PASSPORT_STORAGE_DIR=/data/passports`
- `DB_PATH=/data/visa_slots.sqlite3`
- `PASSPORT_ENCRYPTION_KEY=<private Fernet key>` — generate a key in a PRIVATE terminal with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Keep the key **ONLY** in Railway secrets; never in GitHub, chat or screenshots. Back up the key in a secret manager; losing it makes encrypted passports unreadable.
- `PRIVACY_NOTICE_URL=https://<your published notice>` — final approved policy, NOT the unfilled [draft template](docs/privacy-notice-template.md).
- `DATA_CONTROLLER_NAME=<real legal entity or person responsible>`
- `DATA_CONTROLLER_CONTACT=<real working contact email>`

The bot requires all settings and checks that the storage resides under a mounted persistent volume. An invalid or missing field fails closed and rejects passport downloads.

Before enabling, independently verify the requirements of Türkiye's KVKK, data-controller identification, transparency, retention, international data transfers to Telegram and the cloud platform, and any relevant EU GDPR responsibilities. Review the [draft privacy notice](docs/privacy-notice-template.md) with a qualified adviser; it contains placeholders and is NOT production-ready.

### Honest boundaries of automation

The passport upload is an **encrypted document store only**. It does not OCR passport contents or submit the document to any official portal. Passport alone is insufficient to create an account: iDATA requires a separate adult account, CAPTCHA, and SMS/e-mail verification. VFS and other providers may require face checks, payment and authentication. Automated applications/queue entry/booking must be implemented separately **only for operators with an approved integration or permission**; none is connected today. No real slot availability feed has been connected.

For iDATA (official): https://it-tr-appointment.idata.com.tr/en/faq  
For privacy rules (official KVKK): https://www.kvkk.gov.tr/Icerik/6641/Obligation-to-inform

No passport image is passed to ChatGPT or an AI model by this software.


## Closed passport-intake pilot — 6 December 2026

**Status:** restricted to the Telegram user IDs explicitly listed in `PASSPORT_ALLOWED_USER_IDS`. Other users cannot consent or upload files; uploads are rejected before downloading the attachment. Do NOT remove the allowlist for a public release.

Pilot privacy notice (Russian/Turkish): https://github.com/kataevartem-art/telegram-bot/blob/main/docs/privacy-notice-pilot.md

Owner settings in Railway:
- `PASSPORT_UPLOAD_ENABLED=true` — enable only after compliance/notice configuration, application deploy and test success
- `PASSPORT_ALLOWED_USER_IDS` — one or more numeric Telegram private chat IDs. Only allowed accounts can use `/apply`, `/consent`, and upload
- `PRIVACY_NOTICE_URL=https://github.com/kataevartem-art/telegram-bot/blob/main/docs/privacy-notice-pilot.md`
- `DATA_CONTROLLER_NAME`, `DATA_CONTROLLER_CONTACT` — named actual operator (do not invent)
- `PASSPORT_ENCRYPTION_KEY` — randomly generated Fernet secret, kept only in Railway variables
- `DB_PATH=/data/visa_slots.sqlite3`, `PASSPORT_VOLUME_MOUNT=/data`, `PASSPORT_STORAGE_DIR=/data/passports`

Before use: The account must read `/apply` and the notice, then explicitly issue `/consent СОГЛАСЕН`. Files are encrypted after retrieval by the bot and deleted from managed storage on command `/erasepassport` or after seven-day expiry with hourly cleanup. **Telegram can retain copies; sending a real passport to a bot is not end-to-end encrypted.** Test first with a *fictional* JPG/PDF.

This pilot is NOT a regulatory approval, legal compliance certification, or public launch. Data transfer via Telegram and US-hosted Railway may trigger Türkiye KVKK Art. 9 international transfer requirements; a lawyer must review the processing/transfer mechanism before permitting unrelated members of the public. No official visa submission, queue registration, slot scraping or booking is implemented.


## Public website — Visa Slots Antalya

A second, **independent Railway service** is provided in `website/` under the same GitHub repository.

- Public UI: branded Russian mobile-first landing page, 23-country search, official operator links, capability status, privacy summary.
- One applicant per Telegram account; website CTA leads to https://t.me/Visaslotsalertbot.
- **No passport upload or storage endpoint on the public website.** Sensitive data remain inside the access-restricted Telegram bot service and its own Railway volume; the web service must NOT receive the bot token, encryption key, or passport volume.
- `website/countries.json` is synchronized with `bot.COUNTRY_DATA` by `tests/test_website.py`.
- The website's `/healthz` endpoint reports `bookings: not_connected`. An online web page is NOT evidence of an operational visa booking integration.

### Railway web service

In the existing Railway project, create a service from the same GitHub repository and `main` branch. Its Root Directory must be `/website` so that the service builds using `website/Dockerfile`. Set Healthcheck Path to `/healthz`, then generate a public Railway domain. Do not copy passport-related environment variables to the website service.
Locally run: `cd website && python server.py` then visit http://localhost:8080 and /healthz.

### Provider-authorised registration and booking roadmap

- **iDATA (Italy):** account creation requires applicant CAPTCHA and SMS/email verification; appointment flow may require payment. No authorised API is connected. https://it-tr-appointment.idata.com.tr/en/faq
- **VFS Global:** queues and identity/facial verification may be required. No authorised booking API is connected, and checks are not bypassed.
- **Kosmos Vize (Greece):** application form must precede booking. No authorised queue/booking API is connected. https://www.kosmosvize.com.tr/tr-tr/randevual
- **BLS:** operator-specific rules and applicant identification apply. No authorised API is connected.

Until a provider supplies a legitimate supported interface or authorisation, automated account registration and confirmed booking remain unavailable. Automatic preliminary alerts from a separately approved HTTPS JSON source remain possible via SLOTS_FEED_URL, currently not configured.

Do not use this public website to collect passport images, passwords, OTP codes, biometric data or payments.

## Public individual case registration (new)

Any Telegram user may create one individual **local** case by sending `/register Италия` or another supported destination. A different Telegram account can independently create its own case. The user receives a reference `VSA-XXXXXXXXXXXX` recorded with the country, city Antalya, and timestamp in the existing Railway SQLite volume. Use `/application` to see a case's state, and `/cancelapplication` to delete the case. A country change requires cancellation and a new application. Telegram `/start` remains a separate subscription.

**Privacy and operational boundary:** Public case registration stores only a Telegram chat ID, selected destination, internal case ID and timestamps. No passport scans, legal names, dates of birth, passwords, or OTP codes are recorded by this feature. The Telegram `/apply` passport intake continues to require the private allowlist and explicit consent. The main website does not accept passports. An internal case ID is **not** a visa-centre account, official waitlist entry or booking confirmation. Every external step remains `NOT_CONNECTED` until a specific provider's authenticated, permitted integration is available.

A technical integration and Turkish outreach letter are in [provider-integration-plan.md](docs/provider-integration-plan.md). Never convert internal application state to BOOKED without an independently verified reference from the relevant official operator.


## Public passport uploads — safeguarded rollout, NOT YET ENABLED

All Telegram users can already create an internal Visa Slots Antalya case using `/register`. Upload of genuine passport images is still restricted to individually allowed test accounts.

The public-intake implementation can be activated only after the data controller has independently verified a lawful mechanism for **ongoing** cross-border processing/transfers, a separately reviewed public privacy notice has been published, and the upload channel's security has been independently assessed. A Telegram bot chat is not end-to-end encrypted, even when its backend encrypts files after Telegram delivers them.

Public-mode controls (all disabled unless explicitly provided and verified):
- `PASSPORT_PUBLIC_INTAKE_ENABLED=false` — closed to the general public.
- `PASSPORT_TRANSFER_MECHANISM_REVIEWED=false` — operator attestations must reflect actual completed legal review, not just a checkbox.
- `PASSPORT_PUBLIC_PRIVACY_NOTICE_URL` — a final, HTTPS, non-pilot privacy notice.

Public users, once lawfully enabled, must consent to a separate version; a pilot consent cannot be silently reused. The code caps the number of simultaneously stored passport files to 75, requires at least 100 MB free space plus buffer, supports a max 6 MB file, and applies a seven-day expiration. Such controls are necessary but **not sufficient** for a public-production security or compliance certification.

Refer to [mass passport intake checklist](docs/public-passport-launch-checklist.md) for legal, security, breach response and separate HTTPS upload steps. Do not set the public flags to true until the checklist is satisfied.

## Safety upgrade and optional Spain appointment-release reminders (Dec 6, 2026)

The current bot has enhanced public-upload guards on top of the existing pilot code (all disabled until review). `PASSPORT_PUBLIC_INTAKE_ENABLED` and `PASSPORT_TRANSFER_MECHANISM_REVIEWED` alone are **no longer sufficient** to open public intake: the additional variables `PASSPORT_PUBLIC_LEGAL_APPROVED=approved`, `PASSPORT_PUBLIC_SECURITY_APPROVED=approved`, and `PASSPORT_PUBLIC_TRANSFER_BASIS` (specific reviewed cross-border mechanism) must also be set after real legal/security review, alongside a dedicated `PASSPORT_PUBLIC_PRIVACY_NOTICE_URL` HTTPS page. Do not set them to pass a software check without actual review.

Once legally enabled, public users will need an individual /register country case, a distinct public consent `/consent СОГЛАСЕН СВОЙ 18+`, and self-submission of their own document. Public uploads are bounded to three attempts in 24 hours with 10-minute cooldown before download, in addition to the 75-document + reserve-space cap and encryption. Limited abuse-protection attempt timestamps remain up to 24 hours after passport deletion and are purged by the hourly maintenance job. **Telegram still receives the original file before server-side encryption: a dedicated secure HTTPS intake is recommended before inviting public users to send genuine passports.** Public upload is NOT LIVE.

**Working opt-in appointment publication reminder:** Users can now send `/spainreminders` to receive a reminder on the 1st and 16th of each month at **08:50 Türkiye time**, ten minutes before the 09:00 date-release schedule announced by BLS Spain. `/stopspainreminders` unsubscribes. This feature checks the calendar only: it does NOT confirm available appointments or book any appointments. Reminder delivery requires the bot to be running at the scheduled time. BLS official reference: https://turkey.blsspainvisa.com/istanbul/english/ . Only apply for Spain if it is the actual main trip destination.


## Applicant-specific appointment date window

After creating a personal case with `/register Италия`, the applicant can specify desired **visa-centre appointment dates, not travel dates** using `/slotwindow YYYY-MM-DD YYYY-MM-DD` (e.g., `/slotwindow 2027-02-01 2027-04-15`). The date window must start today or later and span no more than 365 days. Remove it with `/clearwindow` or delete the entire case with `/cancelapplication`. Preferences are stored per Telegram chat ID in SQLite; authorized feed notifications, if one is later connected, are filtered only when the incoming slot country matches the applicant's case country. No real slot feed is currently connected and the window does not register or book any appointment.

## Priority: one already-encrypted passport → one real visa appointment pilot

The top priority is **first verified real appointment for one person**; do not recruit public applicants until that end-to-end scenario is proven.

Private owner-only commands:
- `/visapilot` — detect the chosen main-destination country from the existing personal local case, verify that an existing encrypted passport is still present and decrypts **inside the bot process**. Does not expose plaintext, passport number or image in chat/AI/website/third-party tools.
- `/pilotconsent СОГЛАСЕН` — explicit case-specific consent for this internal technical preparation ONLY. Does not permit exporting passport data or paying/booking with a third party.
- `/pilotstatus` — honest pending provider account/queue/live availability status and official link.
- `/pilotcancel` — remove the pilot coordination record without deleting the original passport.

If no case exists, issue `/register <actual main destination country>` and then `/visapilot`. If passport expired, `/visapilot` fails closed. This implementation **does not claim** to finish official registration/booking or extract passport MRZ. For an external booking, a provider-authorised interface and applicant-confirmed destination/phone/email, possible CAPTCHA/OTP and official payment workflow are still needed. First navigate using the user-approved browser session, then obtain official booking reference; only after verification mark BOOKED.

The single-user pilot is separate from the public passport-upload roadmap. No need to send the passport again when the original file is available on the server.


## First applicant: local MRZ pilot, not an external booking

The pilot supports the **already stored** encrypted passport. Telegram `/visapilot` checks the encrypted file, the individual case and country; `/pilotconsent СОГЛАСЕН` authorizes the booking-workflow pilot only, without transmitting data to operators. `/pilotstatus` shows truthful availability and registration states.

New, independently consented local-only document extraction:
- `/mrzcheck` explains the opt-in OCR purpose when consent is missing; owner-only for the configured `PASSPORT_ALLOWED_USER_IDS` pilot list.
- `/mrzconsent СОГЛАСЕН` records explicit consent for processing the stored document **inside Railway** with local Tesseract. This does not authorise submitting data to third parties.
- `/mrzcheck` then decrypts that caller's still-unexpired encrypted JPG, PNG or PDF in process memory, uses Tesseract locally, validates ICAO TD3 MRZ check digits and sends only masked result (last two passport characters). No full names, birth dates, passport numbers, original images or OCR result strings are logged or sent to OpenAI/TinyFish.
- `/mrzreset` revokes separate OCR consent. `/erasepassport` clears original encrypted passport and OCR consent.
- The original encrypted file is never overwritten, and OCR can fail on poor quality/rotated images. Any future official application must require applicant confirmation of extracted data before submission.
- Production Dockerfile installs local `tesseract-ocr-eng`, and Python uses Pillow, pytesseract and PyMuPDF. The trial remains **one applicant**. No bulk passport upload or external automatic visa booking is enabled.

As of 2026-12-06, automated inspection of official iDATA Italy appointments using TinyFish reached a Cloudflare security block. No calendar/slot was shown, and no official account or appointment was created. We do not bypass CAPTCHAs, Cloudflare or applicant identity checks.


## One stored passport → encrypted applicant draft (next pilot milestone)

This extends the already-live one-user /visapilot flow. Mass passport intake stays disabled.

- /mrzcheck first shows a new, specific consent prompt. /mrzconsent СОГЛАСЕН authorises local Tesseract OCR **and storing a derived encrypted profile** only in the protected bot SQLite database/volume; the purpose notice explicitly discloses the separate encrypted draft. No data leaves the bot to OCR SaaS, OpenAI, TinyFish, GitHub or official providers.
- On successful ICAO TD3 check-digit verification, /mrzcheck stores full recognized fields only as a **Fernet-encrypted blob** linked to the current passport upload timestamp. The Telegram reply contains only masked summary data. No extracted fields are included in logs.
- /preparedprofile displays a masked summary; /ackprofile records user acknowledgement of **only the shortened preview**, not full verification for a legal visa application. The applicant must still verify the full data through an appropriately protected interface at the official operator before submission.
- /mrzreset revokes the separate OCR consent **and deletes the encrypted derived profile**; /erasepassport deletes it alongside the original document. Hourly maintenance purges derived profiles if the source passport was deleted, replaced or expired; derived data do not extend the original seven-day deadline.
- Official account creation, active waitlisting, appointment availability and confirmed PNR booking are **not connected**. The user's chosen true main trip destination is required, and provider CAPTCHA/OTP/identity/payment steps are never bypassed.

The encrypted data are not accessible from ChatGPT, and local OCR does not certify passport authenticity or visa eligibility.
