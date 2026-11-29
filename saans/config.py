from __future__ import annotations

import os
from dataclasses import dataclass


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Config:
    openaq_key: str = ""
    data_gov_key: str = ""
    gemini_key: str = ""
    gemini_model: str = "gemini-flash-lite-latest"
    ground_order: tuple = ("openaq", "cpcb")
    cache_ttl: int = 600
    ai_rate_per_min: int = 12
    trust_proxy: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_pass: str = ""
    smtp_from: str = ""
    brevo_api_key: str = ""
    brevo_sender_email: str = ""
    google_client_id: str = ""
    google_sheet_id: str = ""
    google_service_account_file: str = ""
    google_service_account_json: str = ""
    session_secret: str = ""

    @classmethod
    def from_env(cls) -> Config:
        """Load configuration from environment variables and optional .env file."""
        try:
            from dotenv import load_dotenv
            load_dotenv(override=True)
        except ImportError:  # python-dotenv is optional at runtime
            pass
        order = tuple(
            p.strip().lower()
            for p in os.environ.get("AQ_GROUND_ORDER", "openaq,cpcb").split(",")
            if p.strip()
        )
        return cls(
            openaq_key=os.environ.get("OPENAQ_API_KEY", "").strip(),
            data_gov_key=os.environ.get("DATA_GOV_API_KEY", "").strip(),
            gemini_key=os.environ.get("GEMINI_API_KEY", "").strip(),
            gemini_model=os.environ.get("GEMINI_MODEL", "gemini-flash-lite-latest").strip(),
            ground_order=order or ("openaq", "cpcb"),
            cache_ttl=_int("CACHE_TTL_SECONDS", 600),
            ai_rate_per_min=_int("AI_RATE_LIMIT_PER_MIN", 12),
            trust_proxy=os.environ.get("TRUST_PROXY", "") == "1",
            smtp_host=os.environ.get("SMTP_HOST", "").strip(),
            smtp_port=_int("SMTP_PORT", 587),
            smtp_user=os.environ.get("SMTP_USER", "").strip(),
            smtp_pass=os.environ.get("SMTP_PASS", "").strip(),
            smtp_from=os.environ.get("SMTP_FROM", "").strip(),
            brevo_api_key=os.environ.get("BREVO_API_KEY", "").strip(),
            brevo_sender_email=os.environ.get("BREVO_SENDER_EMAIL", "").strip(),
            google_client_id=os.environ.get("GOOGLE_CLIENT_ID", "").strip(),
            google_sheet_id=os.environ.get("GOOGLE_SHEET_ID", "").strip(),
            google_service_account_file=os.environ.get("GOOGLE_SERVICE_ACCOUNT_FILE", "").strip(),
            google_service_account_json=os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip(),
            session_secret=os.environ.get("FLASK_SECRET_KEY", "").strip(),
        )
