"""Deterministic recommendation engine.

All numbers, go/limit/avoid verdicts, best-time windows, purifier sizing and CO2 maths are
computed HERE, in plain code, from live data + the household profile. Gemini (narrative.py)
only rewrites the wording/justification on top - so the app still gives correct, personalised
advice when the AI is down, and the AI can never change a number.
"""
from __future__ import annotations

import datetime as dt
import math

from . import aqi as aqimod
from .errors import ValidationError

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
WHO_PM25_24H = 15.0      # WHO 2021 air-quality guideline, 24-h mean, ug/m3
CIG_PM25 = 22.0          # Berkeley Earth rule of thumb: 22 ug/m3 PM2.5 for 24 h ~ 1 cigarette
TARGET_ACH = 5           # air changes per hour aimed for on smog days (common 4-6 guidance)

# Breathing score band boundaries: (AQI threshold, score floor)
# Score = 100 at AQI 0, grades down continuously
_SCORE_BANDS = [(50, 100), (100, 80), (150, 60), (200, 40), (300, 20), (500, 0)]

MEMBERS = ("children", "seniors", "respiratory", "pregnant")
LANGS = ("en", "hi")
AGE_GROUPS = ("", "under_18", "18_35", "36_55", "56_plus")
OCCUPATIONS = ("", "indoor_desk", "hybrid", "field_outdoor", "student", "homemaker", "athlete")
SENSITIVITIES = (
    "asthma", "allergic_sinus", "copd_bronchitis",
    "heart_bp", "migraine_smoke", "eye_throat_irritation",
)
ROUTINE_WINDOWS = ("", "early_morning", "morning", "afternoon", "evening", "night")
OUTDOOR_ACTIVITIES = ("", "walking", "running", "cycling", "yoga_outdoor", "sports", "minimal")
MASK_PREFS = ("", "n95_ffp2", "kn95_kf94", "surgical", "none")
PLACE_TYPES = ("", "home", "office", "parents", "school_hostel", "other")
ROAD_PROXIMITIES = ("", "busy_main", "moderate_street", "quiet_residential")
FLOOR_LEVELS = ("", "ground_low", "mid_floor", "high_rise")
VENTILATION_TYPES = ("", "ac_sealed", "central_hvac", "desert_cooler", "natural_open")
EMAIL_CONDITIONS = ("aqi_above", "daily_time", "both", "interval_hours")

# g CO2e per passenger-km. INDICATIVE rounded figures (India grid for EV/metro) - one place to
# update them; surfaced in the UI as estimates, not audited numbers.
COMMUTE = {
    "wfh": ("Work from home / no commute", 0),
    "walk": ("Walk", 0),
    "cycle": ("Cycle", 0),
    "metro": ("Metro / local train", 30),
    "bus": ("Bus", 40),
    "two_wheeler": ("Two-wheeler (petrol)", 50),
    "auto": ("Auto-rickshaw (CNG)", 70),
    "carpool": ("Carpool (3 in a car)", 57),
    "ev_car": ("Electric car (solo)", 100),
    "car": ("Car (petrol, solo)", 170),
}
SLOTS = (("morning", 6, 11), ("afternoon", 11, 16), ("evening", 16, 21))


# --------------------------------------------------------------------------- validation
def _num(v, lo, hi, name, default=None):
    if v is None:
        if default is None:
            raise ValidationError(f"{name} is required")
        return default
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValidationError(f"{name} must be a number")
    if not lo <= v <= hi:
        raise ValidationError(f"{name} must be between {lo} and {hi}")
    return float(v)


SQFT_TO_SQM = 0.09290304
FT_TO_M = 0.3048
CFM_TO_M3H = 1.6990108


def _parse_int_clamped(raw_val, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(float(raw_val))))
    except (TypeError, ValueError):
        return default


def _parse_hhmm(raw_val) -> str:
    t = str(raw_val or "07:30").strip()[:5]
    valid = len(t) == 5 and t[2] == ":" and t[:2].isdigit() and t[3:].isdigit()
    if valid and 0 <= int(t[:2]) <= 23 and 0 <= int(t[3:]) <= 59:
        return t
    return "07:30"


def _resolve_pair(
    home: dict,
    imp_key: str,
    imp_bounds: tuple[float, float, int],
    met_key: str,
    met_bounds: tuple[float, float, float, int],
    factor: float,
) -> tuple[float, float]:
    if imp_key in home and home.get(imp_key) is not None:
        imp_v = _num(home.get(imp_key), imp_bounds[0], imp_bounds[1], f"home.{imp_key}")
        return imp_v, round(imp_v * factor, imp_bounds[2])
    met_v = _num(home.get(met_key), met_bounds[0], met_bounds[1], f"home.{met_key}", met_bounds[2])
    return round(met_v / factor, 1), met_v


