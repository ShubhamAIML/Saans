"""Security headers, auth rate-limiting, email HTML escaping, and SheetsStore guard tests."""
from __future__ import annotations

import datetime as dt
import json
from typing import Any

import pytest
from saans import engine, providers
from saans.app import create_app
from saans.aq import AirService
from saans.config import Config
from saans.email_reports import compose_detailed_email
from saans.errors import UpstreamError
from saans.sheets_schema import PROFILES_HEADERS, PROFILES_TAB, USERS_HEADERS, USERS_TAB
from saans.sheets_store import SheetsStore
from saans.suggestions import personal_suggestions

IST = providers.IST
NOW = dt.datetime(2026, 11, 24, 10, 30, tzinfo=IST)


class _DummyResp:
    def __init__(self, status_code: int, body: dict[str, Any]):
        self.status_code = status_code
        self._body = body

    def json(self) -> dict[str, Any]:
        return self._body


def _sample_air_and_plan() -> tuple[dict[str, Any], dict[str, Any]]:
    air = {
        "location": {"name": "<script>Delhi</script>", "lat": 28.6139, "lon": 77.2090},
        "source": {"kind": "measured", "observed_at": NOW.isoformat(), "name": "CPCB"},
        "weather": {"temp_c": 22.0, "humidity": 55.0, "wind_kmh": 7.0},
        "current": {
            "pm25": 95.0,
            "pm10": 160.0,
            "no2": 32.0,
            "o3": 24.0,
            "naqi": {"value": 217, "level": 3, "category": "Poor", "dominant": "PM2.5"},
        },
        "hourly": [],
    }
    plan = engine.build_plan(
        air,
        engine.clean_profile(None),
        now=NOW,
        account={
            "display_name": "<img src=x onerror=alert(1)>",
            "age_group": "36_55",
            "occupation": "hybrid",
            "sensitivities": ["asthma"],
            "routine_window": "morning",
            "outdoor_activity": "running",
            "mask_preference": "surgical",
        },
    )
    return air, plan


def test_security_headers_coop_and_permissions_policy() -> None:
    cfg = Config(openaq_key="k", session_secret="sec")
    client = create_app(cfg).test_client()
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.headers.get("Cross-Origin-Opener-Policy") == "same-origin-allow-popups"
    perm = resp.headers.get("Permissions-Policy") or ""
    assert "geolocation=(self)" in perm and "camera=()" in perm and "microphone=()" in perm
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"


def test_auth_google_rate_limited() -> None:
    cfg = Config(openaq_key="k", google_client_id="cid-1", ai_rate_per_min=2, session_secret="sec")

    def fake_verify(_tok: str, _cid: str) -> dict[str, str]:
        return {"id": "u1", "email": "u1@gmail.com", "name": "User", "picture": ""}

    client = create_app(cfg, verify_token=fake_verify).test_client()
    assert client.post("/api/auth/google", json={"credential": "tok"}).status_code == 200
    assert client.post("/api/auth/google", json={"credential": "tok"}).status_code == 200
    limited = client.post("/api/auth/google", json={"credential": "tok"})
    assert limited.status_code == 429
    assert limited.get_json()["error"] == "rate_limited"


