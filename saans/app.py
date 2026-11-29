"""Flask application factory and Blueprint wiring for Saans."""
from __future__ import annotations

import logging
import math
import os
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

from flask import Flask, jsonify, render_template, request, session
from flask.json.provider import DefaultJSONProvider

from . import engine
from .aq import AirService
from .cache import RateLimiter, TTLCache
from .cities import get_city, haversine_km, in_india, match_city_name, nearest_city, reverse_geocode_name
from .config import Config
from .email_delivery import create_email_bp, process_scheduled_emails, start_scheduler_thread
from .errors import AQUnavailable, ValidationError
from .routes_air import create_air_bp
from .routes_auth import cache_profiles_summary, create_auth_bp, current_user, safe_account, safe_profiles
from .sheets_store import SheetsStore

log = logging.getLogger("saans")

MAX_CONTENT_BYTES = 16 * 1024
CACHE_TTL_MEDIUM = 600
CACHE_TTL_MX = 1800

CSP = (
    "default-src 'self'; "
    "script-src 'self' https://accounts.google.com/gsi/client; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://accounts.google.com; "
    "font-src https://fonts.gstatic.com; "
    "img-src 'self' data: https://lh3.googleusercontent.com https://*.googleusercontent.com; "
    "connect-src 'self' https://accounts.google.com/gsi/; "
    "frame-src https://accounts.google.com/gsi/; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


class SaansFlask(Flask):
    """Typed Flask subclass exposing scheduled-email trigger for tests and workers."""

    process_scheduled_emails: Callable[..., int]


def _verify_google_id_token(token: str, client_id: str) -> dict[str, str]:
    """Verify a Google Identity Services JWT and return normalized user identity fields."""
    from google.auth.transport import requests as greq
    from google.oauth2 import id_token

    info = id_token.verify_oauth2_token(token, greq.Request(), client_id)
    if info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise ValueError("invalid token issuer")
    if not info.get("email_verified") or not info.get("email") or not info.get("sub"):
        raise ValueError("unverified Google email")
    return {
        "id": str(info["sub"]),
        "email": str(info["email"]),
        "name": str(info.get("name") or str(info["email"]).split("@")[0])[:80],
        "picture": str(info.get("picture") or "")[:300],
    }


def _coord(v: Any, lo: float, hi: float, name: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise ValidationError(f"{name} must be a number between {lo} and {hi}")
    return float(v)


def _format_fallback_name(display_name: str, lat: float, lon: float, city: dict[str, Any] | None) -> str:
    if display_name:
        return display_name
    geo_name = reverse_geocode_name(lat, lon)
    if geo_name:
        return geo_name
    return f"{city['name']} area" if city else f"{lat:.2f}°N, {lon:.2f}°E"


def resolve_location(loc: Any) -> tuple[float, float, dict[str, Any] | None, str]:
    """Validate and resolve a city ID or coordinate location inside India."""
    if not isinstance(loc, dict):
        raise ValidationError("location is required")
    if "city" in loc:
        city = get_city(str(loc["city"]))
        if not city:
            raise ValidationError("unknown city")
        return float(city["lat"]), float(city["lon"]), city, str(city["name"])
    lat, lon = _coord(loc.get("lat"), -90, 90, "lat"), _coord(loc.get("lon"), -180, 180, "lon")
    if not in_india(lat, lon):
        raise ValidationError("Saans currently covers locations in India only (lat 6–38, lon 68–98).")
    display_name = " ".join(str(loc.get("name") or "").strip().split())[:120]
    matched = match_city_name(display_name) if display_name else None
    if matched and haversine_km(lat, lon, float(matched["lat"]), float(matched["lon"])) <= 20.0:
        lat, lon = float(matched["lat"]), float(matched["lon"])
    city = matched or nearest_city(lat, lon)
    return lat, lon, city, _format_fallback_name(display_name, lat, lon, city)


def _register_security_hooks(app: Flask, cfg: Config) -> None:
    """Attach same-origin CSRF check and strict HTTP security response headers."""

    @app.before_request
    def check_origin():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("Origin")
            if origin:
                parsed = urlparse(origin)
                if parsed.netloc and parsed.netloc != request.host:
                    return jsonify(error="forbidden", message="Cross-origin request blocked."), 403
        return None

    @app.after_request
    def security_headers(resp):
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        resp.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
        resp.headers["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=(), payment=()"
        if cfg.trust_proxy or request.is_secure:
            resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp


def _register_error_handlers(app: Flask) -> None:
    """Register structured JSON error handlers for domain, validation, and HTTP errors."""

    @app.errorhandler(ValidationError)
    def _bad(e):
        return jsonify(error="invalid_request", message=str(e)), 400

    @app.errorhandler(AQUnavailable)
    def _down(e):
        return jsonify(error="air_data_unavailable", message=str(e), attempts=e.attempts), 503

    @app.errorhandler(404)
    def _404(_e):
        return jsonify(error="not_found"), 404

    @app.errorhandler(413)
    def _413(_e):
        return jsonify(error="too_large", message="Request body too large."), 413

    @app.errorhandler(Exception)
    def _500(e):
        from werkzeug.exceptions import HTTPException
        if isinstance(e, HTTPException):
            return jsonify(error=(e.name or "http_error").lower().replace(" ", "_")), (e.code or 500)
        log.exception("unhandled error")
        return jsonify(error="server_error", message="Something went wrong on our side."), 500


def _json_body() -> dict[str, Any]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError("send a JSON object body")
    return data


def _resolve_cpcb_target(lat: float, lon: float, city: dict[str, Any] | None, name: str) -> str | None:
    matched = match_city_name(name) if name else None
    if matched:
        return str(matched["cpcb_city"])
    base_name = name.split(",")[0].strip() if name else ""
    if base_name and not base_name.endswith(" area") and "°" not in base_name:
        return base_name
    if city and haversine_km(lat, lon, float(city["lat"]), float(city["lon"])) <= 30.0:
        return str(city["cpcb_city"])
    return None


def _call_service_air(svc: Any, lat: float, lon: float, city: dict[str, Any] | None, cpcb_target: str | None, force: bool) -> dict[str, Any]:
    try:
        return dict(svc.get(lat, lon, city, cpcb_name=cpcb_target, force=force))
    except TypeError:
        try:
            return dict(svc.get(lat, lon, city, cpcb_name=cpcb_target))
        except TypeError:
            return dict(svc.get(lat, lon, city))


def _active_saved_profiles(store: SheetsStore) -> list[dict[str, Any]] | None:
    u = current_user()
    if not u:
        return None
    cached = session.get("profiles_summary")
    if isinstance(cached, list):
        return cached
    ps, _w = safe_profiles(store, u["id"])
    return cache_profiles_summary(ps)


def _active_account(store: SheetsStore, data: Any = None) -> dict[str, Any] | None:
    if isinstance(data, dict) and isinstance(data.get("account"), dict):
        return engine.clean_account(data["account"])
    u = current_user()
    if not u:
        return None
    cached = session.get("account")
    if isinstance(cached, dict):
        return cached
    acc, _w = safe_account(store, u)
    session["account"] = acc
    return acc


def _make_runtime_helpers(svc: Any, store: SheetsStore, limiter: RateLimiter):
    """Build throttling, air telemetry fetch, and household context callables."""

    def throttle():
        if not limiter.allow(request.remote_addr or "?"):
            return jsonify(error="rate_limited", message="Too many requests - please wait a minute."), 429
        return None

    def fetch_air(lat: float, lon: float, city: dict[str, Any] | None, name: str, force: bool = False) -> dict[str, Any]:
        cpcb_target = _resolve_cpcb_target(lat, lon, city, name)
        data = _call_service_air(svc, lat, lon, city, cpcb_target, force)
        data["location"] = {
            "name": name, "lat": round(lat, 4), "lon": round(lon, 4),
            "city_id": city["id"] if city else None, "state": city["state"] if city else None,
        }
        return data

    def build_context(data: dict[str, Any], force: bool = False):
        lat, lon, city, name = resolve_location(data.get("location"))
        profile = engine.clean_profile(data.get("profile"))
        account = _active_account(store, data)
        air = fetch_air(lat, lon, city, name, force=force)
        return air, profile, engine.build_plan(air, profile, account=account), name, account

    return _json_body, throttle, fetch_air, lambda: _active_saved_profiles(store), build_context


def create_app(
    config: Config | None = None,
    air_service: AirService | None = None,
    generate: Any = None,
    sheets_store: SheetsStore | None = None,
    verify_token: Callable[[str, str], dict[str, Any]] | None = None,
) -> SaansFlask:
    """Create and configure the Saans Flask application instance."""
    cfg = config or Config.from_env()
    app = SaansFlask(__name__, static_folder="../static", template_folder="../templates")
    app.secret_key = cfg.session_secret or os.urandom(32)
    app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_BYTES
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = bool(cfg.trust_proxy)
    if isinstance(app.json, DefaultJSONProvider):
        app.json.sort_keys = False
    if cfg.trust_proxy:
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)  # type: ignore[method-assign]

    svc = air_service or AirService(cfg)
    store = sheets_store if sheets_store is not None else SheetsStore(
        sheet_id=cfg.google_sheet_id,
        sa_file=cfg.google_service_account_file,
        sa_json=cfg.google_service_account_json,
    )
    token_verifier = verify_token or _verify_google_id_token
    limiter = RateLimiter(cfg.ai_rate_per_min)
    search_cache = TTLCache(ttl_seconds=CACHE_TTL_MEDIUM, max_items=256)
    ip_loc_cache = TTLCache(ttl_seconds=CACHE_TTL_MEDIUM, max_items=256)
    mx_cache = TTLCache(ttl_seconds=CACHE_TTL_MX, max_items=512)
    gen_kw = {"generate": generate} if generate else {}

    _register_security_hooks(app, cfg)

    @app.get("/")
    def index():
        return render_template("index.html")

    body_fn, throttle_fn, air_fn, active_saved_profiles_fn, context_fn = _make_runtime_helpers(svc, store, limiter)
    app.register_blueprint(create_air_bp(
        cfg=cfg, svc=svc, store=store, search_cache=search_cache, ip_loc_cache=ip_loc_cache,
        gen_kw=gen_kw, resolve_loc=resolve_location, air_fn=air_fn, body_fn=body_fn,
        throttle_fn=throttle_fn, context_fn=context_fn, active_saved_profiles_fn=active_saved_profiles_fn,
    ))
    app.register_blueprint(create_auth_bp(
        cfg=cfg, store=store, token_verifier=token_verifier, body_fn=body_fn,
        resolve_loc=resolve_location, throttle_fn=throttle_fn,
    ))
    app.register_blueprint(create_email_bp(
        cfg=cfg, mx_cache=mx_cache, throttle_fn=throttle_fn, body_fn=body_fn, context_fn=context_fn,
    ))

    def _run_scheduled(now=None) -> int:
        return process_scheduled_emails(cfg, store, air_fn, resolve_location, now=now)

    app.process_scheduled_emails = _run_scheduled
    if (cfg.brevo_api_key or cfg.smtp_host) and store.configured and not os.environ.get("PYTEST_CURRENT_TEST"):
        start_scheduler_thread(_run_scheduled)

    _register_error_handlers(app)
    return app
