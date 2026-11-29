"""Flask Blueprint for air quality, search, geocoding, leaderboard, plan, and AI chat endpoints."""
from __future__ import annotations

import ipaddress
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from flask import Blueprint, jsonify, request

from . import engine, narrative, net
from .cache import TTLCache
from .cities import CITIES, in_india
from .config import Config
from .errors import ProviderError, UpstreamError, ValidationError
from .sheets_store import SheetsStore

OPEN_METEO_GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
MAX_SEARCH_LEN = 60
MAX_GEOCODE_LEN = 120


@dataclass(frozen=True)
class _AirDeps:
    cfg: Config
    svc: Any
    store: SheetsStore
    search_cache: TTLCache
    ip_loc_cache: TTLCache
    gen_kw: dict[str, Any]
    resolve_loc: Callable[[Any], tuple[float, float, dict[str, Any] | None, str]]
    air_fn: Callable[..., dict[str, Any]]
    body_fn: Callable[[], dict[str, Any]]
    throttle_fn: Callable[[], Any]
    context_fn: Callable[..., tuple[dict[str, Any], dict[str, Any], dict[str, Any], str, dict[str, Any] | None]]
    active_saved_profiles_fn: Callable[[], list[dict[str, Any]] | None]


def _parse_search_results(raw_results: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in raw_results or []:
        if not isinstance(r, dict):
            continue
        try:
            lat, lon = float(r["latitude"]), float(r["longitude"])
        except (KeyError, TypeError, ValueError):
            continue
        name = str(r.get("name") or "").strip()
        if name and in_india(lat, lon):
            out.append({
                "id": r.get("id"), "name": name, "state": str(r.get("admin1") or "").strip(),
                "lat": round(lat, 4), "lon": round(lon, 4),
            })
    return out


def _resolve_global_ip(remote_addr: str | None) -> str:
    try:
        addr = ipaddress.ip_address(remote_addr or "")
        return str(addr) if addr.is_global else ""
    except ValueError:
        return ""


def _parse_ip_geo_candidate(d: Any) -> dict[str, Any] | None:
    if not isinstance(d, dict) or d.get("success") is False:
        return None
    if d.get("status") and d.get("status") != "success":
        return None
    try:
        lat = float(d["lat"] if "lat" in d else d["latitude"])
        lon = float(d["lon"] if "lon" in d else d["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    city = str(d.get("city") or "").strip()
    region = str(d.get("regionName") or d.get("region") or "").strip()
    name = f"{city}, {region}" if city and region and city != region else (city or region or f"{lat:.2f}°N, {lon:.2f}°E")
    return {"lat": round(lat, 4), "lon": round(lon, 4), "name": name, "source": "ip"}


def _lookup_ip_location(ip_param: str) -> tuple[dict[str, Any], int]:
    candidates = [
        (f"https://ipwho.is/{ip_param}" if ip_param else "https://ipwho.is/", None),
        (
            f"http://ip-api.com/json/{ip_param}" if ip_param else "http://ip-api.com/json/",
            {"fields": "status,countryCode,city,regionName,lat,lon"},
        ),
    ]
    for url, params in candidates:
        try:
            parsed = _parse_ip_geo_candidate(net.get_json(url, params=params, timeout=4))
        except UpstreamError:
            continue
        if parsed is None:
            continue
        if not in_india(parsed["lat"], parsed["lon"]):
            return {"error": "outside_india", "message": "Detected IP location is outside India."}, 400
        return parsed, 200
    return {"error": "ip_location_unavailable", "message": "Could not detect your location automatically."}, 503


def _extract_air_query_loc() -> dict[str, Any]:
    if "city" in request.args:
        return {"city": request.args["city"]}
    try:
        loc: dict[str, Any] = {"lat": float(request.args.get("lat", "")), "lon": float(request.args.get("lon", ""))}
    except ValueError:
        raise ValidationError("provide ?city=<id> or ?lat=&lon=") from None
    if request.args.get("name"):
        loc["name"] = request.args["name"]
    return loc


def _format_geocode_response(results: Any, fallback_query: str):
    if not isinstance(results, list) or not results:
        return jsonify(error="not_found", message="No location found in India for that query."), 404
    r = results[0]
    try:
        lat, lon = float(r["lat"]), float(r["lon"])
    except (KeyError, TypeError, ValueError):
        return jsonify(error="geocode_error", message="Invalid geocode response."), 503
    if not in_india(lat, lon):
        return jsonify(error="outside_india", message="Saans currently covers locations in India only."), 400
    parts = [p.strip() for p in str(r.get("display_name", "")).split(",") if p.strip()]
    name = ", ".join(parts[:2]) if len(parts) >= 2 and parts[1].lower() != "india" else (parts[0] if parts else fallback_query)
    return jsonify(lat=round(lat, 4), lon=round(lon, 4), name=name)


def _view_search(deps: _AirDeps):
    q = " ".join(str(request.args.get("q", "")).split()).strip()
    if not 2 <= len(q) <= MAX_SEARCH_LEN:
        return jsonify([])
    cache_key = q.lower()
    hit = deps.search_cache.get(cache_key)
    if hit is not None:
        return jsonify(hit)
    try:
        data = net.get_json(
            OPEN_METEO_GEO_URL,
            params={"name": q, "count": 8, "language": "en", "format": "json", "countryCode": "IN"},
            timeout=5,
        )
    except UpstreamError:
        return jsonify(error="search_unavailable", message="Location search service is unavailable right now. Please try again in a moment."), 503
    out = _parse_search_results(data.get("results") if isinstance(data, dict) else None)
    deps.search_cache.set(cache_key, out)
    return jsonify(out)


def _view_geocode():
    q = str(request.args.get("q", "")).strip()
    if not q or len(q) > MAX_GEOCODE_LEN:
        raise ValidationError("provide ?q=<city, address, or pincode>")
    try:
        results = net.get_json(
            NOMINATIM_SEARCH_URL,
            params={"q": f"{q}, India", "format": "json", "limit": 1, "countrycodes": "in"},
            headers={"User-Agent": "Saans/2.0 (air quality assistant)"},
            timeout=6,
        )
    except UpstreamError as e:
        return jsonify(error="geocode_error", message=str(e)), 503
    return _format_geocode_response(results, q)


def _view_ip_location(deps: _AirDeps):
    ip_param = _resolve_global_ip(request.remote_addr)
    ip_key = ip_param or "local"
    cached = deps.ip_loc_cache.get(ip_key)
    if cached is not None:
        return jsonify(cached)
    payload, status = _lookup_ip_location(ip_param)
    if status == 200:
        deps.ip_loc_cache.set(ip_key, payload)
    return jsonify(payload), status


def _view_config(deps: _AirDeps):
    return jsonify(
        cities=[{"id": c["id"], "name": c["name"], "state": c["state"]} for c in CITIES],
        members=list(engine.MEMBERS),
        commute_modes=[{"id": k, "label": v[0], "g_per_km": v[1]} for k, v in engine.COMMUTE.items()],
        services={"gemini": bool(deps.cfg.gemini_key), "openaq": bool(deps.cfg.openaq_key),
                  "cpcb": bool(deps.cfg.data_gov_key), "smtp": bool(deps.cfg.brevo_api_key or deps.cfg.smtp_host)},
        google={"auth_enabled": bool(deps.cfg.google_client_id),
                "sheets_enabled": bool(deps.store.configured),
                "client_id": deps.cfg.google_client_id},
    )


def _view_air(deps: _AirDeps):
    loc = _extract_air_query_loc()
    force = request.args.get("refresh", "").lower() in ("1", "true", "yes")
    lat, lon, city, name = deps.resolve_loc(loc)
    return jsonify(deps.air_fn(lat, lon, city, name, force=force))


def _view_leaderboard(deps: _AirDeps):
    force = request.args.get("refresh", "").lower() in ("1", "true", "yes")
    try:
        try:
            return jsonify(deps.svc.leaderboard(force=force))
        except TypeError:
            return jsonify(deps.svc.leaderboard())
    except ProviderError as e:
        return jsonify(error="leaderboard_unavailable", message=str(e)), 503


def _view_plan(deps: _AirDeps):
    data = deps.body_fn()
    use_ai = data.get("ai", True) is not False
    if use_ai:
        blocked = deps.throttle_fn()
        if blocked:
            return blocked
    air, profile, plan, name, account = deps.context_fn(data, force=bool(data.get("refresh")))
    saved_profiles = deps.active_saved_profiles_fn()
    ai = (
        narrative.enrich(plan, air, profile, name, deps.cfg, **deps.gen_kw, account=account, saved_profiles=saved_profiles)
        if use_ai else {"used": False, "reason": "skipped"}
    )
    return jsonify(air=air, plan=plan, ai=ai, profile=profile)


def _view_chat(deps: _AirDeps):
    blocked = deps.throttle_fn()
    if blocked:
        return blocked
    data = deps.body_fn()
    question = narrative.clean_question(data.get("question"))
    air, profile, plan, name, account = deps.context_fn(data)
    saved_profiles = deps.active_saved_profiles_fn()
    return jsonify(narrative.answer(question, air, profile, plan, name, deps.cfg, **deps.gen_kw, account=account, saved_profiles=saved_profiles))


def create_air_bp(
    *,
    cfg: Config,
    svc: Any,
    store: SheetsStore,
    search_cache: TTLCache,
    ip_loc_cache: TTLCache,
    gen_kw: dict[str, Any],
    resolve_loc: Callable[[Any], tuple[float, float, dict[str, Any] | None, str]],
    air_fn: Callable[..., dict[str, Any]],
    body_fn: Callable[[], dict[str, Any]],
    throttle_fn: Callable[[], Any],
    context_fn: Callable[..., tuple[dict[str, Any], dict[str, Any], dict[str, Any], str, dict[str, Any] | None]],
    active_saved_profiles_fn: Callable[[], list[dict[str, Any]] | None],
) -> Blueprint:
    """Create the Flask Blueprint serving air telemetry, search, plans, and chat."""
    deps = _AirDeps(
        cfg=cfg, svc=svc, store=store, search_cache=search_cache, ip_loc_cache=ip_loc_cache,
        gen_kw=gen_kw, resolve_loc=resolve_loc, air_fn=air_fn, body_fn=body_fn,
        throttle_fn=throttle_fn, context_fn=context_fn, active_saved_profiles_fn=active_saved_profiles_fn,
    )
    bp = Blueprint("air", __name__)
    bp.add_url_rule("/api/health", view_func=lambda: jsonify(status="ok"), methods=["GET"])
    bp.add_url_rule("/api/search", endpoint="api_search", view_func=lambda: _view_search(deps), methods=["GET"])
    bp.add_url_rule("/api/geocode", endpoint="api_geocode", view_func=_view_geocode, methods=["GET"])
    bp.add_url_rule("/api/ip-location", endpoint="api_ip_location", view_func=lambda: _view_ip_location(deps), methods=["GET"])
    bp.add_url_rule("/api/config", endpoint="public_config", view_func=lambda: _view_config(deps), methods=["GET"])
    bp.add_url_rule("/api/air", endpoint="api_air", view_func=lambda: _view_air(deps), methods=["GET"])
    bp.add_url_rule("/api/leaderboard", endpoint="api_leaderboard", view_func=lambda: _view_leaderboard(deps), methods=["GET"])
    bp.add_url_rule("/api/plan", endpoint="api_plan", view_func=lambda: _view_plan(deps), methods=["POST"])
    bp.add_url_rule("/api/chat", endpoint="api_chat", view_func=lambda: _view_chat(deps), methods=["POST"])
    return bp
