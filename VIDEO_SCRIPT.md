# Saans — 5-Minute Comprehensive Video Presentation & Demo Script

**Project:** Saans — Smart Air Analytics & Notification System  
**Track:** PromptWars by Hack2skill — Challenge 6: Urban Air Quality Assistant  
**Target Duration:** ~5 minutes (at a relaxed ~135–145 words/min demo pace with UI pauses)  
**Developer:** Shubham Kumar  

---

## Pre-Recording Checklist

- Open the live app (`https://saans-ai-assistant.onrender.com` or `http://127.0.0.1:8000`) in Chrome at **100% zoom**.
- Keep two tabs/windows ready if helpful:
  1. **Guest / Incognito window** (for showing instant Guest Mode + 4 example household personas).
  2. **Signed-in window** (with Google Sign-In active, 2+ saved location profiles like *Home* and *Office*, and at least 1–2 automated email rules configured).
- Start on **Delhi** or another high-AQI city so the NAQI ring, haze particles, 36-hour PM2.5 threshold chart, and purifier sizing immediately demonstrate rich contrast.
- Pause ~1 second after clicking tabs, opening modals, or toggling language so viewers can read the smooth animations clearly.

---

## Scene-by-Scene Script (5:00 Total)

### Scene 1: Hook, Problem Statement & Vision (0:00 – 0:30)

**[SCREEN]**  
Start on the **My air (`#air`)** hero screen showing **Saans — Smart Air Analytics & Notification System** loaded for Delhi, with the glowing India NAQI ring, dynamic sky particles, and compact mobile-ready header.

**[VOICEOVER]**  
> "Every winter across Indian cities, millions of families open an air-quality app, see a number like AQI 320, and still have zero clarity on what to actually do next.
>
> Is it safe for a child to walk to school at 8 AM? Which two hours today will have the cleanest air for a jog? Is a bedroom air purifier strong enough for that room size? And most importantly — is that AQI coming from a real ground monitor nearby, or just a smoothed satellite model?
>
> Hi, I'm **Shubham Kumar**, and for **PromptWars by Hack2skill — Challenge 6**, I built **Saans — Smart Air Analytics & Notification System**: a full-stack, AI-assisted urban air quality platform covering **154 Indian cities** that converts live environmental telemetry into an honest, hyper-personalized daily breathing plan."

---

### Scene 2: Live Telemetry Pipeline, Refresh Animation & Hero Insights (0:30 – 1:15)

**[SCREEN]**  
Point to the city search bar (`Search any Indian city, town or area…`), click **Refresh** briefly to showcase the dual-ring radar loader (`Location`, `Ground Sensors`, `Forecast & Weather`) hiding stale values until real data returns, then highlight the smooth reveal: one-line **Location + Weather/Day pill**, **Current weather conditions**, **Measured badge**, **6 pollutant cards**, **7-day trend sparkline**, **Exposure facts** (cigarettes/day + `×WHO`), and **Alerts** button.

**[VOICEOVER]**  
> "Let's look at how Saans gathers and presents live data right at the top. Users can either allow automatic **GPS / IP location detection** within India's geographic bounds or search across **154 Indian cities and areas**. Notice that whenever you refresh or switch locations, Saans clears stale metrics and displays an animated **sensor-sync radar** until fresh data arrives — and if every upstream provider goes down, it honestly shows an error instead of inventing fake numbers.
>
> Behind the scenes, our multi-provider pipeline prioritizes **OpenAQ v3** ground monitors within a 30-kilometer bounding box, then falls back to **CPCB real-time stations via data.gov.in**, strictly rejecting any reading older than **4 hours** or containing implausible sensor spikes. If no ground station answers, it falls back seamlessly to the **Copernicus CAMS model** and labels every single metric as **Measured** or **Model estimate**.
>
> We also fetch temperature, humidity, wind speed, and sky conditions from **Open-Meteo Weather**, backed by an automatic **MET Norway** fallback so weather cards stay online even when cloud hosting IPs are rate-limited. Right here in the hero, you get your **India NAQI score**, **Breathing Score out of 100**, pollutant breakdowns (`PM2.5`, `PM10`, `NO₂`, `O₃`, `SO₂`, `CO`), a **7-day local trend sparkline**, daily **cigarette equivalents**, **WHO guideline multiples**, and opt-in **browser AQI spike alerts**."

