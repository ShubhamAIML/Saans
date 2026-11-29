"""Email validation, Brevo/SMTP delivery, and alert Blueprint."""
from __future__ import annotations

import datetime as dt
import logging
import re
import smtplib
import ssl
import threading
from collections.abc import Callable
from email.message import EmailMessage
from email.utils import parseaddr
from typing import Any
from urllib.parse import quote

import requests
from flask import Blueprint, jsonify

from . import engine, net
from .cache import TTLCache
from .cities import match_city_name
from .config import Config
from .email_reports import compose_detailed_email as compose_detailed_email
from .errors import UpstreamError, ValidationError
from .sheets_store import SheetsStore

log = logging.getLogger("saans")

EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
SCHEDULER_POLL_SECONDS = 60
SMTP_TIMEOUT_SECONDS = 12

_DOMAIN_TYPOS = {
    "gmial.com": "gmail.com", "gmal.com": "gmail.com", "gmai.com": "gmail.com",
    "gmil.com": "gmail.com", "gamil.com": "gmail.com", "gnail.com": "gmail.com",
    "gmail.con": "gmail.com", "gmail.co": "gmail.com", "gmail.cm": "gmail.com",
    "gmail.om": "gmail.com", "gmail.in": "gmail.com", "gmaill.com": "gmail.com",
    "googlemal.com": "googlemail.com",
    "yaho.com": "yahoo.com", "yahooo.com": "yahoo.com",
    "yahoo.con": "yahoo.com", "yahoo.cm": "yahoo.com",
    "hotmal.com": "hotmail.com", "hotmai.com": "hotmail.com", "hotnail.com": "hotmail.com",
    "outlok.com": "outlook.com", "outllok.com": "outlook.com", "outloook.com": "outlook.com",
    "redifmail.com": "rediffmail.com",
}

_MAJOR_DOMAINS = (
    "gmail.com", "yahoo.com", "yahoo.co.in", "outlook.com",
    "hotmail.com", "icloud.com", "live.com", "rediffmail.com",
    "protonmail.com", "proton.me",
)

_ALLOWED_REGIONAL = {
    "yahoo.in", "yahoo.co.uk", "outlook.in", "hotmail.in",
    "hotmail.co.uk", "live.in", "aol.com", "zoho.com", "zoho.in",
    "yandex.com", "gmx.com", "mail.com", "me.com", "msn.com",
    "nic.in", "gov.in", "edu.in",
}

_FAKE_DOMAINS = {
    "test.com", "testing.com", "fake.com", "dummy.com", "invalid.com",
    "null.com", "none.com", "asdf.com", "mailinator.com", "yopmail.com",
    "tempmail.com", "guerrillamail.com", "10minutemail.com", "sharklasers.com",
}


def _edit_dist(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(cur[-1] + 1, prev[j] + 1, prev[j - 1] + (0 if ca == cb else 1)))
        prev = cur
    return prev[-1]


def _check_domain_spelling(dom: str) -> str | None:
    if dom in ("localhost", "example.invalid") or dom.endswith((".invalid", ".local", ".localhost", ".test")):
        return f"The email domain '@{dom}' is not a valid public email domain."
    if dom in _FAKE_DOMAINS:
        return f"The email domain '@{dom}' is a test or disposable domain and cannot be used."
    if dom in _DOMAIN_TYPOS:
        return f"Check the email spelling: did you mean '@{_DOMAIN_TYPOS[dom]}' instead of '@{dom}'?"
    if dom not in _MAJOR_DOMAINS and dom not in _ALLOWED_REGIONAL:
        for maj in _MAJOR_DOMAINS:
            if abs(len(dom) - len(maj)) <= 2 and _edit_dist(dom, maj) <= 2:
                return f"Check the email spelling: did you mean '@{maj}' instead of '@{dom}'?"
    return None