def clean_profile(raw) -> dict:
    """Validate and normalize household, commute, room, and environment fields."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValidationError("profile must be an object")
    members = raw.get("members", [])
    if not isinstance(members, list) or any(m not in MEMBERS for m in members):
        raise ValidationError(f"members must be a list drawn from {list(MEMBERS)}")
    commute, home = raw.get("commute") or {}, raw.get("home") or {}
    if not isinstance(commute, dict) or not isinstance(home, dict):
        raise ValidationError("commute and home must be objects")
    mode = commute.get("mode", "wfh")
    if mode not in COMMUTE:
        raise ValidationError(f"commute.mode must be one of {list(COMMUTE)}")
    lang = raw.get("lang", "en")
    if lang not in LANGS:
        raise ValidationError(f"lang must be one of {list(LANGS)}")

    room_sqft, room_sqm = _resolve_pair(home, "room_sqft", (40, 2000, 2), "room_sqm", (4, 150, 15.0, 2), SQFT_TO_SQM)
    ceiling_ft, ceiling_m = _resolve_pair(home, "ceiling_ft", (7, 16, 2), "ceiling_m", (2.2, 5, 2.7, 2), FT_TO_M)
    cadr_cfm, cadr_m3h = _resolve_pair(home, "purifier_cadr_cfm", (0, 1200, 1), "purifier_cadr_m3h", (0, 2000, 0.0, 1), CFM_TO_M3H)

    raw_env = raw.get("environment")
    env_raw = raw_env if isinstance(raw_env, dict) else {}
    return {
        "members": sorted(set(members)),
        "commute": {
            "mode": mode,
            "km": _num(commute.get("km"), 0, 150, "commute.km", 0.0),
            "days": int(_num(commute.get("days"), 0, 7, "commute.days", 5.0)),
        },
        "home": {
            "room_sqm": room_sqm, "ceiling_m": ceiling_m, "purifier_cadr_m3h": cadr_m3h,
            "room_sqft": room_sqft, "ceiling_ft": ceiling_ft, "purifier_cadr_cfm": cadr_cfm,
        },
        "environment": {
            "place_type": _clean_enum(env_raw.get("place_type"), PLACE_TYPES),
            "road_proximity": _clean_enum(env_raw.get("road_proximity"), ROAD_PROXIMITIES),
            "floor_level": _clean_enum(env_raw.get("floor_level"), FLOOR_LEVELS),
            "ventilation_type": _clean_enum(env_raw.get("ventilation_type"), VENTILATION_TYPES),
            "location_notes": " ".join(str(env_raw.get("location_notes") or "").split())[:160],
        },
        "lang": lang,
    }


def _clean_enum(val, allowed: tuple[str, ...]) -> str:
    s = str(val or "").strip()
    return s if s in allowed else ""


def _clean_email_rules_list(raw_rules, default_aqi: int) -> list[dict]:
    if not isinstance(raw_rules, list):
        return []
    cleaned = []
    for rl in raw_rules[:8]:
        if not isinstance(rl, dict):
            continue
        rc = str(rl.get("condition") or "aqi_above").strip()
        cleaned.append({
            "rule_id": str(rl.get("rule_id") or "").strip()[:24],
            "label": " ".join(str(rl.get("label") or "Auto alert").split())[:40],
            "enabled": bool(rl.get("enabled", True)),
            "condition": rc if rc in EMAIL_CONDITIONS else "aqi_above",
            "schedule_time": _parse_hhmm(rl.get("schedule_time")),
            "interval_hours": _parse_int_clamped(rl.get("interval_hours", 6), 6, 1, 24),
            "location_id": str(rl.get("location_id") or "").strip()[:32],
            "alert_aqi": _parse_int_clamped(rl.get("alert_aqi", default_aqi), default_aqi, 50, 500),
            "last_sent_at": str(rl.get("last_sent_at") or "").strip()[:40],
        })
    return cleaned


def clean_account(raw) -> dict:
    """Validate and normalize optional signed-in user profile details."""
    if not raw or not isinstance(raw, dict):
        return {}
    sens_in = raw.get("sensitivities") or []
    sens = sorted({str(s).strip() for s in sens_in if str(s).strip() in SENSITIVITIES}) if isinstance(sens_in, list) else []
    alert_aqi = _parse_int_clamped(raw.get("alert_aqi", 150), 150, 50, 500)
    email_cond = _clean_enum(raw.get("email_condition"), EMAIL_CONDITIONS) or "aqi_above"
    rules_clean = _clean_email_rules_list(raw.get("email_rules"), alert_aqi)
    return {
        "display_name": " ".join(str(raw.get("display_name") or "").split())[:60],
        "phone": " ".join(str(raw.get("phone") or "").split())[:30],
        "home_city": " ".join(str(raw.get("home_city") or "").split())[:60],
        "alert_aqi": alert_aqi,
        "health_notes": " ".join(str(raw.get("health_notes") or "").split())[:300],
        "age_group": _clean_enum(raw.get("age_group"), AGE_GROUPS),
        "occupation": _clean_enum(raw.get("occupation"), OCCUPATIONS),
        "sensitivities": sens,
        "routine_window": _clean_enum(raw.get("routine_window"), ROUTINE_WINDOWS),
        "outdoor_activity": _clean_enum(raw.get("outdoor_activity"), OUTDOOR_ACTIVITIES),
        "mask_preference": _clean_enum(raw.get("mask_preference"), MASK_PREFS),
        "email_auto_enabled": bool(raw.get("email_auto_enabled", False)) or any(r["enabled"] for r in rules_clean),
        "email_condition": email_cond,
        "email_schedule_time": _parse_hhmm(raw.get("email_schedule_time")),
        "email_interval_hours": _parse_int_clamped(raw.get("email_interval_hours", 6), 6, 1, 24),
        "email_location_id": str(raw.get("email_location_id") or "").strip()[:32],
        "email_last_sent_at": str(raw.get("email_last_sent_at") or "").strip()[:40],
        "email_rules": rules_clean,
    }


# --------------------------------------------------------------------------- helpers
def fmt_hour(h: int) -> str:
    h %= 24
    return f"{h % 12 or 12} {'am' if h < 12 else 'pm'}"


def fmt_range(h1: int, h2: int) -> str:
    a, b = fmt_hour(h1), fmt_hour(h2)
    if a.split()[1] == b.split()[1]:
        return f"{a.split()[0]}–{b}"
    return f"{a}–{b}"


def effective_level(level: int, members: list[str]) -> int:
    return min(5, level + (1 if members else 0))


def _status(eff: int, go_max: int, limit_max: int) -> str:
    return "go" if eff <= go_max else "limit" if eff <= limit_max else "avoid"


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def _idx(pm25, pm10):
    return aqimod.naqi(pm25, pm10)


def block_stats(hourly: list[dict], now: dt.datetime, start_h: int, end_h: int) -> dict | None:
    """Average of the next occurrence of [start_h, end_h) using only not-yet-passed hours."""
    for day_offset in (0, 1):
        date = (now + dt.timedelta(days=day_offset)).date().isoformat()
        hrs = [h for h in hourly if h["date"] == date and start_h <= h["hour"] < end_h and not h["past"]]
        if hrs and any(h["pm25"] is not None for h in hrs):
            p25, p10 = _mean(h["pm25"] for h in hrs), _mean(h["pm10"] for h in hrs)
            idx = _idx(p25, p10)
            if idx:
                return {"date": date, "pm25": round(p25, 1) if p25 is not None else None,
                        "aqi": idx["value"], "level": idx["level"], "category": idx["category"],
                        "tomorrow": day_offset == 1}
    return None


def best_window(hourly: list[dict], now: dt.datetime, length: int = 2) -> dict | None:
    """Cleanest `length`-hour run between 6 am and 9 pm among the upcoming 30 hours."""
    horizon = now + dt.timedelta(hours=30)
    cands = [h for h in hourly
             if not h["past"] and h["pm25"] is not None and 6 <= h["hour"] <= 21 and dt.datetime.fromisoformat(h["t"]) <= horizon]
    best = None
    for i in range(len(cands) - length + 1):
        run = cands[i:i + length]
        t0 = [dt.datetime.fromisoformat(r["t"]) for r in run]
        if any((t0[j + 1] - t0[j]) != dt.timedelta(hours=1) for j in range(length - 1)):
            continue
        avg = sum(r["pm25"] for r in run) / length
        if best is None or avg < best[0]:
            best = (avg, run)
    if not best:
        return None
    avg, run = best
    start = dt.datetime.fromisoformat(run[0]["t"])
    p10 = _mean(r["pm10"] for r in run)
    idx = _idx(avg, p10)
    return {"label": fmt_range(run[0]["hour"], run[-1]["hour"] + 1),
            "start": run[0]["t"], "hours": length,
            "tomorrow": start.date() > now.date(),
            "avg_pm25": round(avg, 1), "aqi": idx["value"] if idx else None,
            "category": idx["category"] if idx else None}


# --------------------------------------------------------------------------- pieces
def mask_advice(eff: int, members: list[str]) -> dict:
    if eff <= 1:
        text, need = "Not needed today.", "none"
    elif eff == 2:
        text, need = "Optional for most people; sensible for sensitive family members near traffic.", "optional"
    elif eff == 3:
        text, need = "Wear a well-fitted N95/FFP2 outdoors, especially on roads.", "recommended"
    else:
        text, need = "Fitted N95/FFP2 outdoors, and keep trips short.", "essential"
    if "children" in members and eff >= 3:
        text += " For young children, avoid outdoor time instead of relying on masks; use a child-size mask only if they tolerate it."
    return {"need": need, "text": text}


def purifier_info(home: dict) -> dict:
    if "room_sqft" in home and "ceiling_ft" in home:
        vol_cuft = home["room_sqft"] * home["ceiling_ft"]
        vol = vol_cuft * (SQFT_TO_SQM * FT_TO_M)
    else:
        vol = home["room_sqm"] * home["ceiling_m"]
        vol_cuft = vol / (SQFT_TO_SQM * FT_TO_M)
    need = int(math.ceil(vol * TARGET_ACH / 10.0) * 10)
    need_cfm = int(math.ceil((vol_cuft * TARGET_ACH / 60.0) / 5.0) * 5)
    cadr = home["purifier_cadr_m3h"]
    cadr_cfm = home.get("purifier_cadr_cfm", round(cadr / CFM_TO_M3H, 1))
    ach = round(cadr / vol, 1) if cadr else 0.0
    status = ("none" if not cadr else "strong" if ach >= TARGET_ACH else "ok" if ach >= 3 else "undersized")
    return {"room_volume_m3": round(vol, 1), "room_volume_cuft": round(vol_cuft),
            "required_cadr_m3h": need, "required_cadr_cfm": need_cfm,
            "your_cadr_m3h": cadr, "your_cadr_cfm": cadr_cfm,
            "your_ach": ach, "target_ach": TARGET_ACH, "status": status}


def commute_options(commute: dict) -> dict:
    mode, km, days = commute["mode"], commute["km"], commute["days"]
    label, g = COMMUTE[mode]
    trips_km = km * 2 * days
    weekly = round(trips_km * g / 1000, 1)
    alts = []
    for m, (lab, gm) in COMMUTE.items():
        if m in (mode, "wfh") or gm >= g:
            continue
        if m == "cycle" and km > 8:
            continue
        if m == "walk" and km > 2:
            continue
        w = round(trips_km * gm / 1000, 1)
        alts.append({"mode": m, "label": lab, "g_per_km": gm, "weekly_kg": w,
                     "saved_kg": round(weekly - w, 1),
                     "saved_pct": round(100 * (weekly - w) / weekly) if weekly else 0})
    alts.sort(key=lambda a: a["saved_kg"], reverse=True)
    wfh_day = round(km * 2 * g / 1000, 1) if (days > 1 and mode != "wfh") else 0.0
    return {"mode": mode, "label": label, "g_per_km": g, "km_one_way": km, "days": days,
            "weekly_kg": weekly, "alternatives": alts[:4], "wfh_one_day_saves_kg": wfh_day,
            "applicable": mode != "wfh" and km > 0 and days > 0}


# --------------------------------------------------------------------------- verdicts
def verdicts(air: dict, profile: dict, best: dict | None) -> list[dict]:
    members = profile["members"]
    lvl = air["current"]["naqi"]["level"]
    eff = effective_level(lvl, members)
    aqi_v, cat = air["current"]["naqi"]["value"], air["current"]["naqi"]["category"]
    out = []

    def add(id_, label, status, detail, why):
        out.append({"id": id_, "label": label, "status": status, "detail": detail, "why": why})

    if "children" in members:
        s = _status(eff, 1, 2)
        add("kids", "Children playing outdoors", s,
            {"go": "Fine for normal outdoor play.",
             "limit": "Keep it to ~30–45 min, away from busy roads; stop if they cough.",
             "avoid": "Move play indoors today (indoor games, a purifier on in their room)."}[s],
            f"Children breathe faster and their lungs are still developing, so Saans treats today's AQI {aqi_v} ({cat}) one band worse for them.")
    if "seniors" in members or "respiratory" in members or "pregnant" in members:
        s = _status(eff, 1, 2)
        add("sensitive", "Walks for sensitive family members", s,
            {"go": "A gentle walk is fine.",
             "limit": "Short, slow walk in the cleanest window; carry any prescribed inhaler.",
             "avoid": "Skip the outdoor walk; do indoor movement instead."}[s],
            "Older adults, pregnancy and heart/lung conditions raise the health risk from fine particles, so the thresholds are stricter.")
    s = _status(effective_level(lvl, members), 1, 2)
    add("exercise", "Outdoor exercise / jogging", s,
        {"go": "Good to go.",
         "limit": "Keep intensity light and the session short.",
         "avoid": "Exercise indoors - hard breathing pulls far more particles deep into the lungs."}[s],
        f"Intense exercise multiplies how much air (and PM2.5) you inhale; at AQI {aqi_v} the extra dose outweighs the benefit outdoors.")
    m = mask_advice(eff, members)
    s = {"none": "go", "optional": "go", "recommended": "limit", "essential": "avoid"}[m["need"]]
    add("commute", "Commute & errands", s, m["text"],
        "Roadside air is typically dirtier than the area average; a properly fitted N95/FFP2 filters most fine particles, cloth masks don't.")
    if lvl <= 1:
        s, d = "go", "Open windows freely."
    elif best is not None and best["aqi"] is not None and best["aqi"] <= 100:
        s = "limit"
        d = f"Keep windows shut now; air the house briefly around {best['label']}{' tomorrow' if best['tomorrow'] else ''}."
    else:
        s, d = "avoid", "Keep windows and doors shut; rely on a purifier."
    add("ventilation", "Opening windows", s, d,
        "Indoor PM follows outdoor PM when windows are open, so ventilate only in the cleanest forecast hours.")
    return out


# --------------------------------------------------------------------------- text blocks
def _daily(air, profile, now, hourly):
    members = profile["members"]
    cur = air["current"]["naqi"]
    rows = []
    for slot, h1, h2 in SLOTS:
        st = block_stats(hourly, now, h1, h2)
        if st is None:
            st = {"pm25": air["current"]["pm25"], "aqi": cur["value"], "level": cur["level"],
                  "category": cur["category"], "tomorrow": False, "fallback": True}
        eff = effective_level(st["level"], members)
        window = fmt_range(h1, h2) + (" (tomorrow)" if st.get("tomorrow") else "")
        mult = (st["pm25"] / WHO_PM25_24H) if st["pm25"] else None
        why = f"Expected AQI ≈{st['aqi']} ({st['category']})"
        if mult:
            why += f", PM2.5 ≈{st['pm25']} µg/m³ – about {mult:.1f}× the WHO 24-hour guideline of {WHO_PM25_24H:.0f}"
        why += "."
        if slot == "morning":
            action = ("Good time for outdoor exercise and school travel." if eff <= 1 else
                      "Keep the commute efficient; wear a fitted N95 if you travel by road." if eff <= 3 else
                      "Avoid outdoor exercise; travel by closed, AC metro/bus if you can and wear an N95.")
        elif slot == "afternoon":
            action = ("Best slot for errands and outdoor time." if eff <= 1 else
                      "Usually the cleanest part of a smoggy day – use it for outdoor tasks and a short airing of the house." if eff <= 3 else
                      "Stay indoors where possible; combine errands into one trip.")
        else:
            action = ("Evening walk and play are fine." if eff <= 1 else
                      "Keep outdoor time short; smog often thickens as the air cools after sunset." if eff <= 3 else
                      "Keep everyone indoors with a purifier running; skip evening outdoor sport.")
        rows.append({"slot": slot, "window": window, "aqi": st["aqi"], "level": st["level"],
                     "category": st["category"], "pm25": st["pm25"], "action": action, "why": why})
    return rows


def _indoor_tips(air, profile, eff, best, pur):
    members = profile["members"]
    env = profile.get("environment") or {}
    tips = []
    if eff >= 2:
        tips.append({"tip": "Keep windows and doors shut during the dirtiest hours and seal obvious gaps.",
                     "why": "Outdoor PM2.5 leaks in through open windows and door gaps, undoing any purifier."})
    if env.get("ventilation_type") == "desert_cooler" and eff >= 2:
        tips.append({"tip": "Avoid running an evaporative desert cooler on peak smog hours without HEPA backup.",
                     "why": "Coolers pull large volumes of unfiltered outdoor air and PM2.5 straight indoors."})
    if env.get("road_proximity") == "busy_main" and eff >= 2:
        tips.append({"tip": "Seal road-facing balcony/window gaps with weatherstripping.",
                     "why": "Main-road dust and diesel exhaust spike PM2.5 and NO₂ well above city averages."})
    if env.get("floor_level") == "ground_low" and eff >= 2:
        tips.append({"tip": "Wipe lower-floor sills and mop daily with water.",
                     "why": "Street dust and cool evening smog settle heaviest on ground and lower floors."})
    if pur["status"] == "none":
        tips.append({"tip": f"Get a HEPA purifier rated ≥{pur['required_cadr_cfm']} CFM (cu ft/min) CADR for this room.",
                     "why": f"A {pur['room_volume_cuft']} cu ft room needs about {TARGET_ACH} air changes per hour to clear smog-day particles."})
    elif pur["status"] == "undersized":
        tips.append({"tip": f"Your purifier gives ~{pur['your_ach']} air changes/hour; run it on high, in a smaller room, or add a second unit.",
                     "why": f"Smog days call for about {TARGET_ACH} air changes per hour (≈{pur['required_cadr_cfm']} CFM for this room)."})
    else:
        tips.append({"tip": "Run your purifier continuously on smog days, doors closed, away from walls.",
                     "why": f"At ~{pur['your_ach']} air changes/hour it can keep this room's particle level well below outdoors."})
    if best and eff <= 3:
        tips.append({"tip": f"Air the house for 10–15 minutes around {best['label']}{' tomorrow' if best['tomorrow'] else ''}.",
                     "why": f"That is the cleanest forecast window (PM2.5 ≈{best['avg_pm25']} µg/m³)."})
    tips.append({"tip": "Wet-mop or use a HEPA vacuum instead of dry sweeping; skip incense, mosquito coils and candles on bad days.",
                 "why": "Dry sweeping and smoke sources resuspend or add fine particles indoors."})
    tips.append({"tip": "Cook with the chimney/exhaust fan on and keep windows closed while doing so.",
                 "why": "Cooking is the biggest indoor PM source in many homes."})
    if "children" in members:
        tips.append({"tip": "Run the purifier in the children's room, especially at night.",
                     "why": "Children spend ~10 hours a night in one room, so clean air there cuts the largest block of exposure."})
    tips.append({"tip": "Indoor plants are nice, but don't count on them to clean the air.",
                 "why": "Measured PM removal from houseplants at home scale is negligible next to a purifier."})
    return tips[:6]


def _swaps(comm, eff):
    swaps = []
    if comm["applicable"]:
        for a in comm["alternatives"][:2]:
            swaps.append({"title": f"Switch {comm['label'].lower()} → {a['label'].lower()}",
                          "impact": f"≈{a['saved_kg']} kg CO₂ less per week (−{a['saved_pct']}%)",
                          "why": f"{a['label']} emits about {a['g_per_km']} g CO₂ per passenger-km versus {comm['g_per_km']} g now, and fewer vehicles on the road means less roadside PM2.5."})
        if comm["wfh_one_day_saves_kg"]:
            swaps.append({"title": "Work from home one day a week",
                          "impact": f"≈{comm['wfh_one_day_saves_kg']} kg CO₂ saved per day avoided",
                          "why": "The cleanest trip is the one you skip - and on severe-smog days it also removes your road exposure."})
    swaps.append({"title": "Combine errands into one trip and avoid idling",
                  "impact": "Fewer cold starts and less stop-start emission",
                  "why": "Cold engines and idling emit disproportionately more particles and NOx per km."})
    swaps.append({"title": "Never burn leaves, garbage or wood for warmth",
                  "impact": "Avoids a direct local PM2.5 source",
                  "why": "Open burning is among the dirtiest sources per kilogram burned and is a major contributor to winter smog."})
    return swaps[:4]


def _watch_out(air, eff, members):
    out = []
    w = air.get("weather") or {}
    if w.get("stagnant"):
        out.append(f"Wind is only {w['wind_kmh']:.0f} km/h - still air traps smog near the ground, so levels can rise further after sunset.")
    if air["source"]["kind"] == "model":
        out.append("No live monitor was reachable, so these numbers are a model estimate and can under-read urban smog peaks.")
    if air["source"].get("age_minutes") is not None and air["source"]["age_minutes"] > 120:
        out.append(f"The latest reading is {air['source']['age_minutes'] // 60} h old.")
    if eff >= 4:
        out.append("If anyone has chest tightness, wheeze or unusual breathlessness, stop activity and seek medical advice.")
    return out[:3]


def _breathing_score(level: int, eff: int, members: list[str]) -> int:
    """Return a 0-100 breathing score where 100 = clean air, 0 = severe pollution."""
    # Base score from AQI level (0=Good → 100, 5=Severe → 10)
    base_scores = {0: 100, 1: 82, 2: 64, 3: 42, 4: 20, 5: 8}
    score = base_scores.get(level, 50)
    # Penalise for sensitive members (they experience a band worse)
    if members:
        penalty = min(12, len(members) * 4)
        score = max(5, score - penalty)
    return score


def _headline(air, eff, members):
    """One short imperative sentence - shown as the page's main verdict."""
    if eff <= 1:
        return "Good day to be outside."
    if eff == 2:
        return "Fine outside, with some care."
    if eff == 3:
        return "Limit time outdoors and mask up."
    if "children" in members:
        return "Keep the kids indoors today."
    return "Stay indoors today."