def test_unconfigured_sheets_returns_503_on_write(model_payload: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("saans.aq.AirService.get", lambda *_a, **_kw: {
        "location": {"name": "Delhi", "lat": 28.61, "lon": 77.21, "city_id": "delhi"},
        "source": {"kind": "model", "name": "CAMS", "observed_at": NOW.isoformat(), "stations": 0},
        "components": {"pm25": "model", "pm10": "model"},
        "current": {"pm25": 40.0, "pm10": 70.0, "no2": 10.0, "o3": 20.0, "so2": 5.0, "co": 400.0,
                    "naqi": {"value": 67, "level": 1, "category": "Satisfactory", "dominant": "PM2.5"}},
        "hourly": model_payload["hourly"],
        "attempts": [],
    })
    cfg = Config(openaq_key="k", google_client_id="cid-1", session_secret="sec")

    def fake_verify(_tok: str, _cid: str) -> dict[str, str]:
        return {"id": "u1", "email": "u1@gmail.com", "name": "User", "picture": ""}

    client = create_app(cfg, air_service=AirService(cfg), verify_token=fake_verify).test_client()
    r = client.post("/api/auth/google", json={"credential": "tok"})
    assert r.status_code == 200 and r.get_json()["sheets_enabled"] is False
    assert client.post("/api/account", json={"alert_aqi": 150}).status_code == 503


def test_email_reports_html_escapes_untrusted_text() -> None:
    air, plan = _sample_air_and_plan()
    subj, text_body, html_body = compose_detailed_email(
        air, plan, "<script>Delhi</script>", {"display_name": "<img src=x onerror=alert(1)>"}
    )
    assert "AQI 217" in subj
    assert "Prepared for <img" in text_body
    assert "<script>" not in html_body and "&lt;script&gt;Delhi&lt;/script&gt;" in html_body
    assert "<img src=x" not in html_body and "&lt;img src=x onerror=alert(1)&gt;" in html_body


def test_suggestions_handles_empty_and_populated_accounts() -> None:
    air, _plan = _sample_air_and_plan()
    pur = engine.purifier_info(engine.clean_profile(None)["home"])
    comm = engine.commute_options({"mode": "car", "km": 10, "days": 5})
    assert personal_suggestions(air, 3, None, pur, comm, {}, NOW, []) == []
    fallback = personal_suggestions(air, 3, None, pur, comm, {"display_name": "Meera"}, NOW, [])
    assert len(fallback) == 1 and fallback[0]["tag"] == "Commute"


def test_sheets_store_mark_sent_and_delete_guards() -> None:
    rule_json = json.dumps([{"rule_id": "r1", "label": "Morning", "enabled": True, "condition": "aqi_above"}])
    user_row = [
        "u1", "u1@gmail.com", "Meera", "", NOW.isoformat(), NOW.isoformat(),
        "Meera", "", "Delhi", "150", "", "", "", "[]", "", "", "", "1",
        "aqi_above", "07:30", "6", "", "", rule_json,
    ]
    writes: list[tuple[str, Any]] = []

    class _MiniSession:
        def request(self, method: str, url: str, params=None, json=None, timeout=8):  # type: ignore[no-untyped-def]
            if method == "GET" and "sheets.properties" in str((params or {}).get("fields", "")):
                return _DummyResp(200, {"sheets": [
                    {"properties": {"title": USERS_TAB, "sheetId": 1}},
                    {"properties": {"title": PROFILES_TAB, "sheetId": 2}},
                ]})
            if method == "GET" and f"/values/{USERS_TAB}!" in url:
                return _DummyResp(200, {"values": [USERS_HEADERS, user_row]})
            if method == "GET" and f"/values/{PROFILES_TAB}!" in url:
                return _DummyResp(200, {"values": [PROFILES_HEADERS]})
            writes.append((method, json))
            return _DummyResp(200, {})

    store = SheetsStore(sheet_id="s1", sa_json='{"type":"service_account"}')
    store._sess = _MiniSession()
    store.mark_auto_email_sent("u1", "2026-11-24T11:00:00+05:30", rule_id="r1")
    assert writes and writes[-1][0] == "PUT"
    written_row = writes[-1][1]["values"][0]
    assert written_row[22] == "2026-11-24T11:00:00+05:30"
    assert json.loads(written_row[23])[0]["last_sent_at"] == "2026-11-24T11:00:00+05:30"

    assert store.delete_profile("u1", "") is False
    assert store.delete_profile("u1", "missing-id") is False

    store._sheet_ids.pop(PROFILES_TAB, None)
    store._schema_ready = True
    store._sess.request = lambda method, url, **kw: _DummyResp(  # type: ignore[method-assign]
        200, {"values": [PROFILES_HEADERS, ["p1", "u1", "u1@gmail.com", "Home"] + [""] * 18]}
    )
    with pytest.raises(UpstreamError):
        store.delete_profile("u1", "p1")