def validate_recipient_email(to_email: str, strict_null_mx: bool, mx_cache: TTLCache) -> str:
    """Validate email syntax, common domain typos, Gmail username rules, and DNS MX records."""
    cleaned = str(to_email or "").strip()
    if not cleaned or len(cleaned) > 120 or ".." in cleaned or not EMAIL_RE.match(cleaned):
        raise ValidationError("Invalid email format. Please enter an address like name@gmail.com.")
    local_part, _, domain_part = cleaned.partition("@")
    dom_labels = domain_part.split(".")
    if local_part.startswith(".") or local_part.endswith(".") or any(len(lbl) == 0 for lbl in dom_labels):
        raise ValidationError("Invalid email format. Please check the domain name (e.g. name@gmail.com).")
    if not re.match(r"^[A-Za-z]{2,24}$", dom_labels[-1]):
        raise ValidationError("Invalid email format. Please check the domain name (e.g. name@gmail.com).")
    if domain_part.lower() in ("gmail.com", "googlemail.com"):
        gmail_base = local_part.split("+", 1)[0]
        if not (6 <= len(gmail_base) <= 30) or not re.match(r"^[A-Za-z0-9.]+$", gmail_base):
            raise ValidationError("Invalid Gmail address: username must be 6–30 characters using only letters, numbers, or dots.")
    dom_err = validate_email_domain(domain_part, strict_null_mx=strict_null_mx, mx_cache=mx_cache)
    if dom_err:
        raise ValidationError(dom_err)
    return cleaned


def validate_email_domain(domain: str, strict_null_mx: bool, mx_cache: TTLCache) -> str | None:
    """Return an error message if domain is mistyped, disposable, or lacks mail DNS records."""
    dom = domain.lower().strip(".")
    spelling_err = _check_domain_spelling(dom)
    if spelling_err:
        return spelling_err
    cached = mx_cache.get(dom)
    if cached is None:
        cached = _lookup_domain_dns(dom)
        if cached is None:
            return None
        mx_cache.set(dom, cached)
    status, has_mx, null_mx, has_addr = cached
    if status == 3:
        return f"The email domain '@{dom}' does not exist. Please check the email address."
    if status == 0 and not has_mx and (strict_null_mx or (not null_mx and not has_addr)):
        return f"The email domain '@{dom}' cannot receive emails. Please check the address."
    return None


def _lookup_domain_dns(dom: str) -> tuple[int | None, bool, bool, bool] | None:
    try:
        mx_res = net.get_json("https://dns.google/resolve", params={"name": dom, "type": "MX"}, timeout=3)
    except UpstreamError:
        return None
    if not isinstance(mx_res, dict) or "Status" not in mx_res:
        return None
    status = mx_res.get("Status")
    answers = mx_res.get("Answer") or []
    mx_records = [a for a in answers if isinstance(a, dict) and a.get("type") == 15]
    null_mx = any(str(a.get("data", "")).strip() == "0 ." for a in mx_records)
    has_mx = bool(mx_records) and not null_mx
    has_addr = has_mx
    if status == 0 and not mx_records:
        try:
            a_res = net.get_json("https://dns.google/resolve", params={"name": dom, "type": "A"}, timeout=3)
            has_addr = bool((a_res or {}).get("Answer")) if isinstance(a_res, dict) else False
        except UpstreamError:
            has_addr = True
    return status, has_mx, null_mx, has_addr


