"""India National AQI (NAQI) maths - pure functions, no I/O.

The sub-index breakpoints are the CPCB NAQI tables for PM2.5 and PM10. CPCB defines the
official index on 24-hour averages; we apply the same scale to the latest hourly
concentration, so the UI labels it a *live* index. Concentrations always come from a
measurement/model provider - this module only does arithmetic on them.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

MAX_AQI = 500
# (conc_low, conc_high, index_low, index_high)  -  concentrations in ug/m3
PM25_BREAKPOINTS = [
    (0, 30, 0, 50), (30, 60, 51, 100), (60, 90, 101, 200),
    (90, 120, 201, 300), (120, 250, 301, 400), (250, 380, 401, 500),
]
PM10_BREAKPOINTS = [
    (0, 50, 0, 50), (50, 100, 51, 100), (100, 250, 101, 200),
    (250, 350, 201, 300), (350, 430, 301, 400), (430, 510, 401, 500),
]

CATEGORIES = ["Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"]
_UPPER = [50, 100, 200, 300, 400, 500]

HEALTH_NOTES = [
    "Air is clean. Enjoy normal outdoor activity.",
    "Minor breathing discomfort is possible for very sensitive people.",
    "People with lung or heart disease, children and older adults may feel breathing discomfort.",
    "Prolonged exposure can cause breathing discomfort for most people.",
    "Prolonged exposure may cause respiratory illness; sensitive groups are at real risk.",
    "Affects healthy people and seriously affects those with existing conditions.",
]


def _valid(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= 0


def sub_index(conc, table) -> int | None:
    """Linear interpolation inside the matching breakpoint band."""
    if not _valid(conc):
        return None
    for c_lo, c_hi, i_lo, i_hi in table:
        if conc <= c_hi:
            return round(i_lo + (i_hi - i_lo) * (conc - c_lo) / (c_hi - c_lo))
    return 500


def conc_from_sub_index(sub, table) -> float | None:
    """Invert a CPCB NAQI sub-index (0-500) back to its breakpoint-equivalent concentration."""
    if not _valid(sub):
        return None
    val = min(float(sub), 500.0)
    for c_lo, c_hi, i_lo, i_hi in table:
        if val <= i_hi:
            span = i_hi - i_lo
            conc = c_lo if span <= 0 else c_lo + (c_hi - c_lo) * max(0.0, val - i_lo) / span
            return round(conc, 1)
    return float(table[-1][1])


def level_for_index(value: int) -> int:
    """Return 0-5 NAQI severity level for a given NAQI integer score."""
    for level, upper in enumerate(_UPPER):
        if value <= upper:
            return level
    return 5


def naqi_from_sub_indices(subs: Mapping[str, int | float | None]) -> dict | None:
    """Build overall NAQI object from already-computed pollutant sub-indices."""
    usable: dict[str, int] = {}
    for k, v in subs.items():
        if v is not None and _valid(v):
            usable[k] = round(float(v))
    if not usable:
        return None
    dominant = max(usable.items(), key=lambda kv: kv[1])[0]
    value = min(usable[dominant], MAX_AQI)
    level = level_for_index(value)
    return {
        "value": value,
        "level": level,
        "category": CATEGORIES[level],
        "dominant": dominant,
        "sub_indices": usable,
        "health_note": HEALTH_NOTES[level],
    }


def naqi(pm25: float | None = None, pm10: float | None = None) -> dict | None:
    """Overall index = the worst sub-index. Returns None if neither pollutant is usable."""
    subs: dict[str, int | None] = {
        "PM2.5": sub_index(pm25, PM25_BREAKPOINTS),
        "PM10": sub_index(pm10, PM10_BREAKPOINTS),
    }
    return naqi_from_sub_indices(subs)