---

### Scene 3: Cleanest Window, Daily Routine, Purifier Sizing & Commute $\text{CO}_2$ (1:15 – 2:00)

**[SCREEN]**  
Scroll down gently (notice the **smart sticky header** hiding on scroll down and reappearing on scroll up). Highlight **What is safe today**, **The next 36 hours** PM2.5 chart (pointing out the India `60` and WHO `15` dashed lines and cleanest 2h highlight), **Your day**, **Indoor air** (drag the room size or purifier CADR input live), and **A lower-emission routine** (weekly commute $\text{CO}_2$ bars).

**[VOICEOVER]**  
> "As we scroll down, notice how the sticky header tucks away automatically to maximize reading space, and snaps right back when you scroll up.
>
> First, **What is safe today** gives clear **Go**, **Limit**, or **Avoid** verdicts for outdoor exercise, children and seniors, indoor ventilation, and N95 mask selection — all tightened automatically by one AQI band for sensitive groups.
>
> Next, **The next 36 hours** chart displays hourly PM2.5 forecasts compared against **India's 60 µg/m³** standard and the **WHO 15 µg/m³** guideline. Crucially, whenever live ground stations disagree with the global CAMS model right now, Saans applies **0.4× to 3.0× bias calibration** so smog peaks aren't underestimated — and automatically pinpoints the **cleanest upcoming 2-hour window** for outdoor errands.
>
> Below your morning, afternoon, and evening schedule, our **Indoor Air** panel includes an interactive **Purifier Sizing Calculator**. Enter your room's square footage, ceiling height, and purifier CADR in CFM, and it computes real **air changes per hour** against a **5 ACH** clean-room target — alongside tips tailored to your local cooling and road conditions.
>
> Finally, **A lower-emission routine** turns your daily travel into weekly **kilograms of $\text{CO}_2$**, visually comparing car or motorbike trips against metro, bus, cycling, or working from home."

---

### Scene 4: Guest Mode vs Signed-In Quick Place Switching (2:00 – 2:30)

**[SCREEN]**  
Open the **Your household** sidebar: show the 4 built-in **Try an example** buttons (click *"Family with two kids, Delhi"* or adjust a toggle and click **Build my plan** to show the plan updating smoothly without re-triggering location detection). Then switch to the signed-in view and show the compact **Places** pill strip right above **Your household** (highlighting how it remains cleanly visible on both desktop and mobile).

**[VOICEOVER]**  
> "Saans works immediately with zero friction in **Guest Mode**. Anyone can click one of four built-in household personas — like a family with kids in Delhi or a student cyclist in Pune — or customize care members, commute mode, and room size, then click **Build my plan**. Notice the plan refreshes cleanly in place without unnecessarily re-detecting your location, and guest inputs are never stored anywhere.
>
> Once you sign in with **Google**, Saans automatically loads your saved location profile — or detects your current location if you haven't created one yet. A sleek **Places switcher** sits cleanly above the sidebar on both desktop and mobile, allowing one-tap switching between **Home**, **Office**, or any other saved spot — while any temporary tweaks in the sidebar preview today's plan without overwriting your saved profile."

---

### Scene 5: Profile Dashboard, Google Sheets Sync & Automated Email Rules (2:30 – 3:30)

**[SCREEN]**  
Click **Profile (`#profile`)** in the navigation bar. Walk through:
1. **Personal Health & Routine Profile** (Display name, Home city, Alert AQI threshold, Age group, Occupation, Sensitivities checkboxes, Routine window, Outdoor activity, Mask preference).
2. **Add / Edit Location Profile** (Location search + `Use current`, Household & Commute, Purifier specs, and **Location & indoor environment**: Place type, Road & dust exposure, Floor level, Cooling/airflow, Notes).
3. **Automated Email Timer & Alerts** form (`+ New rule`, Rule name, Condition dropdown, Trigger AQI threshold / IST time / Interval, Target location) → scroll to **Your automated email rules** cards (`Active/Paused`, `Pause`, `Edit`, `Delete` confirmation modal) and **Your saved locations** cards (`Use on My air`, `Edit`, `Delete`).
4. Briefly jump back to **My air** to show the **Personal Recommendations (`#sec-personal`)** section generated from that profile!

