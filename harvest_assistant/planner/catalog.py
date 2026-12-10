"""Reference-data catalog: crops, work rates and area units.

Owner: Member 3 (planning engine & data tools).

All data is synthetic and lives in ``data/crops.json`` so it can be changed
without touching code.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

from harvest_assistant.config import DATA_DIR

METHODS = ("manual", "machine")


class CatalogError(ValueError):
    """Raised for unknown crops, unknown units or unavailable methods."""


class AmbiguousUnitError(CatalogError):
    """Raised when a unit (e.g. bigha) has no single conversion to acres."""

    def __init__(self, unit: str, hint: str):
        super().__init__(f"'{unit}' is ambiguous: {hint}")
        self.unit = unit
        self.hint = hint


@dataclass(frozen=True)
class Crop:
    key: str
    display: str
    aliases: tuple
    rates: Dict[str, Optional[float]]
    support_share: float
    max_hours_per_day: float
    notes: str = ""

    def rate(self, method: str) -> float:
        """Acres per crew member per standard (8 h) day for a method."""
        if method not in METHODS:
            raise CatalogError(f"Unknown harvest method '{method}'. Use one of {METHODS}.")
        value = self.rates.get(method)
        if value is None:
            raise CatalogError(
                f"{self.display} has no {method} work rate in the sample data "
                f"(available: {', '.join(m for m, v in self.rates.items() if v)})."
            )
        return float(value)

    def supports(self, method: str) -> bool:
        return self.rates.get(method) is not None


@dataclass(frozen=True)
class Catalog:
    crops: Dict[str, Crop]
    units: Dict[str, dict]
    standard_hours: float
    lead_ratio: int

    # ---- crops -----------------------------------------------------------
    def crop_names(self) -> List[str]:
        return [c.display for c in self.crops.values()]

    def find_crop(self, text: str) -> Optional[Crop]:
        """Return the crop whose alias equals ``text`` (case-insensitive)."""
        if not text:
            return None
        t = text.strip().lower()
        for crop in self.crops.values():
            if t == crop.key or t in crop.aliases:
                return crop
        return None

    def get_crop(self, key: str) -> Crop:
        crop = self.find_crop(key)
        if crop is None:
            raise CatalogError(
                f"'{key}' is not in the sample crop list ({', '.join(self.crop_names())})."
            )
        return crop

    def crop_alias_pattern(self) -> re.Pattern:
        aliases = sorted({a for c in self.crops.values() for a in c.aliases}, key=len, reverse=True)
        return re.compile(r"\b(" + "|".join(re.escape(a) for a in aliases) + r")\b", re.I)

    # ---- units -----------------------------------------------------------
    def canonical_unit(self, unit: str) -> Optional[str]:
        u = (unit or "").strip().lower().rstrip(".")
        for key, meta in self.units.items():
            if u == key or u in meta["aliases"]:
                return key
        return None

    def to_acres(self, value: float, unit: str = "acre") -> float:
        key = self.canonical_unit(unit or "acre")
        if key is None:
            raise CatalogError(f"Unknown area unit '{unit}'. Use acres, hectares, guntha or kanal.")
        meta = self.units[key]
        if meta.get("to_acres") is None:
            raise AmbiguousUnitError(key, meta.get("ambiguous", "no fixed conversion"))
        return float(value) * float(meta["to_acres"])

    def unit_alias_regex(self) -> str:
        aliases = sorted({a for m in self.units.values() for a in m["aliases"]}, key=len, reverse=True)
        return "|".join(re.escape(a) for a in aliases)


@lru_cache(maxsize=4)
def load_catalog(path: Optional[str] = None) -> Catalog:
    p = Path(path) if path else DATA_DIR / "crops.json"
    raw = json.loads(p.read_text(encoding="utf-8"))
    crops = {
        key: Crop(
            key=key,
            display=c["display"],
            aliases=tuple(a.lower() for a in c["aliases"]),
            rates=c["rates"],
            support_share=float(c["support_share"]),
            max_hours_per_day=float(c["max_hours_per_day"]),
            notes=c.get("notes", ""),
        )
        for key, c in raw["crops"].items()
    }
    return Catalog(
        crops=crops,
        units=raw["units"],
        standard_hours=float(raw.get("standard_hours_per_day", 8)),
        lead_ratio=int(raw.get("lead_ratio", 12)),
    )
