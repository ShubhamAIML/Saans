"""Air-quality orchestration: ground monitors first, CAMS model as a clearly-labelled fallback.

Honesty rules enforced here:
  * ground reading older than 4 h is rejected (providers.MAX_AGE)
  * if no live source works at all we raise AQUnavailable - we never invent numbers
  * the UI is told whether each number is a *measurement* or a *model estimate*
"""
from __future__ import annotations

import contextlib
import datetime as dt
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import aqi as aqimod
from . import providers
from .cache import TTLCache
from .cities import CITIES, nearest_city
from .config import Config
from .errors import AQUnavailable, ProviderError

BIAS_MIN_MODEL_PM25 = 5.0
BIAS_CLAMP = (0.4, 3.0)
INFLIGHT_WAIT_SECONDS = 15.0
BOARD_MIN_TTL_SECONDS = 900
LEADERBOARD_MAX_ITEMS = 2


def _bias_adjust(hourly: list[dict[str, Any]], factor: float) -> list[dict[str, Any]]:
    """Scale future hourly model predictions using live ground/model ratio."""
    out: list[dict[str, Any]] = []
    for hour_row in hourly:
        h = dict(hour_row)
        if not h["past"]:
            for k in ("pm25", "pm10"):
                if h[k] is not None:
                    h[k] = round(h[k] * factor, 1)
            idx = aqimod.naqi(h["pm25"], h["pm10"])
            h["aqi"], h["level"] = (idx["value"], idx["level"]) if idx else (None, None)
        out.append(h)
    return out


def _select_components(
    ground: dict[str, Any] | None,
    cm: dict[str, Any],
) -> tuple[dict[str, float | None], dict[str, str | None], dict[str, int | None], bool]:
    is_cpcb_sub = bool(ground and ground.get("value_kind") == "sub_index")
    comp: dict[str, str | None] = {}
    pm: dict[str, float | None] = {}
    subs: dict[str, int | None] = {}
    bp = {"pm25": ("PM2.5", aqimod.PM25_BREAKPOINTS), "pm10": ("PM10", aqimod.PM10_BREAKPOINTS)}
    for p, (label_p, table) in bp.items():
        if ground and ground.get(p) is not None:
            comp[p] = "measured"
            if is_cpcb_sub:
                conc = ground.get(f"{p}_ugm3")
                pm[p] = conc if conc is not None else aqimod.conc_from_sub_index(ground[p], table)
                subs[label_p] = round(float(ground[p]))
            else:
                pm[p] = round(float(ground[p]), 1)
                subs[label_p] = aqimod.sub_index(pm[p], table)
        elif cm.get(p) is not None:
            val = round(float(cm[p]), 1)
            pm[p], comp[p] = val, "model"
            subs[label_p] = aqimod.sub_index(val, table)
        else:
            pm[p], comp[p] = None, None
    return pm, comp, subs, is_cpcb_sub