def send_smtp_message(cfg: Config, to_email: str, subject: str, body_text: str, html_body: str) -> None:
    """Send an email directly via SMTP (supports SSL 465 and STARTTLS 587)."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.smtp_from or cfg.smtp_user or "saans@localhost"
    msg["To"] = to_email
    msg.set_content(body_text)
    msg.add_alternative(html_body, subtype="html")
    if int(cfg.smtp_port) == 465:
        with smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=SMTP_TIMEOUT_SECONDS, context=ssl.create_default_context()) as srv:
            if cfg.smtp_user and cfg.smtp_pass:
                srv.login(cfg.smtp_user, cfg.smtp_pass)
            srv.send_message(msg)
    else:
        with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=SMTP_TIMEOUT_SECONDS) as srv:
            srv.ehlo()
            srv.starttls(context=ssl.create_default_context())
            srv.ehlo()
            if cfg.smtp_user and cfg.smtp_pass:
                srv.login(cfg.smtp_user, cfg.smtp_pass)
            srv.send_message(msg)


def send_brevo_email(cfg: Config, to_email: str, subject: str, html_body: str) -> None:
    """Send a transactional HTML email via Brevo HTTPS v3 API (port 443)."""
    raw_sender = cfg.brevo_sender_email or cfg.smtp_from or cfg.smtp_user or ""
    sender_name, sender_addr = parseaddr(raw_sender)
    sender_addr = (sender_addr or raw_sender).strip()
    if not sender_addr or "@" not in sender_addr:
        raise UpstreamError("Set BREVO_SENDER_EMAIL (or SMTP_USER) to a verified Brevo sender email.", status=400)
    payload = {
        "sender": {"name": sender_name or "Saans Air Assistant", "email": sender_addr},
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html_body,
    }
    try:
        resp = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            json=payload,
            headers={"api-key": cfg.brevo_api_key, "accept": "application/json", "content-type": "application/json"},
            timeout=SMTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        log.warning("Brevo HTTPS send failed: %s", type(exc).__name__)
        raise UpstreamError("Could not reach Brevo email API right now.", status=502) from None
    _raise_on_brevo_error(resp)


def _raise_on_brevo_error(resp: requests.Response) -> None:
    if resp.status_code < 400:
        return
    detail = ""
    try:
        detail = str((resp.json() or {}).get("message") or "").strip()
    except ValueError:
        detail = ""
    log.warning("Brevo HTTP %s: %s", resp.status_code, detail[:120])
    if resp.status_code in (401, 403):
        raise UpstreamError("Brevo API authentication failed. Check BREVO_API_KEY and verified sender email.", status=502)
    if resp.status_code == 400:
        raise UpstreamError(detail or "Brevo rejected this email request. Verify sender and recipient addresses.", status=400)
    raise UpstreamError(f"Brevo email service returned HTTP {resp.status_code}.", status=502)


def deliver_email(cfg: Config, to_email: str, subject: str, body_text: str, html_body: str) -> str:
    """Deliver email via Brevo HTTPS API when configured, otherwise SMTP."""
    if cfg.brevo_api_key:
        send_brevo_email(cfg, to_email, subject, html_body)
        return "brevo"
    send_smtp_message(cfg, to_email, subject, body_text, html_body)
    return "smtp"


def _parse_rule_last_dt(raw_last: str) -> dt.datetime | None:
    if not raw_last:
        return None
    try:
        parsed = dt.datetime.fromisoformat(raw_last)
        return parsed.replace(tzinfo=engine.IST) if parsed.tzinfo is None else parsed.astimezone(engine.IST)
    except ValueError:
        return None


def _is_rule_due(rl: dict[str, Any], cur_aqi: int, alert_aqi: int, now_ist: dt.datetime) -> bool:
    cond = rl.get("condition") or "aqi_above"
    sched_time = rl.get("schedule_time") or "07:30"
    interval_h = max(1, int(rl.get("interval_hours") or 6))
    last_dt = _parse_rule_last_dt(rl.get("last_sent_at") or "")
    hhmm_now = now_ist.strftime("%H:%M")

    daily_due = (hhmm_now >= sched_time) and (last_dt is None or last_dt.date() < now_ist.date())
    spike_due = (cur_aqi >= alert_aqi) and (last_dt is None or (now_ist - last_dt) >= dt.timedelta(hours=4))
    interval_due = (last_dt is None) or ((now_ist - last_dt) >= dt.timedelta(hours=interval_h))

    checks = {"daily_time": daily_due, "interval_hours": interval_due, "both": daily_due or spike_due}
    return checks.get(cond, spike_due)


def _extract_user_rules(acc: dict[str, Any]) -> list[dict[str, Any]]:
    rules = acc.get("email_rules") or []
    if rules or not acc.get("email_auto_enabled"):
        return rules
    return [{
        "rule_id": "default", "label": "Auto alert", "enabled": True,
        "condition": acc.get("email_condition") or "aqi_above",
        "schedule_time": acc.get("email_schedule_time") or "07:30",
        "interval_hours": int(acc.get("email_interval_hours") or 6),
        "location_id": acc.get("email_location_id") or "",
        "alert_aqi": int(acc.get("alert_aqi") or 150),
        "last_sent_at": acc.get("email_last_sent_at") or "",
    }]


def _resolve_rule_target(rl: dict[str, Any], acc: dict[str, Any], profiles_list: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    target_pid = rl.get("location_id") or ""
    chosen = next((p for p in profiles_list if p.get("profile_id") == target_pid), None) if target_pid else None
    chosen = chosen or (profiles_list[0] if profiles_list else None)
    if chosen:
        return chosen["location"], engine.clean_profile(chosen["profile"])
    if acc.get("home_city"):
        m = match_city_name(acc["home_city"])
        return ({"city": m["id"]} if m else {"city": "delhi"}), engine.clean_profile({})
    return {"city": "delhi"}, engine.clean_profile({})


def _process_user_rules(
    cfg: Config,
    store: SheetsStore,
    item: dict[str, Any],
    fetch_air: Callable[..., dict[str, Any]],
    resolve_loc: Callable[[Any], tuple[float, float, dict[str, Any] | None, str]],
    now_ist: dt.datetime,
) -> int:
    u, acc = item["user"], item["account"]
    to_email = str(u.get("email") or "").strip()
    if not to_email:
        return 0
    try:
        profiles_list = store.list_profiles(u["id"])
    except UpstreamError:
        profiles_list = []

    sent = 0
    for rl in _extract_user_rules(acc):
        if not rl.get("enabled"):
            continue
        alert_aqi = int(rl.get("alert_aqi") or acc.get("alert_aqi") or 150)
        loc_obj, prof_obj = _resolve_rule_target(rl, acc, profiles_list)
        try:
            lat, lon, city, name = resolve_loc(loc_obj)
            air = fetch_air(lat, lon, city, name, force=False)
            plan = engine.build_plan(air, prof_obj, now=now_ist, account=acc)
        except Exception as exc:
            log.warning("Auto-email air fetch failed for %s: %s", u["id"], exc)
            continue
        if not _is_rule_due(rl, air["current"]["naqi"]["value"], alert_aqi, now_ist):
            continue
        sent += _deliver_rule_email(cfg, store, u["id"], to_email, air, plan, name, acc, now_ist, rl.get("rule_id"))
    return sent


def _deliver_rule_email(
    cfg: Config,
    store: SheetsStore,
    uid: str,
    to_email: str,
    air: dict[str, Any],
    plan: dict[str, Any],
    name: str,
    acc: dict[str, Any],
    now_ist: dt.datetime,
    rule_id: str | None,
) -> int:
    subject, body_text, html_body = compose_detailed_email(air, plan, name, acc)
    try:
        deliver_email(cfg, to_email, subject, body_text, html_body)
        try:
            store.mark_auto_email_sent(uid, now_ist.isoformat(), rule_id=rule_id)
        except TypeError:
            store.mark_auto_email_sent(uid, now_ist.isoformat())
        return 1
    except Exception as exc:
        log.warning("Auto-email delivery failed for %s: %s", uid, type(exc).__name__)
        return 0


def process_scheduled_emails(
    cfg: Config,
    store: SheetsStore,
    fetch_air: Callable[..., dict[str, Any]],
    resolve_loc: Callable[[Any], tuple[float, float, dict[str, Any] | None, str]],
    now: dt.datetime | None = None,
) -> int:
    """Evaluate every user's automated email rules and deliver matching air quality reports."""
    if not (cfg.brevo_api_key or cfg.smtp_host) or not store.configured:
        return 0
    now_ist = (now or dt.datetime.now(engine.IST)).astimezone(engine.IST)
    try:
        entries = store.list_auto_email_users()
    except Exception as exc:
        log.warning("Auto-email user scan failed: %s", exc)
        return 0
    return sum(_process_user_rules(cfg, store, item, fetch_air, resolve_loc, now_ist) for item in entries)


