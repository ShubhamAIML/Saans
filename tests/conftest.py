import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from saans import providers
from saans.config import Config

IST = providers.IST
NOW = dt.datetime(2026, 11, 24, 10, 30, tzinfo=IST)


def make_hourly(base=180.0, now=NOW):
    """72 hourly rows (yesterday 00:00 .. day-after-tomorrow 00:00) with a midday dip."""
    start = (now - dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    rows = []
    floor = now.replace(minute=0, second=0, microsecond=0)
    for i in range(72):
        t = start + dt.timedelta(hours=i)
        pm25 = base * (0.45 if 12 <= t.hour <= 16 else 1.0)
        pm10 = pm25 * 1.6
        from saans import aqi
        idx = aqi.naqi(pm25, pm10)
        assert idx is not None
        rows.append({"t": t.isoformat(), "hour": t.hour, "date": t.date().isoformat(),
                     "pm25": pm25, "pm10": pm10, "aqi": idx["value"], "level": idx["level"],
                     "past": t < floor})
    return rows


@pytest.fixture
def cfg():
    return Config(openaq_key="k1", data_gov_key="k2", gemini_key="k3")


@pytest.fixture
def model_payload():
    return {"current": {"pm25": 120.0, "pm10": 190.0, "no2": 40.0, "o3": 20.0, "so2": 8.0,
                        "co": 700.0, "us_aqi": 190.0},
            "observed_at": NOW.isoformat(), "hourly": make_hourly(120.0)}
