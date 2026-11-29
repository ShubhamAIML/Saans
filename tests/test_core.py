import datetime as dt

import pytest
from saans import aqi, engine, providers
from saans.cache import RateLimiter, TTLCache
from saans.cities import haversine_km, in_india, nearest_city
from saans.errors import ProviderError, ValidationError

from conftest import NOW, make_hourly


# ------------------------------------------------------------------ NAQI maths
@pytest.mark.parametrize("pm25,expected", [(0, 0), (30, 50), (60, 100), (90, 200), (120, 300),
                                           (250, 400), (380, 500), (900, 500)])
def test_pm25_breakpoints(pm25, expected):
    assert aqi.sub_index(pm25, aqi.PM25_BREAKPOINTS) == expected


def test_naqi_takes_worst_subindex_and_rejects_garbage():
    r = aqi.naqi(pm25=45, pm10=300)
    assert r is not None and r["dominant"] == "PM10" and r["category"] == "Poor"
    r2 = aqi.naqi(pm25=45, pm10=380)
    assert r2 is not None and r2["category"] == "Very Poor"
    assert aqi.naqi(None, None) is None
    assert aqi.naqi(float("nan"), -5) is None
    assert aqi.naqi(True, None) is None


def test_conc_from_sub_index_roundtrip():
    c = aqi.conc_from_sub_index(225, aqi.PM25_BREAKPOINTS)
    assert c is not None and 96.0 <= c <= 98.5
    assert aqi.sub_index(c, aqi.PM25_BREAKPOINTS) == 225
    direct = aqi.naqi_from_sub_indices({"PM2.5": 225, "PM10": 172})
    assert direct is not None and direct["value"] == 225 and direct["category"] == "Poor" and direct["dominant"] == "PM2.5"


# ------------------------------------------------------------------ geography
def test_geo_helpers():
    assert in_india(28.6, 77.2) and not in_india(51.5, -0.12)
    city = nearest_city(28.62, 77.21)
    assert city is not None and city["id"] == "delhi"
    assert nearest_city(10.0, 20.0) is None
    assert 1100 < haversine_km(28.61, 77.21, 19.07, 72.87) < 1200


# ------------------------------------------------------------------ cache / limiter
def test_ttl_cache_expires():
    t = [0.0]
    c = TTLCache(10, clock=lambda: t[0])
    c.set("a", 1)
    assert c.get("a") == 1
    t[0] = 11
    assert c.get("a") is None


def test_rate_limiter_window():
    t = [0.0]
    r = RateLimiter(2, 60, clock=lambda: t[0])
    assert r.allow("x") and r.allow("x") and not r.allow("x")
    assert r.allow("y")
    t[0] = 61
    assert r.allow("x")


# ------------------------------------------------------------------ providers (mocked HTTP)
def test_openaq_median_freshness_and_units(monkeypatch):
    now = NOW.astimezone(dt.UTC)
    fresh = (now - dt.timedelta(minutes=20)).isoformat().replace("+00:00", "Z")
    stale = (now - dt.timedelta(hours=9)).isoformat().replace("+00:00", "Z")

    def sensors(base):
        return [{"id": base, "parameter": {"name": "pm25", "units": "µg/m³"}},
                {"id": base + 1, "parameter": {"name": "pm10", "units": "µg/m³"}}]

    locs = {"results": [
        {"id": 1, "name": "A", "coordinates": {"latitude": 28.61, "longitude": 77.21}, "sensors": sensors(10)},
        {"id": 2, "name": "B", "coordinates": {"latitude": 28.62, "longitude": 77.22}, "sensors": sensors(20)},
        {"id": 3, "name": "C-stale", "coordinates": {"latitude": 28.63, "longitude": 77.2}, "sensors": sensors(30)},
        {"id": 4, "name": "far", "coordinates": {"latitude": 29.4, "longitude": 77.2}, "sensors": sensors(40)},
    ]}
    latest = {
        1: [{"sensorsId": 10, "value": 100, "datetime": {"utc": fresh}},
            {"sensorsId": 11, "value": 180, "datetime": {"utc": fresh}}],
        2: [{"sensorsId": 20, "value": 140, "datetime": {"utc": fresh}}],
        3: [{"sensorsId": 30, "value": 999, "datetime": {"utc": stale}}],
    }

    def fake_get(url, params=None, headers=None, timeout=8):
        assert headers is not None and headers["X-API-Key"] == "key"
        if url.endswith("/locations"):
            assert params is not None and params["bbox"].count(",") == 3
            return locs
        loc_id = int(url.split("/")[-2])
        return {"results": latest.get(loc_id, [])}

    monkeypatch.setattr(providers.net, "get_json", fake_get)
    r = providers.fetch_openaq(28.6139, 77.2090, "key", now=now)
    assert r["pm25"] == 120 and r["pm10"] == 180          # median(100,140); stale 999 ignored
    assert r["stations"] == 2 and r["nearest_km"] < 3


