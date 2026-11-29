"""Google Sheets persistence for signed-in users and multi-location household profiles."""
from __future__ import annotations

import json
import os
import threading
import uuid
from typing import Any
from urllib.parse import quote

from .errors import UpstreamError
from .sheets_schema import PROFILES_HEADERS as PROFILES_HEADERS
from .sheets_schema import PROFILES_TAB as PROFILES_TAB
from .sheets_schema import (
    SHEETS_BASE,
    SHEETS_SCOPE,
    _int_or_default,
    _now_iso,
    _pad,
    _parse_email_rules,
    _row_to_account,
    _row_to_profile,
)
from .sheets_schema import USERS_HEADERS as USERS_HEADERS
from .sheets_schema import USERS_TAB as USERS_TAB


class SheetsStore:
    """Thread-safe Google Sheets CRUD store for users & multi-location household profiles."""

    def __init__(self, sheet_id: str = "", sa_file: str = "", sa_json: str = "", timeout: float = 8.0):
        self.sheet_id = sheet_id.strip()
        self.sa_file = sa_file.strip()
        self.sa_json = sa_json.strip()
        self.timeout = timeout
        self._lock = threading.Lock()
        self._sess: Any = None
        self._schema_ready = False
        self._sheet_ids: dict[str, int] = {}

    @property
    def configured(self) -> bool:
        if not self.sheet_id:
            return False
        if self.sa_json:
            return True
        return bool(self.sa_file and os.path.isfile(self.sa_file))

    def _build_session(self):
        if not self.configured:
            raise UpstreamError("Google Sheets storage is not configured in .env.", status=503)
        try:
            from google.auth.transport.requests import AuthorizedSession
            from google.oauth2.service_account import Credentials
        except ImportError as exc:
            raise UpstreamError("google-auth package is required for Google Sheets.") from exc

        try:
            if self.sa_json:
                info = json.loads(self.sa_json)
                creds = Credentials.from_service_account_info(info, scopes=[SHEETS_SCOPE])
            else:
                creds = Credentials.from_service_account_file(self.sa_file, scopes=[SHEETS_SCOPE])
        except Exception as exc:
            raise UpstreamError(f"Invalid Google Service Account credentials ({type(exc).__name__}).", status=500) from exc
        return AuthorizedSession(creds)

    def _get_session(self):
        if self._sess is None:
            self._sess = self._build_session()
        return self._sess

    def _req(self, method: str, suffix: str = "", params: dict | None = None, json_body: dict | None = None) -> Any:
        sess = self._get_session()
        url = f"{SHEETS_BASE}/{quote(self.sheet_id, safe='')}{suffix}"
        try:
            resp = sess.request(method, url, params=params, json=json_body, timeout=int(self.timeout))
        except Exception as exc:
            raise UpstreamError(f"Google Sheets network error ({type(exc).__name__}).") from exc
        if resp.status_code >= 400:
            raise UpstreamError(f"Google Sheets API HTTP {resp.status_code}", status=resp.status_code)
        try:
            return resp.json()
        except ValueError:
            return {}

    def _ensure_schema(self) -> None:
        if self._schema_ready:
            return
        meta = self._req("GET", params={"fields": "sheets.properties(sheetId,title)"})
        existing = {
            s["properties"]["title"]: int(s["properties"]["sheetId"])
            for s in (meta.get("sheets") or [])
            if isinstance(s, dict) and s.get("properties")
        }
        requests_batch = []
        for tab in (USERS_TAB, PROFILES_TAB):
            if tab not in existing:
                requests_batch.append({"addSheet": {"properties": {"title": tab}}})
        if requests_batch:
            res = self._req("POST", ":batchUpdate", json_body={"requests": requests_batch})
            for rep in res.get("replies") or []:
                props = (rep.get("addSheet") or {}).get("properties") or {}
                if props.get("title") and props.get("sheetId") is not None:
                    existing[props["title"]] = int(props["sheetId"])
        self._sheet_ids = existing

        for tab, headers in ((USERS_TAB, USERS_HEADERS), (PROFILES_TAB, PROFILES_HEADERS)):
            rng = f"{tab}!A1:{chr(ord('A') + len(headers) - 1)}1"
            cur = self._req("GET", f"/values/{quote(rng, safe='!:')}")
            vals = (cur.get("values") or [[]])[0] if cur.get("values") else []
            if _pad(vals, len(headers)) != headers:
                self._req(
                    "PUT",
                    f"/values/{quote(rng, safe='!:')}",
                    params={"valueInputOption": "RAW"},
                    json_body={"values": [headers]},
                )
        self._schema_ready = True

    def _read_rows(self, tab: str, num_cols: int) -> list[tuple[int, list[str]]]:
        last_col = chr(ord("A") + num_cols - 1)
        rng = f"{tab}!A2:{last_col}"
        data = self._req("GET", f"/values/{quote(rng, safe='!:')}")
        rows = []
        for idx, raw in enumerate(data.get("values") or [], start=2):
            rows.append((idx, _pad(raw, num_cols)))
        return rows

    def _write_user_row(self, row_num: int | None, values: list[str]) -> dict[str, Any]:
        last_col = chr(ord("A") + len(USERS_HEADERS) - 1)
        if row_num is not None:
            rng = f"{USERS_TAB}!A{row_num}:{last_col}{row_num}"
            self._req(
                "PUT",
                f"/values/{quote(rng, safe='!:')}",
                params={"valueInputOption": "RAW"},
                json_body={"values": [values]},
            )
        else:
            rng = f"{USERS_TAB}!A:{last_col}"
            self._req(
                "POST",
                f"/values/{quote(rng, safe='!:')}:append",
                params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
                json_body={"values": [values]},
            )
        return _row_to_account(values)

    def upsert_user(self, user: dict) -> dict[str, Any]:
        uid = str(user["id"])
        now = _now_iso()
        with self._lock:
            self._ensure_schema()
            rows = self._read_rows(USERS_TAB, len(USERS_HEADERS))
            for row_num, r in rows:
                if r[0] == uid:
                    created = r[4] or now
                    display_name = r[6] or user["name"]
                    updated = [
                        uid, user["email"], user["name"], user.get("picture", ""), created, now,
                        display_name, r[7], r[8], r[9] or "150", r[10],
                        r[11], r[12], r[13], r[14], r[15], r[16],
                        r[17] or "false", r[18] or "aqi_above", r[19] or "07:30", r[20] or "6", r[21], r[22], r[23] or "[]",
                    ]
                    return self._write_user_row(row_num, updated)
            new_row = [
                uid, user["email"], user["name"], user.get("picture", ""), now, now,
                user["name"], "", "", "150", "", "", "", "[]", "", "", "",
                "false", "aqi_above", "07:30", "6", "", "", "[]",
            ]
            return self._write_user_row(None, new_row)

    def get_user_details(self, user: dict) -> dict[str, Any]:
        uid = str(user["id"])
        with self._lock:
            self._ensure_schema()
            rows = self._read_rows(USERS_TAB, len(USERS_HEADERS))
            for _row_num, r in rows:
                if r[0] == uid:
                    return _row_to_account(r)
        return _row_to_account([uid, user.get("email", ""), user.get("name", ""), user.get("picture", "")])

    def update_user_details(self, user: dict, details: dict[str, Any]) -> dict[str, Any]:
        uid = str(user["id"])
        now = _now_iso()
        display_name = " ".join(str(details.get("display_name") or user.get("name") or "").split())[:60]
        phone = " ".join(str(details.get("phone") or "").split())[:30]
        home_city = " ".join(str(details.get("home_city") or "").split())[:60]
        alert_aqi = _int_or_default(str(details.get("alert_aqi", 150)), 150)
        alert_aqi = max(50, min(500, alert_aqi))
        health_notes = " ".join(str(details.get("health_notes") or "").split())[:300]
        age_group = str(details.get("age_group") or "").strip()[:24]
        occupation = str(details.get("occupation") or "").strip()[:32]
        sens_raw = details.get("sensitivities") or []
        sens_list = [str(s).strip()[:32] for s in sens_raw if str(s).strip()] if isinstance(sens_raw, list) else []
        routine_window = str(details.get("routine_window") or "").strip()[:24]
        outdoor_activity = str(details.get("outdoor_activity") or "").strip()[:24]
        mask_preference = str(details.get("mask_preference") or "").strip()[:24]
        email_auto = bool(details.get("email_auto_enabled", False))
        email_cond = str(details.get("email_condition") or "aqi_above").strip()[:24]
        email_time = str(details.get("email_schedule_time") or "07:30").strip()[:5]
        email_interval = max(1, min(24, _int_or_default(str(details.get("email_interval_hours", 6)), 6)))
        email_loc_id = str(details.get("email_location_id") or "").strip()[:32]
        rules_in = details.get("email_rules")
        rules_json = None
        if isinstance(rules_in, list):
            cleaned_rules = _parse_email_rules(json.dumps(rules_in))
            if any(rl.get("enabled") for rl in cleaned_rules):
                email_auto = True
            rules_json = json.dumps(cleaned_rules)

        with self._lock:
            self._ensure_schema()
            rows = self._read_rows(USERS_TAB, len(USERS_HEADERS))
            target_row = None
            created = now
            fallback_email, fallback_name, fallback_pic = "", "", ""
            last_sent_at = ""
            prev_rules_json = "[]"
            for row_num, r in rows:
                if r[0] == uid:
                    target_row = row_num
                    created = r[4] or now
                    fallback_email, fallback_name, fallback_pic = r[1], r[2], r[3]
                    last_sent_at = r[22]
                    prev_rules_json = r[23] or "[]"
                    break
            if details.get("email_last_sent_at"):
                last_sent_at = str(details["email_last_sent_at"])[:40]
            if rules_json is None:
                rules_json = prev_rules_json
            row_vals = [
                uid,
                user.get("email", fallback_email),
                user.get("name", fallback_name),
                user.get("picture", fallback_pic),
                created,
                now,
                display_name or user.get("name", ""),
                phone,
                home_city,
                str(alert_aqi),
                health_notes,
                age_group,
                occupation,
                json.dumps(sens_list),
                routine_window,
                outdoor_activity,
                mask_preference,
                "true" if email_auto else "false",
                email_cond,
                email_time,
                str(email_interval),
                email_loc_id,
                last_sent_at,
                rules_json,
            ]
            return self._write_user_row(target_row, row_vals)

    def list_auto_email_users(self) -> list[dict[str, Any]]:
        with self._lock:
            self._ensure_schema()
            rows = self._read_rows(USERS_TAB, len(USERS_HEADERS))
        out = []
        for _row_num, r in rows:
            if not r[0] or not r[1]:
                continue
            acc = _row_to_account(r)
            if not acc["email_auto_enabled"]:
                continue
            out.append({
                "user": {"id": r[0], "email": r[1], "name": r[2], "picture": r[3]},
                "account": acc,
            })
        return out

    def mark_auto_email_sent(self, user_id: str, sent_iso: str, rule_id: str | None = None) -> None:
        uid = str(user_id)
        with self._lock:
            self._ensure_schema()
            rows = self._read_rows(USERS_TAB, len(USERS_HEADERS))
            for row_num, r in rows:
                if r[0] == uid:
                    updated = list(r)
                    updated[22] = str(sent_iso)[:40]
                    if rule_id:
                        rules = _parse_email_rules(updated[23], updated)
                        for rl in rules:
                            if rl.get("rule_id") == rule_id:
                                rl["last_sent_at"] = str(sent_iso)[:40]
                        updated[23] = json.dumps(rules)
                    self._write_user_row(row_num, updated)
                    return

    def list_profiles(self, user_id: str) -> list[dict[str, Any]]:
        uid = str(user_id)
        with self._lock:
            self._ensure_schema()
            rows = self._read_rows(PROFILES_TAB, len(PROFILES_HEADERS))
        out = []
        for _row_num, r in rows:
            if r[1] != uid:
                continue
            item = _row_to_profile(r)
            if item:
                out.append(item)
        out.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
        return out

    def save_profile(
        self,
        user_id: str,
        email: str,
        label: str,
        location: dict,
        profile: dict,
        profile_id: str | None = None,
    ) -> dict[str, Any]:
        uid = str(user_id)
        now = _now_iso()
        pid = str(profile_id or "").strip() or uuid.uuid4().hex[:12]
        commute = profile.get("commute") or {}
        home = profile.get("home") or {}
        env = profile.get("environment") or {}
        last_col = chr(ord("A") + len(PROFILES_HEADERS) - 1)
        row_values = [
            pid,
            uid,
            email,
            label,
            location.get("name", ""),
            str(round(float(location["lat"]), 4)),
            str(round(float(location["lon"]), 4)),
            location.get("city_id") or "",
            json.dumps(profile.get("members") or []),
            commute.get("mode", "car"),
            str(commute.get("km", 0)),
            str(commute.get("days", 0)),
            str(home.get("room_sqft", 160)),
            str(home.get("ceiling_ft", 9)),
            str(home.get("purifier_cadr_cfm", 0)),
            profile.get("lang", "en"),
            now,
            env.get("place_type", ""),
            env.get("road_proximity", ""),
            env.get("floor_level", ""),
            env.get("ventilation_type", ""),
            env.get("location_notes", ""),
        ]
        with self._lock:
            self._ensure_schema()
            rows = self._read_rows(PROFILES_TAB, len(PROFILES_HEADERS))
            existing_row_num = None
            if profile_id:
                for rnum, r in rows:
                    if r[0] == pid and r[1] == uid:
                        existing_row_num = rnum
                        break
            if existing_row_num is not None:
                rng = f"{PROFILES_TAB}!A{existing_row_num}:{last_col}{existing_row_num}"
                self._req(
                    "PUT",
                    f"/values/{quote(rng, safe='!:')}",
                    params={"valueInputOption": "RAW"},
                    json_body={"values": [row_values]},
                )
            else:
                if profile_id and any(r[0] == pid and r[1] != uid for _n, r in rows):
                    pid = uuid.uuid4().hex[:12]
                    row_values[0] = pid
                rng = f"{PROFILES_TAB}!A:{last_col}"
                self._req(
                    "POST",
                    f"/values/{quote(rng, safe='!:')}:append",
                    params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
                    json_body={"values": [row_values]},
                )
        parsed = _row_to_profile(row_values)
        assert parsed is not None
        return parsed

    def delete_profile(self, user_id: str, profile_id: str) -> bool:
        uid = str(user_id)
        pid = str(profile_id).strip()
        if not pid:
            return False
        with self._lock:
            self._ensure_schema()
            rows = self._read_rows(PROFILES_TAB, len(PROFILES_HEADERS))
            target_row = None
            for rnum, r in rows:
                if r[0] == pid and r[1] == uid:
                    target_row = rnum
                    break
            if target_row is None:
                return False
            sheet_gid = self._sheet_ids.get(PROFILES_TAB)
            if sheet_gid is None:
                raise UpstreamError("Profiles sheet ID missing.")
            self._req(
                "POST",
                ":batchUpdate",
                json_body={
                    "requests": [{
                        "deleteDimension": {
                            "range": {
                                "sheetId": sheet_gid,
                                "dimension": "ROWS",
                                "startIndex": target_row - 1,
                                "endIndex": target_row,
                            }
                        }
                    }]
                },
            )
            return True
