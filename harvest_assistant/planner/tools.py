"""Mock external services used by the planner: weather forecast and worker roster.

Owner: Member 3. These play the part of "tools" in the course's
function-calling sense: plain Python functions with typed inputs and outputs,
called by application code (never directly by the LLM).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

from harvest_assistant.config import DATA_DIR

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


@dataclass(frozen=True)
class DayWeather:
    date: dt.date
    rain_mm: float
    alert: Optional[str]
    workable: bool


@lru_cache(maxsize=2)
def _weather_raw(path: Optional[str] = None) -> dict:
    p = Path(path) if path else DATA_DIR / "weather_forecast.json"
    return json.loads(p.read_text(encoding="utf-8"))


def list_regions() -> List[str]:
    return sorted(_weather_raw()["regions"].keys())


def find_region(text: str) -> Optional[str]:
    t = (text or "").strip().lower()
    for key, meta in _weather_raw()["regions"].items():
        if t == key or t in meta.get("aliases", []):
            return key
    return None


def region_aliases() -> Dict[str, str]:
    out = {}
    for key, meta in _weather_raw()["regions"].items():
        for a in meta.get("aliases", []) + [key]:
            out[a.lower()] = key
    return out


def get_weather(region: str, start: dt.date, days: int) -> Dict[dt.date, DayWeather]:
    """Return the mock forecast for ``days`` days from ``start``.

    Dates outside the forecast window are left out; the caller treats them
    as 'no forecast' (assumed workable, flagged in the plan notes).
    """
    raw = _weather_raw()
    reg = raw["regions"].get(region)
    if reg is None:
        raise ValueError(f"No forecast for region '{region}'. Known: {', '.join(list_regions())}")
    threshold = float(raw.get("rain_threshold_mm", 5.0))
    wanted = {start + dt.timedelta(days=i) for i in range(days)}
    out: Dict[dt.date, DayWeather] = {}
    for row in reg["forecast"]:
        d = dt.date.fromisoformat(row["date"])
        if d in wanted:
            out[d] = DayWeather(d, float(row["rain_mm"]), row.get("alert"), float(row["rain_mm"]) < threshold)
    return out


@lru_cache(maxsize=2)
def _roster(path: Optional[str] = None) -> List[dict]:
    p = Path(path) if path else DATA_DIR / "worker_roster.csv"
    with p.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def roster_size() -> int:
    return len(_roster())


def roster_availability(start: dt.date, days: int) -> Dict[dt.date, int]:
    """Number of rostered workers available on each date (by weekday)."""
    rows = _roster()
    out = {}
    for i in range(days):
        d = start + dt.timedelta(days=i)
        wd = WEEKDAYS[d.weekday()]
        out[d] = sum(1 for r in rows if wd in r["available_days"].split(";"))
    return out