def _summary(air, eff, best, cigs):
    n = air["current"]["naqi"]
    val = air["current"]["pm25"] if n["dominant"] == "PM2.5" else air["current"]["pm10"]
    val = round(val) if val >= 10 else round(val, 1)
    s = (f"{n['dominant']} is the main pollutant at {val} µg/m³. "
         f"Breathing this for 24 hours is roughly like smoking {cigs} cigarette{'s' if cigs != 1 else ''}. ")
    if best:
        s += f"The cleanest window is {best['label']}{' tomorrow' if best['tomorrow'] else ''} (AQI ≈{best['aqi']})."
    return s.strip()


_ROUTINE_SLOTS = {
    "early_morning": (5, 8, "early morning (5–8 am)"),
    "morning": (8, 11, "morning (8–11 am)"),
    "afternoon": (12, 16, "afternoon (12–4 pm)"),
    "evening": (17, 20, "evening (5–8 pm)"),
    "night": (20, 23, "night (8–11 pm)"),
}

_ACTIVITY_LABELS = {
    "running": "running / jogging",
    "cycling": "cycling",
    "walking": "brisk walking",
    "yoga_outdoor": "outdoor yoga / pranayama",
    "sports": "outdoor sports",
}


def _routine_suggestion(acc: dict, eff: int, best: dict | None, now: dt.datetime, hourly: list) -> list[dict]:
    """Compare the user's preferred routine window against today's cleanest 2-hour block."""
    rw = acc.get("routine_window") or ""
    if rw not in _ROUTINE_SLOTS:
        return []
    h1, h2, rw_lbl = _ROUTINE_SLOTS[rw]
    st = block_stats(hourly, now, h1, h2) if hourly else None
    if st and best and best["aqi"] is not None:
        if st["aqi"] - best["aqi"] >= 20 and eff >= 2:
            return [{
                "tag": "Routine timing",
                "title": f"Shift outdoor time from {rw_lbl} to {best['label']}",
                "detail": f"Your usual {rw_lbl} window averages ~AQI {st['aqi']} ({st['category']}), while {best['label']}{' tomorrow' if best['tomorrow'] else ''} drops to ~AQI {best['aqi']}.",
                "why": "Moving outdoor trips into the cleanest 2-hour block cuts particle inhalation without skipping your day.",
            }]
        if st["aqi"] <= 100:
            return [{
                "tag": "Routine timing",
                "title": f"Your usual {rw_lbl} slot looks clean today",
                "detail": f"Expected AQI during {rw_lbl} is ~{st['aqi']} ({st['category']}), safe for normal outdoor time.",
                "why": "Cool/clear dispersion keeps fine particles within the Satisfactory/Good band in that window.",
            }]
    elif best and eff >= 2:
        return [{
            "tag": "Routine timing",
            "title": f"Best window around {best['label']}",
            "detail": f"Plan your {rw_lbl} outdoor errands closer to {best['label']}{' tomorrow' if best['tomorrow'] else ''} (AQI ~{best['aqi']}).",
            "why": "Avoids peak trapped smog hours.",
        }]
    return []