def test_openaq_skips_stale_datetimeLast_and_prioritizes_monitors(monkeypatch):
    now = NOW.astimezone(dt.UTC)
    fresh = (now - dt.timedelta(minutes=20)).isoformat().replace("+00:00", "Z")
    dead = "2018-02-21T21:15:00Z"

    def sensors(base):
        return [{"id": base, "parameter": {"name": "pm25", "units": "µg/m³"}}]

    locs = {"results": [
        {"id": 99, "name": "Dead2018", "datetimeLast": {"utc": dead}, "isMonitor": True,
         "coordinates": {"latitude": 28.614, "longitude": 77.209}, "sensors": sensors(90)},
        {"id": 100, "name": "Community", "datetimeLast": {"utc": fresh}, "isMonitor": False,
         "coordinates": {"latitude": 28.6145, "longitude": 77.2095}, "sensors": sensors(10)},
        *[
            {"id": 101 + i, "name": f"OfficialRef-{i}", "datetimeLast": {"utc": fresh}, "isMonitor": True,
             "coordinates": {"latitude": 28.615 + i * 0.002, "longitude": 77.210}, "sensors": sensors(20 + i)}
            for i in range(8)
        ],
    ]}

    def fake_get(url, params=None, headers=None, timeout=8):
        if url.endswith("/locations"):
            return locs
        loc_id = int(url.split("/")[-2])
        assert loc_id not in (99, 100)  # dead station & lower-priority community sensor excluded by 8 official refs
        return {"results": [{"sensorsId": 20 + (loc_id - 101), "value": 190, "datetime": {"utc": fresh}}]}

    monkeypatch.setattr(providers.net, "get_json", fake_get)
    r = providers.fetch_openaq(28.6139, 77.2090, "key", now=now)
    assert r["stations"] == 8 and r["nearest_name"] == "OfficialRef-0" and r["pm25"] == 190


def test_openaq_requires_key_and_hides_errors(monkeypatch):
    with pytest.raises(ProviderError):
        providers.fetch_openaq(28.6, 77.2, "")
    from saans.errors import UpstreamError

    def boom(*a, **k):
        raise UpstreamError("HTTP 401", status=401)

    monkeypatch.setattr(providers.net, "get_json", boom)
    with pytest.raises(ProviderError) as ei:
        providers.fetch_openaq(28.6, 77.2, "SECRET-KEY")
    assert "SECRET-KEY" not in str(ei.value)


def test_cpcb_parsing_handles_NA_and_stale(monkeypatch):
    now = NOW.astimezone(dt.UTC)
    rows = [
        {"station": "S1", "pollutant_id": "PM2.5", "avg_value": "150", "last_update": "24-11-2026 10:00:00"},
        {"station": "S2", "pollutant_id": "PM2.5", "avg_value": "NA", "last_update": "24-11-2026 10:00:00"},
        {"station": "S3", "pollutant_id": "PM2.5", "avg_value": "90", "last_update": "24-11-2026 09:00:00"},
        {"station": "S4", "pollutant_id": "PM2.5", "avg_value": "500", "last_update": "20-11-2026 09:00:00"},
        {"station": "S1", "pollutant_id": "PM10", "avg_value": "260", "last_update": "24-11-2026 10:00:00"},
        {"station": "S1", "pollutant_id": "NO2", "avg_value": "40", "last_update": "24-11-2026 10:00:00"},
    ]
    seen = {}

    def fake_get(url, params=None, headers=None, timeout=8):
        assert params is not None
        seen.update(params)
        return {"records": rows}

    monkeypatch.setattr(providers.net, "get_json", fake_get)
    r = providers.fetch_cpcb("Delhi", "key", now=now)
    assert r["pm25"] == 120 and r["pm10"] == 260 and r["stations"] == 2
    assert seen["filters[city]"] == "Delhi"
    with pytest.raises(ProviderError):
        providers.fetch_cpcb(None, "key")


