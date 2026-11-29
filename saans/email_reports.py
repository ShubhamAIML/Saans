"""Detailed plain-text and HTML air quality email report formatting."""
from __future__ import annotations

import html
from typing import Any


def _format_pm_text(cur: dict[str, Any]) -> str:
    parts = [
        f"PM2.5: {round(cur['pm25'])} ug/m3" if cur.get("pm25") is not None else "",
        f"PM10: {round(cur['pm10'])} ug/m3" if cur.get("pm10") is not None else "",
        f"NO2: {round(cur['no2'])} ug/m3" if cur.get("no2") is not None else "",
        f"O3: {round(cur['o3'])} ug/m3" if cur.get("o3") is not None else "",
    ]
    return " | ".join(p for p in parts if p)


def _append_section_lines(target: list[str], heading: str, items: list[str]) -> None:
    if items:
        target.extend(["", heading, *items])


def _build_text_report(air: dict[str, Any], plan: dict[str, Any], name: str, recipient_name: str) -> str:
    naqi, cur, wx = air["current"]["naqi"], air["current"], air.get("weather") or {}
    pur = (plan.get("indoor") or {}).get("purifier") or {}
    lines = [
        f"Saans Detailed Air Quality Report - {name}",
        f"Prepared for {recipient_name}" if recipient_name else "",
        f"Observed: {air['source'].get('observed_at') or '-'} ({air['source'].get('kind', '')})",
        f"AQI: {naqi['value']} ({naqi['category']}) | Breathing score: {plan.get('breathing_score', '-')}/100 | Dominant: {naqi['dominant']}",
        _format_pm_text(cur),
        f"Weather: {wx.get('temp_c')} C, {wx.get('humidity')}% humidity, {wx.get('wind_kmh')} km/h wind" if wx and wx.get("temp_c") is not None else "",
        f"Headline: {plan['headline']}",
        f"Summary: {plan['summary']}",
        f"Mask advice: {plan['mask']['text']}",
    ]
    if plan.get("best_window"):
        bw = plan["best_window"]
        lines.append(f"Cleanest window: {bw['label']}{' tomorrow' if bw.get('tomorrow') else ''} (AQI ~{bw['aqi']})")
    if pur:
        lines.append(f"Purifier check: Need >={pur.get('required_cadr_cfm')} CFM | Yours: {pur.get('your_cadr_cfm')} CFM ({pur.get('your_ach')} ACH)")
    _append_section_lines(lines, "Personalized Suggestions:", [f"- [{ps.get('tag', 'Personal')}] {ps['title']}: {ps['detail']}" for ps in plan.get("personal_suggestions") or []])
    _append_section_lines(lines, "Activity Guidance:", [f"- {v['label']}: {v['status'].upper()} - {v['detail']}" for v in plan.get("verdicts") or []])
    _append_section_lines(lines, "Next 36-Hour Routine:", [f"- {d['slot'].title()} ({d['window']}, AQI ~{d['aqi']}): {d['action']}" for d in plan.get("daily") or []])
    _append_section_lines(lines, "Indoor Protection Tips:", [f"- {tip['tip']}" for tip in (plan.get("indoor") or {}).get("tips", [])[:4]])
    _append_section_lines(lines, "Watch Out For:", [f"- {w}" for w in plan.get("watch_out") or []])
    return "\n".join(line for line in lines if line) + "\n\nSent from Saans Urban Air Quality Assistant"


