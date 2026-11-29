"""Thin HTTP helpers.

Security note: some providers (data.gov.in) take the API key as a query parameter, and
`requests` puts the full URL into its exception messages. We therefore never propagate
the original exception text - only a short, key-free description.
"""
from __future__ import annotations

from typing import Any

import requests

from .errors import UpstreamError

_session = requests.Session()
_session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json",
})

GET_TIMEOUT = 8
POST_TIMEOUT = 30


def _parse(resp: requests.Response) -> Any:
    if resp.status_code >= 400:
        raise UpstreamError(f"HTTP {resp.status_code}", status=resp.status_code)
    try:
        return resp.json()
    except ValueError as exc:  # noqa: PERF203
        raise UpstreamError("response was not valid JSON") from exc


def get_json(url: str, params: dict | None = None, headers: dict | None = None,
             timeout: float = GET_TIMEOUT) -> Any:
    try:
        resp = _session.get(url, params=params, headers=headers, timeout=timeout)
    except requests.RequestException as exc:
        raise UpstreamError(type(exc).__name__) from None
    return _parse(resp)


def post_json(url: str, body: dict, headers: dict | None = None,
              timeout: float = POST_TIMEOUT) -> Any:
    try:
        resp = _session.post(url, json=body, headers=headers, timeout=timeout)
    except requests.RequestException as exc:
        raise UpstreamError(type(exc).__name__) from None
    return _parse(resp)
