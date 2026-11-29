"""Air-quality data providers. Every function returns real upstream data or raises
ProviderError - nothing here ever fabricates a value.

  OpenAQ v3        ground monitors (aggregates CPCB/CAAQMS etc.)   needs free X-API-Key
  data.gov.in      CPCB "Real time Air Quality Index" resource     needs free api-key
  Open-Meteo       CAMS model: current + hourly forecast + gases   no key (attribution req.)
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import aqi as aqimod
from . import net
from .cities import haversine_km
from .errors import ProviderError, UpstreamError

log = logging.getLogger("saans")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
MAX_AGE = dt.timedelta(hours=4)
FUTURE_CLOCK_SKEW = dt.timedelta(minutes=30)
CAPS = {"pm25": 1500.0, "pm10": 3000.0}

OPENAQ_BASE = "https://api.openaq.org/v3"
OPENAQ_BBOX_DEG = 0.3
OPENAQ_MAX_STATIONS = 8
OPENAQ_RETRY_SLEEP_SEC = 0.35
CPCB_URL = "https://api.data.gov.in/resource/3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69"
OM_AQ = "https://air-quality-api.open-meteo.com/v1/air-quality"
OM_WEATHER = "https://api.open-meteo.com/v1/forecast"
METNO_WEATHER = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
WEATHER_TIMEOUT_SEC = 10
STAGNANT_WIND_KMH = 6.0
PRECIP_RAIN_THRESHOLD_MM = 0.2
CLOUD_OVERCAST_PCT = 75.0
CLOUD_PARTLY_PCT = 25.0

_METNO_KEYWORD_MAP: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("thunder",), "storm", "Thunderstorm"),
    (("rain", "sleet", "drizzle", "showers"), "rain", "Rainy"),
    (("snow",), "cloudy", "Snowfall"),
    (("fog",), "fog", "Foggy & misty"),
    (("partlycloudy", "fair"), "partly_cloudy", "Partly cloudy"),
)


def utcnow() -> dt.datetime:
    """Return current timezone-aware UTC timestamp."""
    return dt.datetime.now(dt.UTC)


def _to_float(x: Any) -> float | None:
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _plausible(v: float | None, param: str) -> bool:
    return v is not None and 0 <= v <= CAPS[param]


def _parse_utc(s: Any) -> dt.datetime | None:
    try:
        d = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.UTC)


def _fresh(ts: dt.datetime | None, now: dt.datetime) -> bool:
    return ts is not None and -FUTURE_CLOCK_SKEW <= (now - ts) <= MAX_AGE


# ----------------------------------------------------------------------------- OpenAQ
def _extract_pm_sensors(loc: dict[str, Any]) -> dict[Any, str]:
    sensors: dict[Any, str] = {}
    for s in loc.get("sensors") or []:
        p = s.get("parameter") or {}
        name = str(p.get("name", "")).lower().replace(".", "")
        if name in ("pm25", "pm10") and "g/m" in str(p.get("units", "")):
            sensors[s.get("id")] = name
    return sensors


def _candidate_openaq_stations(
    lat: float,
    lon: float,
    raw_results: list[dict[str, Any]],
    now: dt.datetime,
    radius_km: float,
) -> list[dict[str, Any]]:
    stations: list[dict[str, Any]] = []
    for loc in raw_results:
        c = loc.get("coordinates") or {}
        la, lo = _to_float(c.get("latitude")), _to_float(c.get("longitude"))
        if la is None or lo is None:
            continue
        dl_raw = (loc.get("datetimeLast") or {}).get("utc")
        if dl_raw is not None and not _fresh(_parse_utc(dl_raw), now):
            continue
        dist = haversine_km(lat, lon, la, lo)
        if dist > radius_km:
            continue
        sensors = _extract_pm_sensors(loc)
        if sensors:
            tier = 1 if loc.get("isMonitor") is False else 0
            stations.append({"id": loc.get("id"), "name": loc.get("name") or "monitor",
                             "dist": dist, "sensors": sensors, "tier": tier})
    stations.sort(key=lambda s: (s["tier"], s["dist"]))
    return stations[:OPENAQ_MAX_STATIONS]


def _fetch_openaq_station_latest(
    st: dict[str, Any], hdr: dict[str, str]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    for attempt in range(2):
        try:
            r = net.get_json(f"{OPENAQ_BASE}/locations/{st['id']}/latest", params={"limit": 100}, headers=hdr)
            items = (r.get("results") or []) if isinstance(r, dict) else []
            return st, items
        except UpstreamError as exc:
            if exc.status == 429 and attempt == 0:
                time.sleep(OPENAQ_RETRY_SLEEP_SEC)
                continue
            return st, []
    return st, []


def _collect_openaq_measurements(
    fetched: list[tuple[dict[str, Any], list[dict[str, Any]]]],
    now: dt.datetime,
) -> tuple[dict[str, list[float]], list[dict[str, Any]], dt.datetime]:
    vals: dict[str, list[float]] = {"pm25": [], "pm10": []}
    used: list[dict[str, Any]] = []
    newest: dt.datetime | None = None
    for st, items in fetched:
        got = False
        for it in items:
            param = st["sensors"].get(it.get("sensorsId"))
            v = _to_float(it.get("value"))
            ts = _parse_utc((it.get("datetime") or {}).get("utc"))
            if not param or v is None or ts is None or not _plausible(v, param) or not _fresh(ts, now):
                continue
            vals[param].append(v)
            got = True
            newest = ts if newest is None or ts > newest else newest
        if got:
            used.append(st)
    if not used or newest is None:
        raise ProviderError("OpenAQ monitors had no fresh PM readings (<4 h old)")
    return vals, used, newest


def fetch_openaq(
    lat: float,
    lon: float,
    key: str,
    now: dt.datetime | None = None,
    radius_km: float = 25.0,
) -> dict[str, Any]:
    """Fetch fresh (<4h) PM2.5 and PM10 medians from nearby OpenAQ v3 stations."""
    if not key:
        raise ProviderError("OPENAQ_API_KEY is not set")
    now_dt = now or utcnow()
    hdr = {"X-API-Key": key}
    d = OPENAQ_BBOX_DEG
    try:
        data = net.get_json(
            f"{OPENAQ_BASE}/locations",
            params={"bbox": f"{lon - d:.4f},{lat - d:.4f},{lon + d:.4f},{lat + d:.4f}",
                    "parameters_id": 2, "limit": 100},
            headers=hdr,
        )
    except UpstreamError as e:
        raise ProviderError(f"OpenAQ locations request failed ({e})") from None

    raw_results = (data.get("results") or []) if isinstance(data, dict) else []
    stations = _candidate_openaq_stations(lat, lon, raw_results, now_dt, radius_km)
    if not stations:
        raise ProviderError(f"no PM monitors within {radius_km:.0f} km in OpenAQ")

    with ThreadPoolExecutor(max_workers=4) as ex:
        fetched = list(ex.map(lambda st: _fetch_openaq_station_latest(st, hdr), stations))

    vals, used, newest = _collect_openaq_measurements(fetched, now_dt)
    return {
        "provider": "openaq",
        "label": "Ground monitors via OpenAQ (CPCB & partners)",
        "pm25": statistics.median(vals["pm25"]) if vals["pm25"] else None,
        "pm10": statistics.median(vals["pm10"]) if vals["pm10"] else None,
        "observed_at": newest.astimezone(IST).isoformat(),
        "stations": len(used),
        "nearest_km": round(min(s["dist"] for s in used), 1),
        "nearest_name": min(used, key=lambda s: s["dist"])["name"],
    }


# ----------------------------------------------------------------------------- CPCB
def _parse_cpcb_time(s: Any) -> dt.datetime | None:
    try:
        return dt.datetime.strptime(str(s), "%d-%m-%Y %H:%M:%S").replace(tzinfo=IST)
    except ValueError:
        return None


def _collect_cpcb_rows(
    rows: list[dict[str, Any]], now: dt.datetime, city_name: str
) -> tuple[dict[str, list[float]], set[str], dt.datetime]:
    vals: dict[str, list[float]] = {"pm25": [], "pm10": []}
    stations: set[str] = set()
    newest: dt.datetime | None = None
    for r in rows:
        param = {"PM2.5": "pm25", "PM10": "pm10"}.get(str(r.get("pollutant_id", "")).upper().replace(" ", ""))
        if not param:
            continue
        v = _to_float(r.get("avg_value"))
        ts = _parse_cpcb_time(r.get("last_update"))
        if v is None or ts is None or not _plausible(v, param) or not _fresh(ts, now):
            continue
        vals[param].append(v)
        stations.add(str(r.get("station") or "cpcb"))
        newest = ts if newest is None or ts > newest else newest
    if not stations or newest is None:
        raise ProviderError(f"CPCB stations in {city_name} had no fresh PM readings (<4 h old)")
    return vals, stations, newest


def fetch_cpcb(city_name: str | None, key: str, now: dt.datetime | None = None) -> dict[str, Any]:
    """Fetch fresh CPCB live sub-index readings for an Indian city via data.gov.in."""
    if not key:
        raise ProviderError("DATA_GOV_API_KEY is not set")
    if not city_name:
        raise ProviderError("location is not inside a CPCB-covered city")
    now_dt = now or utcnow()
    try:
        data = net.get_json(CPCB_URL, params={"api-key": key, "format": "json", "limit": "500", "filters[city]": city_name})
    except UpstreamError as e:
        raise ProviderError(f"data.gov.in request failed ({e})") from None
    rows = data.get("records") if isinstance(data, dict) else None
    if not rows:
        raise ProviderError(f"no CPCB records returned for {city_name}")
    vals, stations, newest = _collect_cpcb_rows(rows, now_dt, city_name)
    med_pm25 = statistics.median(vals["pm25"]) if vals["pm25"] else None
    med_pm10 = statistics.median(vals["pm10"]) if vals["pm10"] else None
    return {
        "provider": "cpcb",
        "label": f"CPCB official monitoring stations, {city_name} (data.gov.in)",
        "value_kind": "sub_index",
        "pm25": med_pm25,
        "pm10": med_pm10,
        "pm25_ugm3": aqimod.conc_from_sub_index(med_pm25, aqimod.PM25_BREAKPOINTS),
        "pm10_ugm3": aqimod.conc_from_sub_index(med_pm10, aqimod.PM10_BREAKPOINTS),
        "observed_at": newest.isoformat(),
        "stations": len(stations),
        "nearest_km": None,
        "nearest_name": None,
    }


# ----------------------------------------------------------------------------- Open-Meteo & weather
def _local(s: Any) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(s)).replace(tzinfo=IST)
    except ValueError:
        return None


def _build_hourly_rows(hr: dict[str, Any], floor: dt.datetime) -> list[dict[str, Any]]:
    hourly: list[dict[str, Any]] = []
    for t, p25_raw, p10_raw in zip(hr.get("time") or [], hr.get("pm2_5") or [], hr.get("pm10") or [], strict=False):
        ts = _local(t)
        if ts is None:
            continue
        p25, p10 = _to_float(p25_raw), _to_float(p10_raw)
        idx = aqimod.naqi(p25, p10)
        hourly.append({
            "t": ts.isoformat(),
            "hour": ts.hour,
            "date": ts.date().isoformat(),
            "pm25": p25,
            "pm10": p10,
            "aqi": idx["value"] if idx else None,
            "level": idx["level"] if idx else None,
            "past": ts < floor,
        })
    return hourly


def fetch_openmeteo_aq(lat: float, lon: float, now: dt.datetime | None = None) -> dict[str, Any]:
    """Fetch CAMS model current pollutants and 36h+ hourly forecast via Open-Meteo."""
    now_ist = (now or utcnow()).astimezone(IST)
    try:
        data = net.get_json(OM_AQ, params={
            "latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}",
            "current": "pm2_5,pm10,nitrogen_dioxide,ozone,sulphur_dioxide,carbon_monoxide,us_aqi",
            "hourly": "pm2_5,pm10", "timezone": "Asia/Kolkata",
            "past_days": 1, "forecast_days": 2,
        })
    except UpstreamError as e:
        raise ProviderError(f"Open-Meteo air-quality request failed ({e})") from None
    cur = data.get("current") or {}
    cur_t = _local(cur.get("time"))
    current = {
        "pm25": _to_float(cur.get("pm2_5")), "pm10": _to_float(cur.get("pm10")),
        "no2": _to_float(cur.get("nitrogen_dioxide")), "o3": _to_float(cur.get("ozone")),
        "so2": _to_float(cur.get("sulphur_dioxide")), "co": _to_float(cur.get("carbon_monoxide")),
        "us_aqi": _to_float(cur.get("us_aqi")),
    }
    hourly = _build_hourly_rows(data.get("hourly") or {}, now_ist.replace(minute=0, second=0, microsecond=0))
    if current["pm25"] is None and current["pm10"] is None and not hourly:
        raise ProviderError("Open-Meteo returned no air-quality values")
    return {"current": current, "observed_at": cur_t.isoformat() if cur_t else None, "hourly": hourly}


def _describe_weather(
    code: Any, is_day: Any, cloud_cover: float | None, precip: float | None
) -> tuple[str | None, str | None]:
    """Map WMO weather_code + daylight/cloud/rain to UI sky key & human label."""
    try:
        c = int(code) if code is not None else None
    except (TypeError, ValueError):
        c = None
    day = True if is_day is None else bool(int(is_day))
    if c in (95, 96, 99):
        return "storm", "Thunderstorm"
    if c in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82) or (precip is not None and precip >= PRECIP_RAIN_THRESHOLD_MM):
        return "rain", ("Drizzle" if c in (51, 53, 55, 56, 57) else "Rainy")
    if c in (71, 73, 75, 77, 85, 86):
        return "cloudy", "Snowfall"
    if c in (45, 48):
        return "fog", "Foggy & misty"
    return _cloud_sky_condition(c, day, cloud_cover)


def _cloud_sky_condition(c: int | None, day: bool, cloud_cover: float | None) -> tuple[str | None, str | None]:
    if c == 3 or (cloud_cover is not None and cloud_cover >= CLOUD_OVERCAST_PCT and c in (1, 2, None)):
        return "cloudy", "Cloudy day" if day else "Cloudy night"
    if c in (1, 2) or (cloud_cover is not None and cloud_cover >= CLOUD_PARTLY_PCT):
        return "partly_cloudy", "Partly cloudy"
    if c == 0:
        return ("sunny", "Sunny day") if day else ("clear_night", "Clear night")
    return None, None


def _map_metno_symbol(symbol_code: str, cloud_cover: float | None) -> tuple[str | None, str | None]:
    """Map MET Norway symbol_code / cloud cover to UI sky condition key and label."""
    sym = (symbol_code or "").lower()
    is_night = "_night" in sym
    for tokens, sky, label in _METNO_KEYWORD_MAP:
        if any(tok in sym for tok in tokens):
            return sky, label
    if "cloudy" in sym:
        return "cloudy", "Cloudy night" if is_night else "Cloudy day"
    if "clearsky" in sym:
        return ("clear_night", "Clear night") if is_night else ("sunny", "Sunny day")
    if cloud_cover is not None:
        return _cloud_sky_condition(0 if cloud_cover < CLOUD_PARTLY_PCT else None, not is_night, cloud_cover)
    return None, None


def _fetch_metno_weather(lat: float, lon: float) -> dict[str, Any] | None:
    """Fallback weather source (MET Norway Locationforecast 2.0, friendly to cloud IPs)."""
    try:
        d = net.get_json(
            METNO_WEATHER,
            params={"lat": f"{lat:.2f}", "lon": f"{lon:.2f}"},
            headers={"User-Agent": "SaansAirAssistant/1.0 (https://saans-ai-assistant.onrender.com)"},
            timeout=WEATHER_TIMEOUT_SEC,
        )
    except UpstreamError as exc:
        log.warning("MET Norway weather fallback failed: %s", exc)
        return None
    series = ((d.get("properties") or {}).get("timeseries")) or []
    if not series or not isinstance(series[0], dict):
        return None
    return _parse_metno_entry(series[0])


def _parse_metno_entry(first: dict[str, Any]) -> dict[str, Any] | None:
    data = first.get("data") or {}
    details = ((data.get("instant") or {}).get("details")) or {}
    t = _to_float(details.get("air_temperature"))
    h = _to_float(details.get("relative_humidity"))
    w_ms = _to_float(details.get("wind_speed"))
    w = round(w_ms * 3.6, 1) if w_ms is not None else None
    if t is None and h is None and w is None:
        return None
    cloud = _to_float(details.get("cloud_area_fraction"))
    next1 = data.get("next_1_hours") or data.get("next_6_hours") or {}
    sym = ((next1.get("summary") or {}).get("symbol_code")) or ""
    precip = _to_float((next1.get("details") or {}).get("precipitation_amount"))
    sky, cond = _map_metno_symbol(sym, cloud)
    return {
        "temp_c": t,
        "humidity": h,
        "wind_kmh": w,
        "stagnant": w is not None and w < STAGNANT_WIND_KMH,
        "weather_code": None,
        "is_day": None if not sym else ("_night" not in sym.lower()),
        "cloud_cover": cloud,
        "precipitation_mm": precip,
        "sky": sky,
        "condition": cond,
        "observed_at": first.get("time"),
    }


def fetch_weather(lat: float, lon: float) -> dict[str, Any] | None:
    """Fetch current temperature, humidity, wind, and sky condition with MET Norway fallback."""
    try:
        d = net.get_json(
            OM_WEATHER,
            params={
                "latitude": f"{lat:.4f}",
                "longitude": f"{lon:.4f}",
                "timezone": "Asia/Kolkata",
                "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code,is_day,cloud_cover,precipitation",
            },
            timeout=WEATHER_TIMEOUT_SEC,
        )
    except UpstreamError as exc:
        log.warning("Open-Meteo weather failed (%s) — trying MET Norway fallback", exc)
        return _fetch_metno_weather(lat, lon)
    c = d.get("current") or {}
    t = _to_float(c.get("temperature_2m"))
    h = _to_float(c.get("relative_humidity_2m"))
    w = _to_float(c.get("wind_speed_10m"))
    if t is None and h is None and w is None:
        return _fetch_metno_weather(lat, lon)
    wcode, is_day = c.get("weather_code"), c.get("is_day")
    cloud, precip = _to_float(c.get("cloud_cover")), _to_float(c.get("precipitation"))
    sky, cond = _describe_weather(wcode, is_day, cloud, precip)
    return {
        "temp_c": t,
        "humidity": h,
        "wind_kmh": w,
        "stagnant": w is not None and w < STAGNANT_WIND_KMH,
        "weather_code": int(wcode) if wcode is not None else None,
        "is_day": None if is_day is None else bool(int(is_day)),
        "cloud_cover": cloud,
        "precipitation_mm": precip,
        "sky": sky,
        "condition": cond,
        "observed_at": c.get("time"),
    }


def fetch_city_snapshots(cities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fetch batched current PM/NAQI values for every city on the India leaderboard."""
    try:
        data = net.get_json(OM_AQ, params={
            "latitude": ",".join(str(c["lat"]) for c in cities),
            "longitude": ",".join(str(c["lon"]) for c in cities),
            "current": "pm2_5,pm10", "timezone": "Asia/Kolkata",
        })
    except UpstreamError as e:
        raise ProviderError(f"Open-Meteo multi-city request failed ({e})") from None
    items = data if isinstance(data, list) else [data]
    out: list[dict[str, Any]] = []
    for c, item in zip(cities, items, strict=False):
        cur = (item or {}).get("current") or {}
        p25, p10 = _to_float(cur.get("pm2_5")), _to_float(cur.get("pm10"))
        idx = aqimod.naqi(p25, p10)
        if idx:
            out.append({
                "id": c["id"], "name": c["name"], "state": c["state"], "lat": c["lat"],
                "lon": c["lon"], "pm25": p25, "pm10": p10, "aqi": idx["value"],
                "level": idx["level"], "category": idx["category"], "observed_at": cur.get("time"),
            })
    return out