def _compute_age_minutes(observed: str | None, now: dt.datetime) -> int | None:
    if not observed:
        return None
    with contextlib.suppress(ValueError):
        return max(0, int((now - dt.datetime.fromisoformat(observed)).total_seconds() // 60))
    return None


def _build_source_meta(ground: dict[str, Any] | None, observed: str | None, age: int | None) -> dict[str, Any]:
    if ground:
        return {
            "kind": "measured",
            "name": ground["label"],
            "stations": ground["stations"],
            "nearest_km": ground["nearest_km"],
            "nearest_name": ground["nearest_name"],
            "observed_at": observed,
            "age_minutes": age,
        }
    return {
        "kind": "model",
        "name": "CAMS atmospheric model via Open-Meteo (no live monitor reachable)",
        "stations": 0,
        "nearest_km": None,
        "nearest_name": None,
        "observed_at": observed,
        "age_minutes": age,
    }


def _apply_bias_calibration(
    pm: dict[str, float | None],
    ground: dict[str, Any] | None,
    cm: dict[str, Any],
    hourly: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], float | None]:
    pm25_val = pm.get("pm25")
    cm_pm25 = cm.get("pm25")
    if (
        pm25_val is not None
        and ground
        and ground.get("pm25") is not None
        and cm_pm25 is not None
        and cm_pm25 >= BIAS_MIN_MODEL_PM25
    ):
        raw_ratio = pm25_val / float(cm_pm25)
        bias = round(min(max(raw_ratio, BIAS_CLAMP[0]), BIAS_CLAMP[1]), 2)
        return _bias_adjust(hourly, bias), bias
    return hourly, None


class AirService:
    """Thread-safe coordinator fetching ground-station telemetry, CAMS models, and weather."""

    def __init__(self, cfg: Config, now_fn: Callable[[], dt.datetime] = providers.utcnow) -> None:
        self.cfg = cfg
        self.now = now_fn
        self.cache = TTLCache(cfg.cache_ttl)
        self.board_cache = TTLCache(max(cfg.cache_ttl, BOARD_MIN_TTL_SECONDS), max_items=LEADERBOARD_MAX_ITEMS)
        self._flight_lock = threading.Lock()
        self._inflight: dict[tuple[float, float, str], threading.Event] = {}

    def get(
        self,
        lat: float,
        lon: float,
        city: dict[str, Any] | None = None,
        cpcb_name: str | None = None,
        force: bool = False,
    ) -> dict[str, Any]:
        """Return cached or freshly fetched air quality payload for a coordinate/city."""
        key = (round(lat, 2), round(lon, 2), (cpcb_name or "").lower())
        wait_ev: threading.Event | None = None
        is_owner = False
        if not force:
            cached_or_wait, wait_ev, is_owner = self._acquire_flight(key)
            if cached_or_wait is not None:
                return cached_or_wait
            if not is_owner and wait_ev is not None:
                wait_ev.wait(timeout=INFLIGHT_WAIT_SECONDS)
                hit = self.cache.get(key)
                if hit:
                    return hit
        try:
            return self._compute(key, lat, lon, city, cpcb_name, force=force)
        finally:
            if is_owner and wait_ev is not None:
                with self._flight_lock:
                    self._inflight.pop(key, None)
                    wait_ev.set()

    def _acquire_flight(
        self, key: tuple[float, float, str]
    ) -> tuple[dict[str, Any] | None, threading.Event | None, bool]:
        with self._flight_lock:
            hit = self.cache.get(key)
            if hit:
                return hit, None, False
            existing = self._inflight.get(key)
            if existing is None:
                ev = threading.Event()
                self._inflight[key] = ev
                return None, ev, True
            return None, existing, False

    def _compute(
        self,
        key: tuple[float, float, str],
        lat: float,
        lon: float,
        city: dict[str, Any] | None,
        cpcb_name: str | None,
        force: bool = False,
    ) -> dict[str, Any]:
        if not force:
            hit = self.cache.get(key)
            if hit:
                return hit
        now = self.now()
        resolved_city = city or nearest_city(lat, lon)
        attempts: list[dict[str, Any]] = []
        ground, model, weather = self._fetch_sources(lat, lon, resolved_city, now, attempts, cpcb_name)

        cm = (model or {}).get("current", {})
        pm, comp, subs, is_cpcb_sub = _select_components(ground, cm)
        index = aqimod.naqi_from_sub_indices(subs) if is_cpcb_sub else aqimod.naqi(pm["pm25"], pm["pm10"])
        if index is None:
            raise AQUnavailable(attempts)

        observed = (ground or model or {}).get("observed_at")
        age = _compute_age_minutes(observed, now)
        source = _build_source_meta(ground, observed, age)
        hourly, bias = _apply_bias_calibration(pm, ground, cm, (model or {}).get("hourly", []))

        result: dict[str, Any] = {
            "fetched_at": now.astimezone(providers.IST).isoformat(),
            "current": {
                **pm,
                "no2": cm.get("no2"),
                "o3": cm.get("o3"),
                "so2": cm.get("so2"),
                "co": cm.get("co"),
                "us_aqi": cm.get("us_aqi"),
                "naqi": index,
            },
            "components": comp,
            "source": source,
            "hourly": hourly,
            "bias_factor": bias,
            "weather": weather,
            "attempts": attempts,
        }
        self.cache.set(key, result)
        return result

    def _fetch_sources(
        self,
        lat: float,
        lon: float,
        city: dict[str, Any] | None,
        now: dt.datetime,
        attempts: list[dict[str, Any]],
        cpcb_name: str | None,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
        with ThreadPoolExecutor(max_workers=2) as ex:
            f_model = ex.submit(providers.fetch_openmeteo_aq, lat, lon, now)
            f_wx = ex.submit(providers.fetch_weather, lat, lon)
            ground = self._ground(lat, lon, city, now, attempts, cpcb_name=cpcb_name)
            model: dict[str, Any] | None = None
            try:
                model = f_model.result()
                attempts.append({"provider": "open-meteo", "ok": True})
            except ProviderError as e:
                attempts.append({"provider": "open-meteo", "ok": False, "reason": str(e)})
            weather = f_wx.result()
        return ground, model, weather

    def _ground(
        self,
        lat: float,
        lon: float,
        city: dict[str, Any] | None,
        now: dt.datetime,
        attempts: list[dict[str, Any]],
        cpcb_name: str | None = None,
    ) -> dict[str, Any] | None:
        for name in self.cfg.ground_order:
            try:
                if name == "openaq":
                    g = providers.fetch_openaq(lat, lon, self.cfg.openaq_key, now)
                elif name == "cpcb":
                    target_city = cpcb_name or (str(city["cpcb_city"]) if city else None)
                    g = providers.fetch_cpcb(target_city, self.cfg.data_gov_key, now)
                else:
                    continue
            except ProviderError as e:
                attempts.append({"provider": name, "ok": False, "reason": str(e)})
                continue
            attempts.append({"provider": name, "ok": True})
            return g
        return None

    def leaderboard(self, force: bool = False) -> dict[str, Any]:
        """Fetch and rank current NAQI across all 154 indexed Indian cities."""
        if not force:
            hit = self.board_cache.get("board")
            if hit:
                return hit
        rows = providers.fetch_city_snapshots(CITIES)
        rows.sort(key=lambda r: r["aqi"], reverse=True)
        out = {
            "updated_at": self.now().astimezone(providers.IST).isoformat(),
            "source": "CAMS model via Open-Meteo (city-level estimate)",
            "cities": rows,
        }
        self.board_cache.set("board", out)
        return out
