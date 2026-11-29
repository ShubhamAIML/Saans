"""Personalized profile-aware air-quality suggestions for signed-in Saans users."""
from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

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


def _routine_suggestion(
    acc: dict[str, Any],
    eff: int,
    best: dict[str, Any] | None,
    now: dt.datetime,
    hourly: list[Any],
    block_stats_fn: Callable[[list[Any], dt.datetime, int, int], dict[str, Any] | None] | None,
) -> list[dict[str, str]]:
    """Compare the user's preferred routine window against today's cleanest 2-hour block."""
    rw = acc.get("routine_window") or ""
    if rw not in _ROUTINE_SLOTS:
        return []
    h1, h2, rw_lbl = _ROUTINE_SLOTS[rw]
    st = block_stats_fn(hourly, now, h1, h2) if (hourly and block_stats_fn) else None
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


def _sensitivity_suggestions(acc: dict[str, Any], cur_aqi: int, eff: int) -> list[dict[str, str]]:
    """Return personalized medical-sensitivity and age-group protective cards."""
    out: list[dict[str, str]] = []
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


def _activity_suggestion(acc: dict[str, Any], cur_aqi: int, eff: int, best: dict[str, Any] | None) -> list[dict[str, str]]:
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


def _mask_and_occupation_suggestions(
    acc: dict[str, Any],
    cur_aqi: int,
    eff: int,
    pur: dict[str, Any],
    target_ach: int = 5,
) -> list[dict[str, str]]:
    """Return mask upgrade prompts and occupation-specific indoor/outdoor guidance."""
    out: list[dict[str, str]] = []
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
            "why": f"For a {pur['room_volume_cuft']} cu ft room, {pur['required_cadr_cfm']} CFM delivers {target_ach} air changes/hour.",
        })
    elif occ == "homemaker":
        out.append({
            "tag": "Home routine",
            "title": "Use exhaust while cooking & wet-mop instead of dry dusting",
            "detail": "Air out rooms only during the cleanest midday hours and keep bathroom/kitchen vents running.",
            "why": "Indoor cooking fumes often spike PM2.5 briefly above outdoor smog.",
        })
    return out


def _fallback_suggestion(comm: dict[str, Any], best: dict[str, Any] | None) -> list[dict[str, str]]:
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


def personal_suggestions(
    air: dict[str, Any],
    eff: int,
    best: dict[str, Any] | None,
    pur: dict[str, Any],
    comm: dict[str, Any],
    acc: dict[str, Any],
    now: dt.datetime,
    hourly: list[Any],
    block_stats_fn: Callable[[list[Any], dt.datetime, int, int], dict[str, Any] | None] | None = None,
    target_ach: int = 5,
) -> list[dict[str, str]]:
    """Generate up to five actionable, profile-tailored suggestions from detailed user settings."""
    if not acc:
        return []
    cur_aqi = air["current"]["naqi"]["value"]
    out = [
        *_routine_suggestion(acc, eff, best, now, hourly, block_stats_fn),
        *_sensitivity_suggestions(acc, cur_aqi, eff),
        *_activity_suggestion(acc, cur_aqi, eff, best),
        *_mask_and_occupation_suggestions(acc, cur_aqi, eff, pur, target_ach=target_ach),
    ]
    if not out:
        out = _fallback_suggestion(comm, best)
    return out[:5]