**[VOICEOVER]**  
> "Let's open the **Profile Dashboard**, backed persistently by **Google Identity Services** and a live **Google Sheets** datastore with dedicated `Users` and `Profiles` tabs.
>
> On the left, users build a detailed **health and lifestyle profile**: age group, occupation, specific sensitivities like asthma, sinus allergies, COPD, or heart conditions, plus preferred routine window, favorite outdoor activity, and mask preference.
>
> On the right, users can save **multiple location profiles** — such as Home, Office, or Parents' place — each with granular **indoor environment context**: whether it faces a busy main road, sits on a ground floor or high-rise, or uses split AC versus a desert cooler drawing outdoor air. Every delete action is protected by a confirmation dialog, and back on **My air**, all of those details drive a dedicated **Personal Recommendations** grid tailored specifically to you.
>
> Below that is our **Automated Email Timer & Alerts** system. Users can create up to **8 named rules** — triggering automatically when AQI crosses a custom threshold, daily at a scheduled IST time, both, or on an N-hour interval for any saved location. Each saved rule appears in an organized card grid where you can pause, edit, or delete it anytime."

---

### Scene 6: One-Tap Brevo/SMTP Email Reports & WhatsApp Card Sharing (3:30 – 4:05)

**[SCREEN]**  
Return to **My air**, scroll to the compact **Email & WhatsApp** card (`#sec-email`). Click **Email me** (or type a recipient in the inset **Send** pill bar), then click **WhatsApp** (mentioning the clipboard AQI card PNG + pre-filled report) and **Save AQI card**.

**[VOICEOVER]**  
> "Sharing insights is just as effortless. Signed-in users get a one-click **Email me** button, plus an inline recipient bar to send a full HTML and plain-text air quality report directly from the backend.
>
> Because cloud platforms like Render's free tier block outbound SMTP ports `465` and `587`, I engineered dual email delivery: **Brevo HTTPS API over port 443** for cloud deployments alongside standard **SMTP TLS/SSL** for local or paid servers — powering both instant reports and our background scheduler thread.
>
> Right alongside email, users can generate a dark-or-light themed **AQI Summary Card PNG** on HTML5 Canvas, save it locally, or click **WhatsApp** to share the full report text alongside the AQI card seamlessly via native mobile share sheets or clipboard paste on desktop — with status alerts auto-clearing cleanly after three seconds."

---

### Scene 7: Guardrailed Gemini AI, "Ask Saans" Chat & Bilingual Support (4:05 – 4:40)

**[SCREEN]**  
Click the glowing **Ask Saans** floating button in the bottom-right corner. Click a prompt chip or ask *"Is a 5 PM outdoor run safe with my asthma profile?"*, watch the typing reply stream in, then toggle **English → हिन्दी** in the header to show the full Hindi plan and UI.

**[VOICEOVER]**  
> "Now let's highlight how **Generative AI** is built safely inside Saans. Click the floating **Ask Saans** button and you get a real-time conversational assistant that knows today's live AQI, 36-hour cleanest window, weather, your active location's indoor environment, and your full signed-in health profile.
>
> Crucially, for **PromptWars**, we strictly separate **calculation** from **generation**. A deterministic Python engine computes every single AQI value, threshold, purifier CFM, and $\text{CO}_2$ number first. **Google Gemini** never invents numbers — it only receives those verified facts to craft personalized explanations, instant **English and Hindi** translations, and chat answers, guarded by strict JSON schema validation, prompt-injection isolation, and automatic rule-based fallback if the LLM is unavailable."

---

### Scene 8: All-India Leaderboard, Data & Method Transparency & Closing (4:40 – 5:00)

