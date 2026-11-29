"""Flask Blueprint for Google Sign-In auth, account preferences, and saved profiles CRUD."""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from flask import Blueprint, jsonify, session

from . import engine
from .config import Config
from .errors import UpstreamError, ValidationError
from .sheets_store import SheetsStore

log = logging.getLogger("saans")
MAX_SESSION_PROFILES = 8
MIN_ALERT_AQI = 50
MAX_ALERT_AQI = 500


@dataclass(frozen=True)
class _AuthDeps:
    cfg: Config
    store: SheetsStore
    token_verifier: Callable[[str, str], dict[str, Any]]
    body_fn: Callable[[], dict[str, Any]]
    resolve_loc: Callable[[Any], tuple[float, float, dict[str, Any] | None, str]]
    throttle_fn: Callable[[], Any] | None = None


def default_account(u: dict[str, Any]) -> dict[str, Any]:
    """Return baseline empty account settings for a signed-in user."""
    return {
        "display_name": u.get("name") or "", "phone": "", "home_city": "", "alert_aqi": 150,
        "health_notes": "", "age_group": "", "occupation": "", "sensitivities": [],
        "routine_window": "", "outdoor_activity": "", "mask_preference": "",
        "email_auto_enabled": False, "email_condition": "aqi_above",
        "email_schedule_time": "07:30", "email_interval_hours": 6,
        "email_location_id": "", "email_last_sent_at": "", "email_rules": [],
    }


def current_user() -> dict[str, Any] | None:
    """Return the verified signed-in user dict from the Flask session, or None."""
    u = session.get("user")
    return u if isinstance(u, dict) and u.get("id") else None