def _send_email_response(cfg: Config, to_email: str, subject: str, body_text: str, html_body: str):
    try:
        method = deliver_email(cfg, to_email, subject, body_text, html_body)
        return jsonify(sent=True, method=method, to=to_email)
    except smtplib.SMTPRecipientsRefused:
        log.warning("SMTP recipient refused")
        return jsonify(error="email_not_found", message=f"This email address does not exist or could not receive mail ({to_email}). Please check the address."), 400
    except smtplib.SMTPDataError as exc:
        log.warning("SMTP data/recipient error (%s)", getattr(exc, "smtp_code", ""))
        return jsonify(error="email_rejected", message=f"Mail server rejected delivery to {to_email}. Verify that the email address exists."), 400
    except smtplib.SMTPAuthenticationError:
        log.warning("SMTP authentication failed")
        return jsonify(error="email_auth_failed", message="SMTP login failed. Check SMTP_USER and App Password in .env."), 502
    except UpstreamError as exc:
        return jsonify(error="email_failed", message=str(exc)), (400 if exc.status == 400 else 502)
    except Exception as exc:
        log.warning("SMTP send failed: %s", type(exc).__name__)
        return jsonify(error="email_failed", message="Could not send email via SMTP right now. Check SMTP_HOST/SMTP_PORT in .env."), 502