**[SCREEN]**  
Click **India now (`#india`)** to show the searchable ranking of 154 Indian cities, then click **Data and method (`#about`)** showing the live service status cards, 4-step pipeline, calculation benchmarks, and your **Shubham Kumar** developer card (Portfolio, GitHub, LinkedIn).

**[VOICEOVER]**  
> "Finally, **India now** gives a live, searchable leaderboard across **154 Indian cities** ranked worst-to-cleanest, while **Data and method** transparently documents every live connected service, our 4-step telemetry pipeline, CPCB and WHO benchmarks, honest limitations, and my developer links — all backed by **81 automated unit and API tests**.
>
> Built with Python, Flask, Gemini AI, Google Sheets, Brevo, and vanilla JavaScript — **Saans** makes clean-air decisions clear, honest, and personal for every Indian household. Thank you for watching!"

---

## Quick Timing Summary

| Segment | Time | Key Focus |
|---|---|---|
| **1. Intro & Problem** | `0:00 – 0:30` | Why raw AQI isn't enough; introducing **Saans** for Challenge 6 |
| **2. Live Telemetry & Hero** | `0:30 – 1:15` | OpenAQ/CPCB/CAMS, MET Norway weather fallback, radar loader, NAQI & exposure metrics |
| **3. Daily Plan, Purifier & $\text{CO}_2$** | `1:15 – 2:00` | Smart scroll header, Go/Limit/Avoid verdicts, 36h bias-scaled chart, 5 ACH purifier & $\text{CO}_2$ |
| **4. Guest Mode & Place Switcher** | `2:00 – 2:30` | 4 personas, smooth Build My Plan update, compact Places pill strip |
| **5. Profile & Automated Rules** | `2:30 – 3:30` | Google Sign-In + Sheets (`Users`/`Profiles`), indoor environment, multi-rule `email_rules` |
| **6. Email & WhatsApp Sharing** | `3:30 – 4:05` | Brevo HTTPS (`443`) + SMTP fallback, 1-click Email me, Canvas AQI card & WhatsApp |
| **7. Guardrailed GenAI & Bilingual** | `4:05 – 4:40` | Floating **Ask Saans** chat, deterministic math vs Gemini guardrails, English/हिन्दी |
| **8. India Board, Method & Close** | `4:40 – 5:00` | 154-city leaderboard, Data & Method architecture cards, 81 tests, Shubham Kumar links |

---

## LinkedIn Submission Post Template

> Excited to share my submission for **PromptWars by Hack2skill — Challenge 6: Urban Air Quality Assistant**!
>
> Meet **Saans (Smart Air Analytics & Notification System)** — turning live Indian ground-station and atmospheric forecast data into actionable daily breathing plans for households across **154 Indian cities**.
>
> **Key Engineering & GenAI Highlights:**
> - **Deterministic Safety Engine First:** Calculates CPCB India NAQI, personal sensitivity thresholds, cleanest 2h outdoor window, room purifier CADR (`5 ACH`), and weekly commute $\text{CO}_2$ math without LLM hallucination risk.
> - **Guardrailed Gemini AI:** Converts verified telemetry + user context into bilingual **English & Hindi** guidance and powers the floating **Ask Saans** assistant with schema validation, prompt-injection defense, and rule-based fallback.
> - **Resilient Data & Notification Stack:** OpenAQ v3 + CPCB `data.gov.in` + Copernicus CAMS (`0.4×–3×` bias calibration), Open-Meteo + **MET Norway** weather fallback, **Google Sign-In + Google Sheets** multi-location profiles, automated **Brevo HTTPS / SMTP** email alert rules, and WhatsApp AQI card sharing — backed by **81 automated tests**.
>
> Live App: `https://saans-ai-assistant.onrender.com`  
> Portfolio: `https://portfolio-mxx7.onrender.com/`  
> GitHub: `https://github.com/ShubhamAIML`  
> LinkedIn: `https://www.linkedin.com/in/shubham-kumar-016b6816b/`
>
> #PromptWars #Hack2skill #GenerativeAI #GeminiAI #AirQuality #Python #Flask #FullStack #ClimateTech