def _sensitivity_suggestions(acc: dict, cur_aqi: int, eff: int) -> list[dict]:
    """Return personalized medical-sensitivity and age-group protective cards."""
    out: list[dict] = []
    sens = set(acc.get("sensitivities") or [])
    age = acc.get("age_group") or ""
    if "asthma" in sens or "copd_bronchitis" in sens:
        out.append({
            "tag": "Respiratory care",
            "title": "Keep rescue inhaler handy & pre-check indoor air" if eff >= 2 else "Low flare-up risk, keep routine check",
            "detail": (f"With asthma/bronchial sensitivity at AQI {cur_aqi}, avoid unmasked roadside time and run HEPA filtration before sleeping."
                       if eff >= 2 else f"AQI {cur_aqi} is gentle on airways, though avoid smoky traffic junctions."),
            "why": "PM2.5 triggers airway inflammation and bronchospasm at lower concentrations for sensitive lungs.",
        })
    if ("allergic_sinus" in sens or "eye_throat_irritation" in sens) and eff >= 2:
        out.append({
            "tag": "Allergy & sinus",
            "title": "Do a saline nasal rinse & wear wrap-around glasses outdoors",
            "detail": "Wash face, eyes, and nasal passages after returning indoors, and change outer clothes if you were near traffic.",
            "why": "Fine dust and PM10 cling to nasal mucosa and tear film, driving sinus congestion and itchy eyes.",
        })
    if "heart_bp" in sens and eff >= 3:
        out.append({
            "tag": "Heart & BP care",
            "title": "Skip strenuous outdoor exertion today",
            "detail": f"At AQI {cur_aqi}, switch heavy workouts indoors and watch for unusual fatigue or chest tightness.",
            "why": "Ultrafine PM2.5 enters the bloodstream and temporarily raises blood pressure and cardiac workload.",
        })
    if "migraine_smoke" in sens and eff >= 2:
        out.append({
            "tag": "Smoke trigger",
            "title": "Strictly avoid incense, cooking smoke, and roadside exhaust",
            "detail": "Keep kitchen exhaust on while cooking and travel with car AC in recirculate mode.",
            "why": "NO₂ and biomass smoke particles are common migraine triggers on polluted days.",
        })
    if age == "56_plus" and eff >= 2:
        out.append({
            "tag": "Senior care",
            "title": "Pace outdoor walks & stay warm/hydrated indoors",
            "detail": "Prefer mid-afternoon light walks inside parks away from main roads, or walk indoors if AQI exceeds 200.",
            "why": "Older airways clear fine particulates more slowly, raising systemic inflammation risk.",
        })
    elif age == "under_18" and eff >= 2:
        out.append({
            "tag": "Youth care",
            "title": "Keep sports light and prioritise indoor recovery",
            "detail": f"Limit heavy outdoor sprint training when AQI reaches {cur_aqi}; ensure well-ventilated clean indoor study/sleep spaces.",
            "why": "Higher breathing rate per kg body weight increases PM2.5 dose during growth years.",
        })
    return out


