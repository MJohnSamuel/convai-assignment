"""Typed NLU contract shared by the rule parser, the LLM extractor and the dialogue manager.

Owner: Member 1 (NLU). Every NLU backend must return an ``NLUResult``, so
the backends can be swapped and compared on the same evaluation set.
"""
from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

Intent = Literal[
    "provide_info",        # gives task details (crop, area, workers, deadline, ...)
    "correction",          # changes a value already given ("actually 30 acres")
    "availability_change", # rain/holiday/fewer workers on specific days
    "what_if",             # hypothetical; do not commit until confirmed
    "explain",             # how was the plan calculated?
    "show_plan",           # repeat current plan / status
    "confirm",             # yes / apply / go ahead
    "deny",                # no / keep current
    "reset",               # start over
    "greet",
    "help",
    "goodbye",
    "out_of_scope",
    "unclear",
]

INTENTS: List[str] = list(Intent.__args__)  # type: ignore[attr-defined]


class AvailabilityChange(BaseModel):
    """A change to worker availability or workable days.

    Exactly one of ``date`` / ``day_number`` identifies the day; both empty
    means 'from the start of the harvest'.
    """

    date: Optional[dt.date] = None
    day_number: Optional[int] = Field(None, description="1-based harvest day, e.g. 'day 3'")
    onwards: bool = False
    workers: Optional[int] = Field(None, description="absolute workers available that day")
    delta: Optional[int] = Field(None, description="change in workers, e.g. -4 or +2")
    blocked: bool = False
    reason: Optional[str] = None


class Slots(BaseModel):
    crop: Optional[str] = None
    area_value: Optional[float] = None
    area_unit: Optional[str] = None
    area_unit_assumed: bool = False
    method: Optional[Literal["manual", "machine"]] = None
    hours_per_day: Optional[float] = None
    deadline_days: Optional[int] = None
    deadline_date: Optional[dt.date] = None
    start_date: Optional[dt.date] = None
    workers_available: Optional[int] = None
    use_roster: Optional[bool] = None
    region: Optional[str] = None
    availability_changes: List[AvailabilityChange] = Field(default_factory=list)
    ambiguous_number: Optional[float] = None

    def filled(self) -> Dict[str, Any]:
        """Only the slots the user actually provided (for logs and merging)."""
        out = {}
        for k, v in self.model_dump().items():
            if k in ("area_unit_assumed",):
                continue
            if v not in (None, [], False):
                out[k] = v
        return out


class NLUResult(BaseModel):
    intent: Intent = "unclear"
    is_correction: bool = False
    slots: Slots = Field(default_factory=Slots)
    source: str = "rules"
    confidence: float = 0.5
    latency_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    error: Optional[str] = None
    debug: Dict[str, Any] = Field(default_factory=dict)


class NLUContext(BaseModel):
    """What the dialogue manager tells the NLU about the conversation so far."""

    today: dt.date
    start_date: Optional[dt.date] = None
    expected_slot: Optional[str] = None
    last_bot_message: Optional[str] = None
    has_plan: bool = False
    pending_what_if: bool = False
    ambiguous_number: Optional[float] = None
    state_summary: Dict[str, Any] = Field(default_factory=dict)
    history: List[Dict[str, str]] = Field(default_factory=list)
