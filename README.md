<div align="center">

# Saans — Urban Air Quality Assistant
### Saans ( Smart Air Analytics & Notification System ) 

**Submitted for PromptWars by Hack2skill — Challenge 6: Urban Air Quality Assistant**

*Turning live Indian ground-station and atmospheric forecast data into a hyper-personalized daily breathing plan for your household.*

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-000000?style=flat-square&logo=flask&logoColor=white)
![Gemini AI](https://img.shields.io/badge/Google%20Gemini-REST%20API-4285F4?style=flat-square&logo=google&logoColor=white)
![Google Sheets](https://img.shields.io/badge/Persistence-Google%20Sheets-34A853?style=flat-square&logo=googlesheets&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-96%20Py%20%2B%203%20JS-2DBE72?style=flat-square)
![Ruff](https://img.shields.io/badge/Lint-Ruff%20Clean-2DBE72?style=flat-square)
![Mypy](https://img.shields.io/badge/Types-Mypy%20Clean-2DBE72?style=flat-square)

</div>

---

## Problem & Solution

Generic AQI apps show a single number (`AQI 240`) without telling you **what it means for your lungs, your child's school commute, your indoor cooler or purifier, or when the cleanest two hours of the day will actually happen**. Even worse, many tools hide whether a number comes from a live ground sensor or an atmospheric model.

**Saans** solves this for **154 Indian cities** (plus any GPS/searched coordinate inside India) by combining:
1. **Verified Multi-Source Air Quality Pipeline** — live CPCB / OpenAQ ground monitors paired with Copernicus CAMS 36-hour forecasts and Open-Meteo weather.
2. **Deterministic Safety & Exposure Engine** — computes India NAQI (CPCB breakpoints), personal threshold tightening, cleanest future 2-hour window, CADR purifier air-changes-per-hour sizing, cigarette & ×WHO exposure equivalents, and weekly commute $\text{CO}_2$ savings.
3. **Guardrailed Gemini AI Layer** — rewrites guidance into clear, natural **English** or **Hindi** plans and powers a floating **"Ask Saans"** assistant aware of your live air, personal sensitivities, and saved home/office environment — without ever letting the LLM invent or alter a single air quality number.
4. **Google Sign-In + Google Sheets Profiles & Automated Email Alerts** — lets users save health/routine preferences, manage multiple location profiles (Home, Office, Parents' place), schedule rule-based automated AQI email alerts, send one-tap SMTP reports, and share WhatsApp updates with a rendered AQI card.

---

## Key Features

### 1. Live Air Quality & Scientific Transparency
- **Multi-provider ground-station waterfall:** Queries **OpenAQ v3** (30 km bounding box median of fresh monitors) and **CPCB via data.gov.in**, falling back cleanly to **Open-Meteo Air Quality (Copernicus CAMS)** when no fresh station answers.
- **Strict data hygiene:** Rejects monitor readings older than **4 hours**, filters out implausible sensor spikes, and tags every reading as **Measured** or **Model estimate**. If no source responds, returns `503` instead of fabricating numbers.
- **Model bias calibration:** Compares live ground monitors against current CAMS model output and scales the 36-hour hourly forecast (clamped between `0.4×` and `3.0×`) so smog peaks are not under-predicted.
- **India NAQI + Weather context:** Computes India's National Air Quality Index from PM2.5 and PM10 CPCB breakpoints alongside temperature, humidity, and wind speed (since calm air traps pollutants).
- **Full provenance panel ("Data and method"):** Shows provider attempt status, active station name/distance/timestamp, bias factor, and current Gemini model status.

### 2. Answer-First Daily Plan & Interactive Tools (`#air`)
- **Adaptive Hero & Sky Particles:** Dynamic verdict headline, India NAQI breathing ring, and HTML5 canvas atmospheric haze/rain/sky particle animation matched to live air band and weather.
- **Cleanest-Window Finder & 36-Hour Chart:** Highlights the cleanest upcoming 2-hour outdoor window on an interactive 36-hour PM2.5 chart with **India (60 µg/m³)** and **WHO (15 µg/m³)** reference lines.
- **Exposure Equivalents:** Translates current PM2.5 into approximate cigarette equivalents (`~22 µg/m³ ≈ 1 cigarette/day`) and WHO guideline multiples (`×WHO`).
- **7-Day Trend Sparkline & Browser AQI Alerts:** Local 7-day trend visual and opt-in browser notifications when live AQI crosses your alert threshold.
- **Indoor Purifier Sizing Calculator:** Live interactive room volume (`sq ft × ceiling ft`) vs purifier CADR (CFM) calculator targeting `5 ACH` (air changes per hour), plus tailored ventilation tips (split AC, desert cooler, main-road dust, floor height).
- **Sustainable Commute $\text{CO}_2$ Comparison:** Compares weekly $\text{CO}_2$ emissions (`kg/week`) across car, motorbike, bus, metro, cycle, and WFH with percentage savings.

### 3. Guest Mode vs Google Account & Multi-Location Profiles (`#profile`)
- **Zero-friction Guest Mode:** Try 4 instant example household personas or customize household sensitivity, commute, and room dimensions in the sidebar without signing in (nothing stored).
- **Google Sign-In (GIS) + Google Sheets Persistence:** Stores user health profiles (`Users` tab, 24 columns) and multi-location profiles (`Profiles` tab, 22 columns) directly in your Google Spreadsheet.
- **Detailed Personal Profile:** Captures display name, home city, personal AQI alert threshold (`50–500`), age group, occupation, respiratory/cardiac sensitivities (asthma, sinus/allergy, COPD/bronchitis, heart/BP, smoke migraine, eye/throat irritation), preferred routine window, primary outdoor activity, and mask preference.
- **Multi-Location Saved Profiles + Indoor Environment Context:** Create separate profiles (e.g., *Home*, *Office*, *Parents' Place*) with place type, road/traffic proximity, floor level, cooling/airflow setup, and local air notes — complete with saved cards, active switching on `#air`, smart auto-selection on sign-in, and delete confirmation modals.

### 4. Floating "Ask Saans" AI Assistant
- Floating gradient action button opening a conversational chat drawer with staggered typing animation.
- Receives full context on every message: live air quality, 36h best window, current weather, active household/environment settings, and signed-in user sensitivities/routine.
- Built-in prompt-injection firewall treats user chat text as untrusted and validates Gemini responses with deterministic fallbacks.

### 5. Direct Email, Multi-Rule Automated Alerts & WhatsApp Sharing
- **Dual Email Delivery (Brevo HTTPS + SMTP):** Signed-in users get a one-click **"Email me"** button plus an inline **"Send"** input pill to deliver a full HTML/text AQI report + safety plan directly via **Brevo HTTPS API** (port 443, Render-friendly) or **SMTP** (`STARTTLS` 587 / `SSL` 465).
- **Automated Email Timer & Alert Rules (`email_rules`):** Create up to 8 named rules in your Profile Dashboard — trigger when AQI reaches your threshold, daily at a chosen IST time, both, or every `N` hours for a specific saved location — displayed in an interactive card grid with **Pause / Enable**, **Edit**, and **Delete** controls.
- **WhatsApp Share & Canvas AQI Card:** Renders a shareable dark/light themed AQI summary PNG on `<canvas>`. Supports native card+report share on mobile (`navigator.share`) and clipboard image copy (`ClipboardItem`) + pre-filled `wa.me` detailed report on desktop, plus a standalone **Save AQI card** action.

### 6. India-Wide City Leaderboard & Bilingual UX
- **India Now (`#india`):** Ranks **154 Indian cities** worst-to-cleanest (sortable and searchable live).
- **Bilingual (English / हिन्दी):** Seamless switch across UI labels, AI plans, and chat replies.
- **Dark / Light Mode + PWA:** Accessible high-contrast theme toggle (`theme.js`) and offline shell caching (`sw.js`).

---

## Prompt Engineering & GenAI Architecture

A core design principle of **Saans** for **PromptWars** is **strict separation of computation and generation**:

```text
Browser (Modular Vanilla ES Modules, No Build Step)
  │  /api/plan  /api/chat  /api/email-report  /api/auth/google  /api/profiles  /api/account
  ▼
Flask App & Blueprints (saans/app.py, routes_air.py, routes_auth.py, email_delivery.py)
  │  Validation (16 KB cap, India bbox) · Rate Limiter · Strict CSP + HSTS + Origin CSRF Guard
  ├── aq.py + providers.py ── OpenAQ v3 ─▶ CPCB (data.gov.in) ─▶ Open-Meteo (CAMS + Weather / MET Norway)
  ├── aqi.py               ── India NAQI Breakpoints (PM2.5 & PM10)
  ├── engine.py            ── Deterministic Math: Verdicts, Best 2h Window, Purifier ACH, CO₂, Suggestions
  ├── narrative.py         ── Gemini System Prompt + Strict Schema/Sanity Validation + Rule-Based Fallback
  ├── gemini.py            ── REST client (header auth, model auto-fallback, untrusted-input isolation)
  └── sheets_store.py      ── Google Sheets v4 Persistence (Users + Multi-Location Profiles + Email Rules)
```

| Responsibility | Handled By | Why |
|---|---|---|
| Live AQI, PM2.5, PM10, bias factor, best window hours, purifier CFM, weekly $\text{CO}_2$, cigarette/WHO equivalents | **Deterministic Python Engine (`aqi.py`, `aq.py`, `engine.py`)** | Zero hallucination risk on health numbers, coordinates, or time windows |
| Rewriting verdict headline, human summary, mask rationale, indoor tips, and conversational Q&A | **Google Gemini (`gemini.py`, `narrative.py`)** | Adapts tone, Hindi/English phrasing, and lifestyle context around user health profiles |
| Prompt security & schema enforcement | **Guardrails (`narrative.py`, `app.py`)** | Sanitizes untrusted user input, forces JSON schema output, rejects empty/corrupt AI replies, and seamlessly falls back to `engine.py` |

---

## Tech Stack & Tools Used

| Layer | Technologies & Tools |
|---|---|
| **Backend & Server** | Python 3.11+, Flask 3.x, Gunicorn, `requests`, `python-dotenv`, `smtplib` (TLS/SSL SMTP + background timer thread) |
| **Generative AI** | Google Gemini REST API (`v1beta/generateContent`, JSON mode, automatic model fallback) |
| **Environmental Data** | OpenAQ v3 API, CPCB Real-Time AQI (`data.gov.in`), Open-Meteo Air Quality (Copernicus CAMS), Open-Meteo Weather & Geocoding, `ipapi.co` IP geolocation |
| **Auth & Cloud Storage** | Google Identity Services (OAuth 2.0 ID token verification via `google-auth`), Google Sheets API v4 (Service Account JWT + auto-header schema migration) |
| **Frontend & UI** | Vanilla ES6 Modules (`app.js`, `chart.js`, `particles.js`, `i18n.js`, `dom.js`, `theme.js`), HTML5 Canvas, Custom CSS Grid/Variables, Service Worker PWA (`sw.js`) |
| **Testing & Deployment** | `pytest` (79 mocked unit & API tests), Docker (`Dockerfile`), Render / Heroku (`Procfile`), Google Cloud Run |

---

## Quick Start

### 1. Clone & Install

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

**macOS / Linux:**
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### 2. Configure `.env`

You can run **Saans immediately with zero API keys** (it falls back to free Open-Meteo CAMS + deterministic rule plans). To unlock live ground stations, Gemini AI, Google Sign-In/Sheets, and direct SMTP emails, fill in `.env`:

| Variable | Required? | Where to Get It / Purpose |
|---|---|---|
| `OPENAQ_API_KEY` | Recommended (free) | [OpenAQ Explore](https://explore.openaq.org/register) — live ground monitor readings |
| `DATA_GOV_API_KEY` | Recommended (free) | [data.gov.in](https://data.gov.in) (My Account) — official CPCB real-time station data |
| `GEMINI_API_KEY` | Recommended (free) | [Google AI Studio](https://aistudio.google.com/apikey) — AI narrative rewriting & Ask Saans chat |
| `GEMINI_MODEL` | Optional | Default `gemini-flash-latest` (auto-falls back if unavailable) |
| `GOOGLE_CLIENT_ID` | Optional | Google Cloud Console Web OAuth 2.0 Client ID for Google Sign-In |
| `GOOGLE_SHEET_ID` | Optional | Spreadsheet ID from `https://docs.google.com/spreadsheets/d/<ID>/edit` |
| `GOOGLE_SERVICE_ACCOUNT_FILE` | Optional | Path to service account JSON key (default `google-service-account.json`) or inline `GOOGLE_SERVICE_ACCOUNT_JSON` |
| `FLASK_SECRET_KEY` | Optional | Random secret string for signed login session cookies |
| `BREVO_API_KEY`, `BREVO_SENDER_EMAIL` | Optional (free) | [Brevo](https://www.brevo.com) HTTPS email API (300/day free, works on Render free tier where SMTP ports 465/587 are blocked) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` | Optional | Local/paid-host SMTP fallback (e.g., `smtp.gmail.com` port `587` with a 16-char Gmail App Password) |

<details>
<summary><strong>Google Sign-In & Google Sheets Setup Guide</strong></summary>

1. **Google Sign-In (`GOOGLE_CLIENT_ID`):**
   - Go to **Google Cloud Console → APIs & Services → Credentials → Create OAuth client ID (Web application)**.
   - Add **Authorized JavaScript origins**: `http://localhost:8000` and `http://127.0.0.1:8000` (plus your deployed HTTPS origin).
   - Copy the Client ID into `GOOGLE_CLIENT_ID` in `.env`.
2. **Google Sheets (`GOOGLE_SHEET_ID` + Service Account):**
   - Enable the **Google Sheets API** in the same Cloud project.
   - Create a **Service Account**, generate a JSON key, save it as `google-service-account.json` (excluded from Git via `.gitignore`), or paste its contents into `GOOGLE_SERVICE_ACCOUNT_JSON`.
   - Create a blank Google Sheet, copy its ID from the URL into `GOOGLE_SHEET_ID`, and **Share** the sheet as **Editor** with the service account's `client_email`.
   - Saans automatically creates and migrates the `Users` and `Profiles` tabs on first sign-in.

</details>

### 3. Run Locally & Verify Tests

```powershell
# Start the local server (http://127.0.0.1:8000)
python wsgi.py

# Run unit & API integration tests (no network required)
pytest tests/test_api.py tests/test_core.py -v
```

> **Note:** Open `http://127.0.0.1:8000` (or `http://localhost:8000`) — Chromium requires `localhost` / `127.0.0.1` or HTTPS for browser Geolocation and Google Sign-In popup/button flows.

---

## API Reference

| Method & Path | Description |
|---|---|
| `GET /` | Serves the single-page web application (`templates/index.html`) |
| `GET /api/health` | Health check (`{"ok": true}`) |
| `GET /api/config` | Public feature flags (Google auth/Sheets enabled, SMTP enabled, Gemini model availability) |
| `GET /api/search?q=...` | Searches 154 Indian cities + Open-Meteo India geocoding |
| `GET /api/geocode?q=...` & `GET /api/ip-location` | Coordinate resolution & IP fallback inside India bounds |
| `GET /api/air` | Current NAQI, PM2.5/PM10, 36-hour bias-scaled forecast, weather, and provider audit trail |
| `GET /api/leaderboard` | Worst-to-cleanest AQI ranking across Indian cities |
| `POST /api/plan` | Builds full personalized household safety plan (deterministic + optional Gemini enhancement) |
| `POST /api/chat` | Conversational Q&A for "Ask Saans" grounded in live data & user context |
| `POST /api/email-report` | Sends formatted HTML + plain-text AQI report via configured SMTP server |
| `POST /api/auth/google`, `GET /api/auth/me`, `POST /api/auth/logout` | Google Sign-In ID token verification & signed session management |
| `POST /api/account` | Updates signed-in user health/lifestyle profile & `email_rules` automation schedule |
| `GET /api/profiles`, `POST /api/profiles`, `DELETE /api/profiles/<id>` | CRUD for saved multi-location household & indoor environment profiles |

---

## Project Structure

```text
saans-air-assistant/
├── wsgi.py                      # Entry point
├── pyproject.toml               # Ruff (lint + McCabe max-complexity=9), Mypy & Pytest config
├── Dockerfile                   # Container image for Cloud Run / Render
├── Procfile                     # Gunicorn production start command
├── requirements.txt             # Production Python dependencies
├── .github/workflows/ci.yml     # GitHub Actions CI (Ruff, Mypy, Pytest, Node JS checks & tests)
├── saans/
│   ├── app.py                   # Flask app factory, security hooks, Blueprint wiring, error handlers
│   ├── routes_air.py            # Air Blueprint (/api/air, /api/search, /api/geocode, /api/plan, /api/chat)
│   ├── routes_auth.py           # Auth Blueprint (/api/auth/*, /api/account, /api/profiles CRUD)
│   ├── email_delivery.py        # Email validation, Brevo HTTPS + SMTP delivery, scheduler & Blueprint
│   ├── email_reports.py         # Plain-text and XSS-escaped HTML detailed air report formatting
│   ├── aq.py                    # Ground/model orchestrator, 10-min cache, forecast bias calibration
│   ├── aqi.py                   # India NAQI (CPCB) sub-index breakpoints & categories
│   ├── cache.py                 # Thread-safe in-memory TTL cache & rate limiter
│   ├── cities.py                # 154 Indian cities + India bbox, haversine & reverse geocode helpers
│   ├── config.py                # Typed environment config loader
│   ├── engine.py                # Deterministic verdict, cleanest-window, CADR & CO₂ engine
│   ├── suggestions.py           # Profile-aware routine, sensitivity, activity & workspace suggestions
│   ├── errors.py                # Typed domain exceptions (ValidationError, AQUnavailable, GeminiError)
│   ├── gemini.py                # Gemini REST client with header auth & model fallback
│   ├── narrative.py             # Strict Gemini prompt builder, JSON validation & fallback merger
│   ├── net.py                   # Resilient HTTP helpers with secret scrubbing
│   ├── providers.py             # OpenAQ v3, CPCB (data.gov.in), Open-Meteo & MET Norway clients
│   ├── sheets_schema.py         # Google Sheets tab headers and row serialization helpers
│   └── sheets_store.py          # Google Sheets CRUD persistence for Users & multi-location Profiles
├── templates/
│   └── index.html               # Accessible single-page UI (My air, India now, Profile, Data & method)
├── static/
│   ├── css/app.css              # Responsive design system, dark/light themes, floating chat UI
│   ├── js/
│   │   ├── app.js               # Client state coordinator & initialization
│   │   ├── alerts.js            # Toasts, AQI alert banner & browser push notifications
│   │   ├── board.js             # India Now 154-city leaderboard view
│   │   ├── chart.js             # 36-hour PM2.5 SVG forecast & reference threshold renderer
│   │   ├── chat.js              # Floating Ask Saans drawer & staggered typing renderer
│   │   ├── dom.js               # Safe textContent DOM builders (XSS-safe)
│   │   ├── email_timer_ui.js    # Multi-rule automated email schedule UI controller
│   │   ├── i18n.js              # English / Hindi translations, personas & top-10 city presets
│   │   ├── location.js          # Browser GPS & server IP location detection
│   │   ├── particles.js         # Adaptive sky & AQI particle canvas engine
│   │   ├── profile_ui.js        # Saved places switcher & Google Sheets profile dashboard
│   │   ├── render_hero.js       # Hero AQI gauge, weather strip, pollutants & sparkline renderer
│   │   ├── render_plan.js       # Verdicts, forecast, purifier sizer, commute CO₂ & trail renderer
│   │   ├── search.js            # Shared accessible Indian city/area autocomplete combobox
│   │   ├── share.js             # Canvas AQI card generator, direct email & WhatsApp share
│   │   ├── theme.js             # Early dark/light theme initializer
│   │   └── sw.js                # Service Worker PWA cache
│   ├── favicon.svg
│   └── manifest.json
└── tests/
    ├── conftest.py
    ├── js/saans.test.mjs        # Node built-in unit tests for i18n, presets & forecast labels
    ├── test_api.py              # API, auth, Sheets mock, email timer, CSRF/security & validation tests
    ├── test_core.py             # NAQI breakpoints, provider parsing, engine math & weather tests
    ├── test_gemini_geo.py       # Gemini fallback/scrubbing, reverse geocode & Hindi plan tests
    └── test_store_and_security.py # COOP/Permissions-Policy headers, auth rate limit & Sheets guards
```

---

## Deployment

### Render
1. Create a **New Web Service** connected to your repository.
2. **Build Command:** `pip install -r requirements.txt`
3. **Start Command:** `gunicorn wsgi:app --workers 2 --threads 8 --timeout 60`
4. Add your environment variables (`OPENAQ_API_KEY`, `DATA_GOV_API_KEY`, `GEMINI_API_KEY`, `TRUST_PROXY=1`, plus optional Google Auth/Sheets & SMTP keys).

### Google Cloud Run
```bash
gcloud run deploy saans \
  --source . \
  --region asia-south1 \
  --allow-unauthenticated \
  --set-env-vars GEMINI_API_KEY=...,OPENAQ_API_KEY=...,DATA_GOV_API_KEY=...
```

---

## Evaluation Sample Inputs (Built-In One-Click Examples)

In Guest Mode, expand **Your household** in the sidebar to test these built-in sample scenarios immediately:
1. **`Family with two kids, Delhi`** — children sensitivity (`car`, `9 km × 5 d/wk`, no purifier)
2. **`Noida car commuter`** — high daily commute (`car`, `22 km × 5 d/wk`, `150 CFM` purifier)
3. **`Older couple, Lucknow`** — seniors + respiratory care (`wfh`, `70 CFM` purifier)
4. **`Student cyclist, Pune`** — active outdoor cyclist (`cycle`, `6 km × 6 d/wk`)

---

## Security & Honest Disclaimers

- **Security:** Request payloads capped at 16 KB, strict Content Security Policy (CSP), zero `innerHTML` for API/LLM content (DOM built with `textContent`), IP rate limiting on AI endpoints, API keys sent via headers and redacted from error logs.
- **Live Index Note:** Official CPCB NAQI uses 24-hour pollutant averages; Saans applies the same CPCB breakpoints to the latest hourly reading and labels it as a live index.
- **Indicative Rules of Thumb:** Cigarette equivalents (`~22 µg/m³ ≈ 1 cigarette/day`) and commute $\text{CO}_2$ factors are educational estimates, not clinical or audited carbon-accounting figures.
- **Guidance Only:** Saans provides environmental planning suggestions, not medical advice.