def _activity_suggestion(acc: dict, cur_aqi: int, eff: int, best: dict | None) -> list[dict]:
    """Return exercise intensity guidance matched to the user's preferred outdoor activity."""
    act = acc.get("outdoor_activity") or ""
    if act not in _ACTIVITY_LABELS:
        return []
    lbl = _ACTIVITY_LABELS[act]
    if eff >= 3:
        return [{
            "tag": "Activity plan",
            "title": f"Move {lbl} indoors today",
            "detail": (f"At AQI {cur_aqi}, deep breathing during {lbl} pulls 3–5× more PM2.5 into lungs. Do indoor mobility, treadmill, or strength work instead."
                       if act != "yoga_outdoor" else
                       f"Practice pranayama/breathing exercises indoors near a purifier rather than outdoors at AQI {cur_aqi}."),
            "why": "Cardio ventilation amplifies particulate deposition far more than resting exposure.",
        }]
    if eff == 2:
        best_hint = f" around {best['label']}" if best else ""
        return [{
            "tag": "Activity plan",
            "title": f"Keep {lbl} moderate{best_hint}",
            "detail": "Pick green areas away from main roads; shorten intense intervals if you notice throat dryness.",
            "why": f"Current AQI {cur_aqi} is Moderate — lower-traffic parks measurably reduce PM2.5 dose.",
        }]
    return []


