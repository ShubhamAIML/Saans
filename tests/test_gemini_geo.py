"""Tests for Gemini client fallback/parsing, city geo helpers, location resolution, and Hindi plan generation."""
import pytest
from saans import cities, gemini, net
from saans.app import create_app, resolve_location
from saans.aq import AirService
from saans.config import Config
from saans.errors import GeminiError, ProviderError, UpstreamError, ValidationError

from conftest import NOW


def _gemini_ok(text: str = '{"ok": true}', finish: str = "STOP") -> dict:
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": finish}]}


# ------------------------------------------------------------------ gemini.parse_json_text & generate_json
def test_parse_json_text_handles_fences_and_noise() -> None:
    assert gemini.parse_json_text('```json\n{"headline": "Clean air"}\n```') == {"headline": "Clean air"}
    assert gemini.parse_json_text('Here is JSON: {"a": [1, 2], "b": {"c": 3}} trailing') == {"a": [1, 2], "b": {"c": 3}}
    with pytest.raises(GeminiError, match="did not return a JSON object"):
        gemini.parse_json_text("plain text without braces")


def test_generate_json_uses_header_and_skips_retired_models(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def fake_post(url, body, headers=None, timeout=40):
        model_id = url.split("/models/")[1].split(":")[0]
        calls.append((model_id, headers))
        assert headers == {"x-goog-api-key": "SECRET-KEY"}
        assert "SECRET-KEY" not in url
        assert body["generationConfig"]["responseMimeType"] == "application/json"
        return _gemini_ok('{"headline": "Stay indoors"}')

    monkeypatch.setattr(net, "post_json", fake_post)
    cfg = Config(gemini_key="SECRET-KEY", gemini_model="gemini-2.0-flash")  # retired -> replaced
    out = gemini.generate_json("sys", "prompt", cfg)
    assert out == {"headline": "Stay indoors"}
    assert calls[0][0] == "gemini-flash-lite-latest"


def test_generate_json_falls_back_across_models_and_scrubs_key(monkeypatch: pytest.MonkeyPatch) -> None:
    attempted = []

    def fake_post(url, body, headers=None, timeout=40):
        model_id = url.split("/models/")[1].split(":")[0]
        attempted.append(model_id)
        if len(attempted) == 1:
            raise UpstreamError("HTTP 429 quota for SECRET-KEY", status=429)
        return _gemini_ok('{"answer": "Wear N95"}')

    monkeypatch.setattr(net, "post_json", fake_post)
    cfg = Config(gemini_key="SECRET-KEY", gemini_model="gemini-2.5-flash")
    assert gemini.generate_json("sys", "prompt", cfg) == {"answer": "Wear N95"}
    assert len(attempted) == 2

    def all_fail(url, body, headers=None, timeout=40):
        raise UpstreamError("Invalid key SECRET-KEY", status=400)

    monkeypatch.setattr(net, "post_json", all_fail)
    with pytest.raises(GeminiError) as exc_info:
        gemini.generate_json("sys", "prompt", cfg)
    assert "SECRET-KEY" not in str(exc_info.value)


def test_generate_json_handles_empty_and_truncated_candidates(monkeypatch: pytest.MonkeyPatch, cfg: Config) -> None:
    monkeypatch.setattr(net, "post_json", lambda *a, **k: {"candidates": []})
    with pytest.raises(GeminiError, match="returned no content"):
        gemini.generate_json("sys", "prompt", cfg)

    monkeypatch.setattr(net, "post_json", lambda *a, **k: _gemini_ok("{broken", finish="MAX_TOKENS"))
    with pytest.raises(GeminiError, match="did not return a JSON object"):
        gemini.generate_json("sys", "prompt", cfg)


# ------------------------------------------------------------------ cities & resolve_location
def test_cities_reverse_geocode_and_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    cities._REV_GEO_CACHE.clear()
    calls = []

    def fake_get(url, params=None, headers=None, timeout=3):
        calls.append(params)
        return {"locality": "Kochi", "principalSubdivision": "Kerala"}

    monkeypatch.setattr(net, "get_json", fake_get)
    assert cities.reverse_geocode_name(9.931, 76.267) == "Kochi, Kerala"
    assert cities.reverse_geocode_name(9.9312, 76.2672) == "Kochi, Kerala"
    assert len(calls) == 1

    monkeypatch.setattr(net, "get_json", lambda *a, **k: (_ for _ in ()).throw(UpstreamError("timeout")))
    assert cities.reverse_geocode_name(11.11, 77.11) is None


def test_resolve_location_variants(monkeypatch: pytest.MonkeyPatch) -> None:
    lat, lon, city, name = resolve_location({"city": "delhi"})
    assert city is not None and city["id"] == "delhi" and name == "Delhi"

    monkeypatch.setattr("saans.app.reverse_geocode_name", lambda la, lo: None)
    lat, lon, city, name = resolve_location({"lat": 28.62, "lon": 77.21})
    assert city is not None and city["id"] == "delhi" and name == "Delhi area"

    lat, lon, city, name = resolve_location({"lat": 6.8, "lon": 93.8})
    assert city is None and name.endswith("°E")

    with pytest.raises(ValidationError, match="India only"):
        resolve_location({"lat": 51.5, "lon": -0.1})


# ------------------------------------------------------------------ endpoints
@pytest.fixture
def geo_client(cfg: Config, monkeypatch: pytest.MonkeyPatch, model_payload: dict):
    from saans import providers

    monkeypatch.setattr(providers, "fetch_openmeteo_aq", lambda la, lo, now=None: model_payload)
    monkeypatch.setattr(providers, "fetch_weather", lambda la, lo: None)

    def down(*a, **k):
        raise ProviderError("down")

    monkeypatch.setattr(providers, "fetch_openaq", down)
    monkeypatch.setattr(providers, "fetch_cpcb", down)
    svc = AirService(cfg, now_fn=lambda: NOW.astimezone(providers.utcnow().tzinfo))
    return lambda **kw: create_app(cfg, air_service=svc, **kw).test_client()


def test_geocode_endpoint_and_errors(geo_client, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        net,
        "get_json",
        lambda url, params=None, headers=None, timeout=6: [
            {"lat": "9.9312", "lon": "76.2673", "display_name": "Kochi, Ernakulam, Kerala, India"}
        ],
    )
    c = geo_client()
    r = c.get("/api/geocode?q=kochi")
    assert r.status_code == 200 and r.get_json()["name"] == "Kochi, Ernakulam"

    assert c.get("/api/geocode").status_code == 400

    monkeypatch.setattr(net, "get_json", lambda *a, **k: [{"lat": "51.5", "lon": "-0.1", "display_name": "London"}])
    assert c.get("/api/geocode?q=london").status_code == 400

    def boom(*a, **k):
        raise UpstreamError("Timeout")

    monkeypatch.setattr(net, "get_json", boom)
    r_err = c.get("/api/geocode?q=kochi")
    assert r_err.status_code == 503 and r_err.get_json()["error"] == "geocode_error"


def test_plan_hindi_translation_and_fallback(geo_client) -> None:
    def hindi(system, prompt, cfg):
        assert "Devanagari" in prompt
        return {
            "headline": "आज बच्चों को घर के अंदर रखें।",
            "summary": "PM2.5 बहुत ज़्यादा है, इसलिए घर में रहें।",
            "verdicts": [{"id": "exercise", "detail": "घर के अंदर कसरत करें।", "why": "तेज़ साँस से अधिक कण अंदर जाते हैं।"}],
        }

    body = {"location": {"city": "delhi"}, "profile": {"members": ["children"], "lang": "hi"}}
    j = geo_client(generate=hindi).post("/api/plan", json=body).get_json()
    assert j["ai"]["used"] is True and j["ai"]["lang"] == "hi"
    assert j["plan"]["headline"].startswith("आज")
    ex = next(v for v in j["plan"]["verdicts"] if v["id"] == "exercise")
    assert ex["detail"] == "घर के अंदर कसरत करें।" and ex["status"] in ("go", "limit", "avoid")

    def fail(system, prompt, cfg):
        raise GeminiError("Gemini ran out of output tokens")

    j_fb = geo_client(generate=fail).post("/api/plan", json=body).get_json()
    assert j_fb["ai"]["used"] is False and j_fb["ai"]["reason"] == "gemini_error"
    assert "tokens" in j_fb["ai"]["detail"]