def cache_profiles_summary(profiles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Store a compact profile summary slice inside the signed cookie for AI prompt context."""
    summary = [
        {
            "label": p.get("label", "Saved place"),
            "location": {"name": (p.get("location") or {}).get("name", "")},
            "profile": p.get("profile") or {},
        }
        for p in (profiles or [])[:MAX_SESSION_PROFILES]
    ]
    session["profiles_summary"] = summary
    return summary


def safe_profiles(store: SheetsStore, uid: str) -> tuple[list[dict[str, Any]], str | None]:
    """Fetch saved location profiles gracefully, returning an optional warning string on error."""
    if not store.configured:
        return [], "Google Sheets storage is not configured in .env yet."
    try:
        return store.list_profiles(uid), None
    except UpstreamError as exc:
        log.warning("Sheets list failed: %s", exc)
        return [], str(exc)


def safe_account(store: SheetsStore, u: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """Fetch personal account details gracefully with default fallback."""
    if not store.configured:
        return default_account(u), "Google Sheets storage is not configured in .env yet."
    try:
        return store.get_user_details(u), None
    except UpstreamError as exc:
        log.warning("Sheets account read failed: %s", exc)
        return default_account(u), str(exc)


def _require_auth_and_sheets(store: SheetsStore, auth_msg: str) -> tuple[dict[str, Any] | None, Any]:
    u = current_user()
    if not u:
        return None, (jsonify(error="auth_required", message=auth_msg), 401)
    if not store.configured:
        return None, (
            jsonify(
                error="sheets_unconfigured",
                message="Google Sheets storage is not configured in .env (GOOGLE_SHEET_ID & service account).",
            ),
            503,
        )
    return u, None


def _parse_alert_aqi(raw: Any) -> int:
    try:
        alert_aqi = int(float(raw if raw is not None else 150))
    except (TypeError, ValueError):
        raise ValidationError(f"Alert AQI threshold must be a number between {MIN_ALERT_AQI} and {MAX_ALERT_AQI}.") from None
    if not MIN_ALERT_AQI <= alert_aqi <= MAX_ALERT_AQI:
        raise ValidationError(f"Alert AQI threshold must be between {MIN_ALERT_AQI} and {MAX_ALERT_AQI}.")
    return alert_aqi


def _login_user_with_sheets(store: SheetsStore, user: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    if not store.configured:
        return default_account(user), None
    try:
        return store.upsert_user(user), None
    except UpstreamError as exc:
        log.warning("Sheets user upsert failed: %s", exc)
        return default_account(user), str(exc)


def _view_auth_me(deps: _AuthDeps):
    u = current_user()
    if not u:
        return jsonify(user=None, account=None, profiles=[], sheets_enabled=bool(deps.store.configured), warning=None)
    account, acc_warn = safe_account(deps.store, u)
    session["account"] = account
    profiles, warn = safe_profiles(deps.store, u["id"])
    cache_profiles_summary(profiles)
    return jsonify(user=u, account=account, profiles=profiles, sheets_enabled=bool(deps.store.configured), warning=acc_warn or warn)


def _view_auth_google(deps: _AuthDeps):
    if deps.throttle_fn:
        blocked = deps.throttle_fn()
        if blocked:
            return blocked
    if not deps.cfg.google_client_id:
        return jsonify(error="google_auth_unconfigured",
                       message="Google Sign-In is not configured on this server (missing GOOGLE_CLIENT_ID in .env)."), 503
    token = str(deps.body_fn().get("credential") or "").strip()
    if not token:
        raise ValidationError("Google credential token is required.")
    try:
        user = deps.token_verifier(token, deps.cfg.google_client_id)
    except Exception:
        return jsonify(error="invalid_google_token", message="Could not verify your Google Sign-In token. Please try again."), 401
    session["user"] = user
    account, sheet_warn = _login_user_with_sheets(deps.store, user)
    session["account"] = account
    profiles, list_warn = safe_profiles(deps.store, user["id"])
    cache_profiles_summary(profiles)
    return jsonify(user=user, account=account, profiles=profiles, sheets_enabled=bool(deps.store.configured), warning=sheet_warn or list_warn)


def _view_save_account(deps: _AuthDeps):
    u, err = _require_auth_and_sheets(deps.store, "Please sign in with Google to update your profile details.")
    if err or u is None:
        return err
    data = deps.body_fn()
    cleaned = engine.clean_account({**data, "alert_aqi": _parse_alert_aqi(data.get("alert_aqi", 150))})
    try:
        account = deps.store.update_user_details(u, cleaned)
    except UpstreamError as exc:
        return jsonify(error="sheets_error", message=str(exc)), 502
    session["account"] = account
    return jsonify(account=account)


def _view_logout():
    session.pop("user", None)
    session.pop("account", None)
    session.pop("profiles_summary", None)
    return jsonify(ok=True)


def _view_list_profiles(deps: _AuthDeps):
    u, err = _require_auth_and_sheets(deps.store, "Please sign in with Google to view your saved profiles.")
    if err or u is None:
        return err
    try:
        return jsonify(profiles=deps.store.list_profiles(u["id"]))
    except UpstreamError as exc:
        return jsonify(error="sheets_error", message=str(exc)), 502


def _view_save_profile(deps: _AuthDeps):
    u, err = _require_auth_and_sheets(deps.store, "Please sign in with Google to save your household profile.")
    if err or u is None:
        return err
    data = deps.body_fn()
    label = " ".join(str(data.get("label") or "").split())[:40] or "Home"
    raw_id = data.get("profile_id")
    profile_id = str(raw_id).strip()[:32] if raw_id else None
    lat, lon, city, name = deps.resolve_loc(data.get("location"))
    loc_payload = {"name": name, "lat": round(lat, 4), "lon": round(lon, 4), "city_id": city["id"] if city else None}
    try:
        saved = deps.store.save_profile(u["id"], u["email"], label, loc_payload, engine.clean_profile(data.get("profile")), profile_id=profile_id)
        all_profiles = deps.store.list_profiles(u["id"])
        cache_profiles_summary(all_profiles)
    except UpstreamError as exc:
        return jsonify(error="sheets_error", message=str(exc)), 502
    return jsonify(saved=saved, profiles=all_profiles)


def _view_delete_profile(deps: _AuthDeps, profile_id: str):
    u, err = _require_auth_and_sheets(deps.store, "Please sign in with Google first.")
    if err or u is None:
        return err
    try:
        if not deps.store.delete_profile(u["id"], profile_id):
            return jsonify(error="not_found", message="Saved profile not found."), 404
        all_profiles = deps.store.list_profiles(u["id"])
        cache_profiles_summary(all_profiles)
        return jsonify(ok=True, profiles=all_profiles)
    except UpstreamError as exc:
        return jsonify(error="sheets_error", message=str(exc)), 502


def create_auth_bp(
    *,
    cfg: Config,
    store: SheetsStore,
    token_verifier: Callable[[str, str], dict[str, Any]],
    body_fn: Callable[[], dict[str, Any]],
    resolve_loc: Callable[[Any], tuple[float, float, dict[str, Any] | None, str]],
    throttle_fn: Callable[[], Any] | None = None,
) -> Blueprint:
    """Create the Flask Blueprint for authentication, user settings, and saved places CRUD."""
    deps = _AuthDeps(
        cfg=cfg,
        store=store,
        token_verifier=token_verifier,
        body_fn=body_fn,
        resolve_loc=resolve_loc,
        throttle_fn=throttle_fn,
    )
    bp = Blueprint("auth", __name__)
    bp.add_url_rule("/api/auth/me", endpoint="api_auth_me", view_func=lambda: _view_auth_me(deps), methods=["GET"])
    bp.add_url_rule("/api/auth/google", endpoint="api_auth_google", view_func=lambda: _view_auth_google(deps), methods=["POST"])
    bp.add_url_rule("/api/account", endpoint="api_save_account", view_func=lambda: _view_save_account(deps), methods=["POST"])
    bp.add_url_rule("/api/auth/logout", endpoint="api_auth_logout", view_func=_view_logout, methods=["POST"])
    bp.add_url_rule("/api/profiles", endpoint="api_list_profiles", view_func=lambda: _view_list_profiles(deps), methods=["GET"])
    bp.add_url_rule("/api/profiles", endpoint="api_save_profile", view_func=lambda: _view_save_profile(deps), methods=["POST"])
    bp.add_url_rule("/api/profiles/<profile_id>", endpoint="api_delete_profile", view_func=lambda profile_id: _view_delete_profile(deps, profile_id), methods=["DELETE"])
    return bp