def _mask_and_occupation_suggestions(acc: dict, cur_aqi: int, eff: int, pur: dict) -> list[dict]:
    """Return mask upgrade prompts and occupation-specific indoor/outdoor guidance."""
    out: list[dict] = []
    mask_pref = acc.get("mask_preference") or ""
    occ = acc.get("occupation") or ""
    if eff >= 3 and mask_pref in ("surgical", "none"):
        cur_mask = "no mask" if mask_pref == "none" else "a surgical/cloth mask"
        out.append({
            "tag": "Mask upgrade",
            "title": "Upgrade to a well-fitted N95/FFP2 today",
            "detail": f"Your profile lists {cur_mask}, which leaves cheek/nose gaps against PM2.5 at AQI {cur_aqi}. Use a snug N95/FFP2 for road commutes.",
            "why": "Surgical masks block ~30–50% due to side leaks, whereas sealed N95/FFP2 filters ≥94% of fine smog.",
        })
    if occ == "field_outdoor" and eff >= 2:
        out.append({
            "tag": "Work exposure",
            "title": "Take 10-min indoor clean-air breaks every 2 hours",
            "detail": "Working outdoors builds cumulative PM2.5 load; keep a fresh N95/FFP2 seal and hydrate regularly.",
            "why": "Full-shift outdoor exposure adds up even at Moderate AQI.",
        })
    elif occ in ("indoor_desk", "hybrid", "student") and pur["status"] in ("none", "undersized") and eff >= 2:
        out.append({
            "tag": "Workspace air",
            "title": f"Aim for ≥{pur['required_cadr_cfm']} CFM HEPA at your desk/bedroom",
            "detail": "Keep windows sealed during peak traffic hours and place a HEPA purifier close to where you sit or sleep.",
            "why": f"For a {pur['room_volume_cuft']} cu ft room, {pur['required_cadr_cfm']} CFM delivers {TARGET_ACH} air changes/hour.",
        })
    elif occ == "homemaker":
        out.append({
            "tag": "Home routine",
            "title": "Use exhaust while cooking & wet-mop instead of dry dusting",
            "detail": "Air out rooms only during the cleanest midday hours and keep bathroom/kitchen vents running.",
            "why": "Indoor cooking fumes often spike PM2.5 briefly above outdoor smog.",
        })
    return out


