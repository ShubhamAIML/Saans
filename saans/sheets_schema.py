"""Google Sheets schema definitions and row serialization helpers."""
from __future__ import annotations

import datetime as dt
import json
import uuid
from typing import Any

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
SHEETS_SCOPE = "https://www.googleapis.com/auth/spreadsheets"
SHEETS_BASE = "https://sheets.googleapis.com/v4/spreadsheets"

USERS_TAB = "Users"
USERS_HEADERS = [
    "user_id", "email", "name", "picture", "created_at", "last_login_at",
    "display_name", "phone", "home_city", "alert_aqi", "health_notes",
    "age_group", "occupation", "sensitivities", "routine_window", "outdoor_activity", "mask_preference",
    "email_auto_enabled", "email_condition", "email_schedule_time", "email_interval_hours",
    "email_location_id", "email_last_sent_at", "email_rules",
]

PROFILES_TAB = "Profiles"
PROFILES_HEADERS = [
    "profile_id", "user_id", "email", "label",
    "location_name", "lat", "lon", "city_id",
    "members", "commute_mode", "commute_km", "commute_days",
    "room_sqft", "ceiling_ft", "purifier_cadr_cfm", "lang", "updated_at",
    "place_type", "road_proximity", "floor_level", "ventilation_type", "location_notes",
]


def _now_iso() -> str:
    return dt.datetime.now(IST).isoformat()


def _pad(row: list[Any], length: int) -> list[str]:
    out = [str(x) if x is not None else "" for x in row]
    if len(out) < length:
        out.extend([""] * (length - len(out)))
    return out[:length]


def _float_or_none(v: str) -> float | None:
    try:
        return float(v) if str(v).strip() != "" else None
    except ValueError:
        return None


def _int_or_default(v: str, default: int) -> int:
    try:
        return int(float(v)) if str(v).strip() != "" else default
    except ValueError:
        return default


def _float_or_default(v: str, default: float) -> float:
    try:
        return float(v) if str(v).strip() != "" else default
    except ValueError:
        return default


def _parse_members(raw: str) -> list[str]:
    if not raw:
        return []
    try:
        v = json.loads(raw)
        if isinstance(v, list):
            return [str(x) for x in v]
    except ValueError:
        pass
    return [p.strip() for p in str(raw).split(",") if p.strip()]


def _bool_str(v: str) -> bool:
    return str(v or "").strip().lower() in ("1", "true", "yes", "on")


def _parse_email_rules(raw: str, fallback_row: list[str] | None = None) -> list[dict[str, Any]]:
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                out = []
                for item in data[:8]:
                    if not isinstance(item, dict):
                        continue
                    out.append({
                        "rule_id": str(item.get("rule_id") or uuid.uuid4().hex[:8])[:24],
                        "label": " ".join(str(item.get("label") or "Auto Alert").split())[:40],
                        "enabled": bool(item.get("enabled", True)),
                        "condition": str(item.get("condition") or "aqi_above"),
                        "schedule_time": str(item.get("schedule_time") or "07:30")[:5],
                        "interval_hours": max(1, min(24, _int_or_default(str(item.get("interval_hours", 6)), 6))),
                        "location_id": str(item.get("location_id") or "")[:32],
                        "alert_aqi": max(50, min(500, _int_or_default(str(item.get("alert_aqi", 150)), 150))),
                        "last_sent_at": str(item.get("last_sent_at") or "")[:40],
                    })
                return out
        except ValueError:
            pass
    if fallback_row and _bool_str(fallback_row[17]):
        return [{
            "rule_id": "default",
            "label": "Default alert",
            "enabled": True,
            "condition": fallback_row[18] or "aqi_above",
            "schedule_time": fallback_row[19] or "07:30",
            "interval_hours": _int_or_default(fallback_row[20], 6),
            "location_id": fallback_row[21] or "",
            "alert_aqi": max(50, min(500, _int_or_default(fallback_row[9], 150))),
            "last_sent_at": fallback_row[22] or "",
        }]
    return []


def _row_to_account(row: list[str]) -> dict[str, Any]:
    r = _pad(row, len(USERS_HEADERS))
    rules = _parse_email_rules(r[23], r)
    any_enabled = _bool_str(r[17]) or any(rl.get("enabled") for rl in rules)
    return {
        "display_name": r[6] or r[2] or "",
        "phone": r[7] or "",
        "home_city": r[8] or "",
        "alert_aqi": _int_or_default(r[9], 150),
        "health_notes": r[10] or "",
        "age_group": r[11] or "",
        "occupation": r[12] or "",
        "sensitivities": _parse_members(r[13]),
        "routine_window": r[14] or "",
        "outdoor_activity": r[15] or "",
        "mask_preference": r[16] or "",
        "email_auto_enabled": any_enabled,
        "email_condition": r[18] or "aqi_above",
        "email_schedule_time": r[19] or "07:30",
        "email_interval_hours": _int_or_default(r[20], 6),
        "email_location_id": r[21] or "",
        "email_last_sent_at": r[22] or "",
        "email_rules": rules,
    }


def _row_to_profile(row: list[str]) -> dict[str, Any] | None:
    r = _pad(row, len(PROFILES_HEADERS))
    pid, uid, _email, label, loc_name, lat_s, lon_s, city_id = r[:8]
    members_s, mode, km_s, days_s, sqft_s, ceil_s, cadr_s, lang, updated_at = r[8:17]
    place_type, road_prox, floor_lvl, vent_type, loc_notes = r[17:22]
    lat, lon = _float_or_none(lat_s), _float_or_none(lon_s)
    if not pid or not uid or lat is None or lon is None:
        return None
    return {
        "profile_id": pid,
        "label": label or "Home",
        "location": {
            "name": loc_name or "",
            "lat": round(lat, 4),
            "lon": round(lon, 4),
            "city_id": city_id or None,
        },
        "profile": {
            "members": _parse_members(members_s),
            "commute": {
                "mode": mode or "car",
                "km": _float_or_default(km_s, 10.0),
                "days": _int_or_default(days_s, 5),
            },
            "home": {
                "room_sqft": _float_or_default(sqft_s, 160.0),
                "ceiling_ft": _float_or_default(ceil_s, 9.0),
                "purifier_cadr_cfm": _float_or_default(cadr_s, 0.0),
            },
            "environment": {
                "place_type": place_type or "",
                "road_proximity": road_prox or "",
                "floor_level": floor_lvl or "",
                "ventilation_type": vent_type or "",
                "location_notes": loc_notes or "",
            },
            "lang": lang or "en",
        },
        "updated_at": updated_at,
    }