def _build_html_report(air: dict[str, Any], plan: dict[str, Any], name: str, recipient_name: str) -> str:
    esc = html.escape
    naqi, cur = air["current"]["naqi"], air["current"]
    pur = (plan.get("indoor") or {}).get("purifier") or {}
    verdicts_html = "".join(f"<li><strong>{esc(v['label'])}:</strong> {esc(v['status'].upper())} &mdash; {esc(v['detail'])}</li>" for v in plan.get("verdicts") or [])
    psugs = plan.get("personal_suggestions") or []
    psugs_html = (
        "<h3 style='margin:16px 0 8px;font-size:15px;color:#0e5a8a;'>Personalized Suggestions</h3>"
        "<ul style='margin:0 0 12px;padding-left:18px;'>"
        + "".join(f"<li><strong>{esc(ps['title'])}</strong> ({esc(ps.get('tag', 'Personal'))}): {esc(ps['detail'])}</li>" for ps in psugs)
        + "</ul>"
    ) if psugs else ""
    daily = plan.get("daily") or []
    daily_html = (
        "<h3 style='margin:16px 0 8px;font-size:15px;'>Day Schedule</h3><ul style='margin:0 0 12px;padding-left:18px;'>"
        + "".join(f"<li><strong>{esc(d['slot'].title())}</strong> ({esc(d['window'])}, AQI ~{d['aqi']}): {esc(d['action'])}</li>" for d in daily)
        + "</ul>"
    ) if daily else ""
    tips = (plan.get("indoor") or {}).get("tips") or []
    indoor_html = (
        "<h3 style='margin:16px 0 8px;font-size:15px;'>Indoor Protection</h3><ul style='margin:0 0 12px;padding-left:18px;'>"
        + "".join(f"<li>{esc(tip['tip'])}</li>" for tip in tips[:4])
        + "</ul>"
    ) if tips else ""
    pm_parts = [
        f"PM2.5: <strong>{round(cur['pm25'])}</strong> &mu;g/m&sup3;" if cur.get("pm25") is not None else "",
        f"PM10: <strong>{round(cur['pm10'])}</strong> &mu;g/m&sup3;" if cur.get("pm10") is not None else "",
        f"NO2: <strong>{round(cur['no2'])}</strong>" if cur.get("no2") is not None else "",
        f"O3: <strong>{round(cur['o3'])}</strong>" if cur.get("o3") is not None else "",
    ]
    pm_line = " &bull; ".join(p for p in pm_parts if p)
    bw = plan.get("best_window")
    best_html = f"<p style='margin:0 0 10px;'><strong>Cleanest window:</strong> {esc(bw['label'])}{' tomorrow' if bw.get('tomorrow') else ''} (AQI ~{bw['aqi']})</p>" if bw else ""
    greeting_html = f"<p style='margin:0 0 8px;font-size:13px;color:#324a55;'>Prepared for <strong>{esc(recipient_name)}</strong></p>" if recipient_name else ""
    pur_html = f"<p style='margin:0 0 10px;font-size:13px;color:#324a55;'><strong>Purifier Sizing:</strong> Need &ge;{pur.get('required_cadr_cfm')} CFM &bull; Yours: {pur.get('your_cadr_cfm')} CFM ({pur.get('your_ach')} ACH)</p>" if pur else ""
    return (
        "<!doctype html><html><body style='font-family:system-ui,-apple-system,sans-serif;color:#11232c;line-height:1.5;max-width:640px;margin:0 auto;padding:20px;'>"
        "<div style='border:1px solid #d5e0e5;border-radius:14px;padding:22px;background:#f7fafb;'>"
        "<p style='margin:0 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:#4a6572;'>Saans Detailed Air Quality Report</p>"
        f"{greeting_html}<h2 style='margin:0 0 10px;font-size:22px;'>{esc(name)} &mdash; AQI {naqi['value']} ({esc(naqi['category'])})</h2>"
        f"<p style='margin:0 0 8px;'>Breathing score: <strong>{plan.get('breathing_score', '-')}/100</strong> &bull; Main pollutant: <strong>{esc(naqi['dominant'])}</strong>{' &bull; ' + pm_line if pm_line else ''}</p>"
        f"<p style='margin:0 0 10px;font-size:16px;'><strong>{esc(plan['headline'])}</strong></p>"
        f"<p style='margin:0 0 12px;color:#324a55;'>{esc(plan['summary'])}</p>"
        f"<p style='margin:0 0 10px;'><strong>Mask advice:</strong> {esc(plan['mask']['text'])}</p>"
        f"{best_html}{pur_html}{psugs_html}<h3 style='margin:16px 0 8px;font-size:15px;'>Activity guidance</h3>"
        f"<ul style='margin:0 0 12px;padding-left:18px;'>{verdicts_html}</ul>{daily_html}{indoor_html}"
        "<p style='margin:12px 0 0;font-size:12px;color:#5f7883;'>Sent directly from Saans Urban Air Quality Assistant</p></div></body></html>"
    )


def compose_detailed_email(air: dict[str, Any], plan: dict[str, Any], name: str, account: dict[str, Any] | None) -> tuple[str, str, str]:
    """Build subject, plain-text body, and HTML body for a detailed air quality report."""
    naqi = air["current"]["naqi"]
    recipient_name = (account or {}).get("display_name") or ""
    subject = f"Saans Air Report: {name} — AQI {naqi['value']} ({naqi['category']})"
    return subject, _build_text_report(air, plan, name, recipient_name), _build_html_report(air, plan, name, recipient_name)
