"""Small exception hierarchy so every failure mode is explicit and testable."""
from __future__ import annotations


class ValidationError(ValueError):
    """The client sent something we refuse to process (-> HTTP 400)."""


class UpstreamError(Exception):
    """An HTTP call to an external service failed. Message never contains URLs/keys."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class ProviderError(Exception):
    """One air-quality provider could not give us a usable, fresh reading."""


class AQUnavailable(Exception):
    """Every provider failed. We refuse to invent numbers, so the API returns 503."""

    def __init__(self, attempts: list[dict]):
        super().__init__("No live air-quality source is reachable right now.")
        self.attempts = attempts


class GeminiError(Exception):
    """Gemini was unavailable or returned something we could not validate."""