def create_email_bp(
    *,
    cfg: Config,
    mx_cache: TTLCache,
    throttle_fn: Callable[[], Any],
    body_fn: Callable[[], dict[str, Any]],
    context_fn: Callable[..., tuple[dict[str, Any], dict[str, Any], dict[str, Any], str, dict[str, Any] | None]],
) -> Blueprint:
    """Create the Flask Blueprint handling direct air quality email reports."""
    bp = Blueprint("email", __name__)

    @bp.post("/api/email-report")
    def api_email_report():
        data = body_fn()
        email_ready = bool(cfg.brevo_api_key or cfg.smtp_host)
        to_email = validate_recipient_email(data.get("email", ""), strict_null_mx=email_ready, mx_cache=mx_cache)
        blocked = throttle_fn()
        if blocked:
            return blocked
        air, _profile, plan, name, account = context_fn(data)
        subject, body_text, html_body = compose_detailed_email(air, plan, name, account)
        if email_ready:
            return _send_email_response(cfg, to_email, subject, body_text, html_body)
        mailto = f"mailto:{quote(to_email)}?subject={quote(subject)}&body={quote(body_text)}"
        gmail = f"https://mail.google.com/mail/?view=cm&fs=1&to={quote(to_email)}&su={quote(subject)}&body={quote(body_text)}"
        return jsonify(
            sent=False, method="mailto", smtp_configured=False,
            message="Direct email requires SMTP setup in .env (SMTP_HOST, SMTP_USER, SMTP_PASS).",
            to=to_email, mailto=mailto, gmail=gmail, subject=subject, body=body_text,
        )

    return bp


def start_scheduler_thread(process_fn: Callable[[], Any]) -> None:
    """Start the background daemon thread that checks automated email rules every 60s."""
    def _loop() -> None:
        while True:
            try:
                process_fn()
            except Exception:
                log.exception("Auto-email scheduler iteration failed")
            threading.Event().wait(SCHEDULER_POLL_SECONDS)

    threading.Thread(target=_loop, name="saans-auto-mail", daemon=True).start()