# ------------------------------------------------------------------ engine
def profile(**over):
    base = {"members": [], "commute": {"mode": "car", "km": 12, "days": 5},
            "home": {"room_sqm": 15, "ceiling_m": 2.7, "purifier_cadr_m3h": 0}, "lang": "en"}
    base.update(over)
    return engine.clean_profile(base)


def fake_air(pm25=180.0, pm10=260.0, hourly=None, kind="measured"):
    idx = aqi.naqi(pm25, pm10)
    return {"current": {"pm25": pm25, "pm10": pm10, "no2": 30, "o3": 10, "so2": 5, "co": 500,
                        "us_aqi": 150, "naqi": idx},
            "source": {"kind": kind, "name": "x", "age_minutes": 15},
            "hourly": hourly if hourly is not None else make_hourly(pm25), "weather": {"wind_kmh": 3, "stagnant": True}}


@pytest.mark.parametrize("bad", [
    {"members": ["alien"]}, {"members": "children"}, {"lang": "fr"},
    {"commute": {"mode": "rocket"}}, {"commute": {"km": -1}}, {"commute": {"km": "far"}},
    {"home": {"room_sqm": 0}}, {"home": {"purifier_cadr_m3h": float("nan")}}, "str",
])
def test_profile_validation_rejects(bad):
    raw = bad if isinstance(bad, str) else bad
    with pytest.raises(ValidationError):
        engine.clean_profile(raw)


def test_children_make_thresholds_stricter():
    air = fake_air(pm25=70, pm10=100)  # NAQI Moderate
    plain = engine.build_plan(air, profile(), NOW)
    kids = engine.build_plan(air, profile(members=["children"]), NOW)
    ex = {v["id"]: v["status"] for v in plain["verdicts"]}
    kv = {v["id"]: v["status"] for v in kids["verdicts"]}
    assert ex["exercise"] == "limit" and "kids" not in ex
    assert kv["kids"] == "avoid"


def test_clean_air_all_go():
    plan = engine.build_plan(fake_air(10, 20), profile(members=["children"]), NOW)
    assert all(v["status"] == "go" for v in plan["verdicts"])
    assert plan["mask"]["need"] == "none"


def test_best_window_is_midday_and_in_future():
    plan = engine.build_plan(fake_air(180), profile(), NOW)
    bw = plan["best_window"]
    assert bw["label"] == "12–2 pm"          # first of the equally-clean midday runs
    assert bw["avg_pm25"] == 81.0 and not bw["tomorrow"]


def test_cigarette_and_who_numbers():
    plan = engine.build_plan(fake_air(220, 300), profile(), NOW)
    assert plan["cigarettes"] == 10.0
    assert plan["pm25_vs_who"] == round(220 / 15, 1)


def test_purifier_sizing():
    p = engine.purifier_info({"room_sqm": 20, "ceiling_m": 3, "purifier_cadr_m3h": 0})
    assert p["room_volume_m3"] == 60 and p["required_cadr_m3h"] == 300 and p["status"] == "none"
    assert engine.purifier_info({"room_sqm": 20, "ceiling_m": 3, "purifier_cadr_m3h": 330})["status"] == "strong"
    assert engine.purifier_info({"room_sqm": 20, "ceiling_m": 3, "purifier_cadr_m3h": 120})["status"] == "undersized"

    # Feet and CFM inputs
    prof = engine.clean_profile({"home": {"room_sqft": 200, "ceiling_ft": 10, "purifier_cadr_cfm": 200}})
    pf = engine.purifier_info(prof["home"])
    assert pf["room_volume_cuft"] == 2000
    assert pf["required_cadr_cfm"] == 170  # ceil((2000*5/60)/5)*5 = 170
    assert pf["status"] == "strong"