def _fallback_suggestion(comm: dict, best: dict | None) -> list[dict]:
    """Return a gentle onboarding tip when a signed-in user has no detailed preferences yet."""
    if comm.get("applicable") and comm["alternatives"]:
        top_alt = comm["alternatives"][0]
        return [{
            "tag": "Commute",
            "title": f"Try {top_alt['label']} to save ~{top_alt['saved_kg']} kg CO₂/wk",
            "detail": "Complete your health & daily routine details in the Profile Dashboard for even deeper tailored tips.",
            "why": "Combining lower-emission transit with cleaner travel hours protects both your lungs and city air.",
        }]
    if best:
        return [{
            "tag": "Clean window",
            "title": f"Cleanest time ahead: {best['label']}",
            "detail": f"Expected AQI ~{best['aqi']}. Add your triggers, exercise, and routine in Profile Dashboard to tailor this further.",
            "why": "Timing outdoor chores to cleaner hours minimizes daily PM2.5 exposure.",
        }]
    return []


def _personal_suggestions(air: dict, profile: dict, eff: int, best: dict | None,
                          pur: dict, comm: dict, acc: dict, now: dt.datetime, hourly: list) -> list[dict]:
    """Generate up to five actionable, profile-tailored suggestions from detailed user settings."""
    if not acc:
        return []
    cur_aqi = air["current"]["naqi"]["value"]
    out = [
        *_routine_suggestion(acc, eff, best, now, hourly),
        *_sensitivity_suggestions(acc, cur_aqi, eff),
        *_activity_suggestion(acc, cur_aqi, eff, best),
        *_mask_and_occupation_suggestions(acc, cur_aqi, eff, pur),
    ]
    if not out:
        out = _fallback_suggestion(comm, best)
    return out[:5]


