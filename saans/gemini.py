"""Minimal Gemini REST client (generateContent, JSON mode). The key goes in a header,
never in the URL, so it cannot leak through logs or exception text."""
from __future__ import annotations

import json
import re
from typing import Any

from . import net
from .config import Config
from .errors import GeminiError, UpstreamError

BASE = "https://generativelanguage.googleapis.com/v1beta"
RETIRED_MODELS = {"gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash", "gemini-pro"}
FALLBACK_MODELS = ("gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-flash-latest")
DEFAULT_MODEL = "gemini-flash-lite-latest"
DEFAULT_TEMPERATURE = 0.4
MAX_OUTPUT_TOKENS = 2048


def parse_json_text(text: str) -> dict[str, Any]:
    """Extract and parse the outermost JSON object from a Gemini text response."""
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I)
    start, end = t.find("{"), t.rfind("}")
    if start < 0 or end <= start:
        raise GeminiError("Gemini did not return a JSON object")
    try:
        obj = json.loads(t[start:end + 1])
    except ValueError:
        raise GeminiError("Gemini returned malformed JSON") from None
    if not isinstance(obj, dict):
        raise GeminiError("Gemini JSON was not an object")
    return obj


def _candidate_models(configured_model: str) -> list[str]:
    configured = configured_model if configured_model not in RETIRED_MODELS else DEFAULT_MODEL
    models: list[str] = []
    for m in (configured, *FALLBACK_MODELS):
        if m and m not in models and m not in RETIRED_MODELS:
            models.append(m)
    return models


def _extract_candidate_text(data: Any) -> str:
    try:
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)
    except (KeyError, IndexError, TypeError):
        raise GeminiError("Gemini returned no content (possibly blocked)") from None


def generate_json(system: str, prompt: str, cfg: Config, timeout: float = 30) -> dict[str, Any]:
    """Call Gemini generateContent with fallback models and strict JSON parsing."""
    if not cfg.gemini_key:
        raise GeminiError("GEMINI_API_KEY is not set")
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": DEFAULT_TEMPERATURE,
            "maxOutputTokens": MAX_OUTPUT_TOKENS,
        },
    }
    models = _candidate_models(cfg.gemini_model)
    last = "unknown error"
    for i, model in enumerate(models):
        has_fallback = i < len(models) - 1
        try:
            data = net.post_json(
                f"{BASE}/models/{model}:generateContent",
                body,
                headers={"x-goog-api-key": cfg.gemini_key},
                timeout=timeout,
            )
            return parse_json_text(_extract_candidate_text(data))
        except UpstreamError as e:
            safe_detail = str(e).replace(cfg.gemini_key, "***")
            last = f"Gemini request failed on {model} ({safe_detail})"
            if not has_fallback:
                raise GeminiError(last) from None
        except GeminiError:
            if not has_fallback:
                raise
    raise GeminiError(last)