def test_commute_savings_math():
    c = engine.commute_options({"mode": "car", "km": 10, "days": 5})
    assert c["weekly_kg"] == round(10 * 2 * 5 * 170 / 1000, 1) == 17.0
    metro = next(a for a in c["alternatives"] if a["mode"] == "metro")
    assert metro["weekly_kg"] == 3.0 and metro["saved_kg"] == 14.0
    far = engine.commute_options({"mode": "car", "km": 30, "days": 5})
    assert not any(a["mode"] in ("cycle", "walk") for a in far["alternatives"])
    assert engine.commute_options({"mode": "wfh", "km": 0, "days": 0})["applicable"] is False


def test_engine_survives_missing_forecast():
    plan = engine.build_plan(fake_air(150, 200, hourly=[], kind="model"), profile(), NOW)
    assert plan["best_window"] is None
    assert all(d["aqi"] for d in plan["daily"])
    assert any("model estimate" in w for w in plan["watch_out"])


@pytest.mark.parametrize("code,is_day,cloud,precip,expected_sky", [
    (0, 1, 5, 0.0, "sunny"),
    (0, 0, 5, 0.0, "clear_night"),
    (2, 1, 45, 0.0, "partly_cloudy"),
    (3, 1, 95, 0.0, "cloudy"),
    (45, 1, 80, 0.0, "fog"),
    (63, 1, 100, 2.4, "rain"),
    (95, 1, 100, 5.0, "storm"),
])
def test_fetch_weather_maps_sky_conditions(monkeypatch, code, is_day, cloud, precip, expected_sky):
    monkeypatch.setattr(providers.net, "get_json", lambda *a, **k: {
        "current": {
            "time": "2026-11-26T17:00",
            "temperature_2m": 22.0,
            "relative_humidity_2m": 65.0,
            "wind_speed_10m": 8.0,
            "weather_code": code,
            "is_day": is_day,
            "cloud_cover": cloud,
            "precipitation": precip,
        }
    })
    w = providers.fetch_weather(28.6139, 77.2090)
    assert w is not None and w["sky"] == expected_sky and w["condition"] and w["observed_at"] == "2026-11-26T17:00"


def test_personal_account_enriches_plan_suggestions_and_risk():
    acc = {
        "display_name": "Priya",
        "age_group": "56_plus",
        "occupation": "field_outdoor",
        "sensitivities": ["asthma", "allergic_sinus"],
        "routine_window": "early_morning",
        "outdoor_activity": "running",
        "mask_preference": "surgical",
        "alert_aqi": 110,
    }
    plan = engine.build_plan(fake_air(165, 220), profile(members=[]), NOW, account=acc)
    assert plan["sensitive"] is True
    tags = [s["tag"] for s in plan["personal_suggestions"]]
    assert "Respiratory care" in tags
    assert any(t in tags for t in ("Activity plan", "Mask upgrade"))
    assert len(plan["personal_suggestions"]) <= 5


def test_fetch_weather_falls_back_to_metno(monkeypatch):
    def fake_get(url, params=None, headers=None, timeout=8):
        if "open-meteo.com" in url:
            raise providers.UpstreamError("HTTP 429", status=429)
        return {
            "properties": {
                "timeseries": [{
                    "time": "2026-11-28T06:30:00Z",
                    "data": {
                        "instant": {
                            "details": {
                                "air_temperature": 22.4,
                                "relative_humidity": 58.0,
                                "wind_speed": 1.5,
                                "cloud_area_fraction": 12.0,
                            }
                        },
                        "next_1_hours": {
                            "summary": {"symbol_code": "clearsky_day"},
                            "details": {"precipitation_amount": 0.0},
                        },
                    },
                }]
            }
        }

    monkeypatch.setattr(providers.net, "get_json", fake_get)
    w = providers.fetch_weather(28.6139, 77.2090)
    assert w is not None
    assert w["temp_c"] == 22.4
    assert w["humidity"] == 58.0
    assert w["wind_kmh"] == 5.4
    assert w["stagnant"] is True
    assert w["sky"] == "sunny"
    assert w["condition"] == "Sunny day"

    # Both upstream weather providers down still degrades cleanly to None
    monkeypatch.setattr(providers.net, "get_json", lambda *a, **k: (_ for _ in ()).throw(providers.UpstreamError("down")))
    assert providers.fetch_weather(28.6139, 77.2090) is None