# --------------------------------------------------------------------------- entry point
def build_plan(air: dict, profile: dict, now: dt.datetime | None = None, account: dict | None = None) -> dict:
    now = (now or dt.datetime.now(IST)).astimezone(IST)
    members = profile["members"]
    acc = clean_account(account) if account else {}
    has_personal_risk = bool(
        set(acc.get("sensitivities") or ()) & {"asthma", "copd_bronchitis", "heart_bp"}
        or acc.get("age_group") in ("under_18", "56_plus")
    )
    eff_members = list(members)
    if has_personal_risk and not eff_members:
        eff_members = ["respiratory"]
    cur = air["current"]
    lvl = cur["naqi"]["level"]
    eff = effective_level(lvl, eff_members)
    hourly = air.get("hourly") or []
    best = best_window(hourly, now, 2) if hourly else None
    cigs = round((cur["pm25"] or 0) / CIG_PM25, 1)
    pur = purifier_info(profile["home"])
    comm = commute_options(profile["commute"])
    return {
        "headline": _headline(air, eff, eff_members),
        "summary": _summary(air, eff, best, cigs),
        "effective_level": eff,
        "sensitive": bool(eff_members),
        "cigarettes": cigs,
        "pm25_vs_who": round(cur["pm25"] / WHO_PM25_24H, 1) if cur["pm25"] else None,
        "best_window": best,
        "breathing_score": _breathing_score(lvl, eff, eff_members),
        "mask": mask_advice(eff, eff_members),
        "verdicts": verdicts(air, {**profile, "members": eff_members}, best),
        "daily": _daily(air, {**profile, "members": eff_members}, now, hourly),
        "indoor": {"tips": _indoor_tips(air, {**profile, "members": eff_members}, eff, best, pur), "purifier": pur},
        "sustainable": {"swaps": _swaps(comm, eff), "commute": comm,
                        "note": "CO₂ figures are indicative averages (g per passenger-km), not audited."},
        "personal_suggestions": _personal_suggestions(air, profile, eff, best, pur, comm, acc, now, hourly),
        "watch_out": _watch_out(air, eff, eff_members),
        "disclaimer": "General guidance, not medical advice. If you have a medical condition, follow your doctor's plan.",
    }
