"""Conversation state, kept outside the model (Session 3: stateless model, stateful system).

Owner: Member 2 (dialogue state & context).

Four kinds of notes (Session 3, slide 12):
  * dialogue history   -> ``history`` (last N turns, sent to the LLM as short-term memory)
  * task state         -> the slot fields below (a form being filled in)
  * plan/revision log  -> ``last_plan``, ``plan_version``, ``revisions`` (episodic record)
  * runtime metadata   -> stored per turn by the SessionStore, not here
The whole object is JSON-serialisable, so any process can resume a session
from SQLite.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict, List, Optional

HISTORY_LIMIT = 20

# fields that define the plan (copied when a what-if is applied)
PLAN_FIELDS = (
    "crop", "area_acres", "area_text", "method", "hours_per_day", "start_date", "deadline_days",
    "workers_available", "use_roster", "region", "worker_overrides", "blocked_dates",
)


@dataclass
class DialogueState:
    session_id: str
    # ---- task state (slots) ----
    crop: Optional[str] = None
    area_acres: Optional[float] = None
    area_text: Optional[str] = None
    method: str = "manual"
    method_set: bool = False
    hours_per_day: float = 8.0
    hours_set: bool = False
    start_date: Optional[str] = None  # ISO
    start_set: bool = False
    deadline_days: Optional[int] = None
    workers_available: Optional[int] = None
    use_roster: bool = False
    region: Optional[str] = None
    worker_overrides: Dict[str, int] = field(default_factory=dict)  # ISO date -> workers
    blocked_dates: Dict[str, str] = field(default_factory=dict)     # ISO date -> reason
    # ---- dialogue control ----
    expected_slot: Optional[str] = None
    ambiguous_number: Optional[float] = None
    pending_what_if: Optional[Dict[str, Any]] = None
    status: str = "collecting"  # collecting | planned | confirmed | closed
    turn_count: int = 0
    # ---- plan memory ----
    last_plan: Optional[Dict[str, Any]] = None
    plan_version: int = 0
    revisions: List[Dict[str, Any]] = field(default_factory=list)
    history: List[Dict[str, str]] = field(default_factory=list)

    # ------------------------------------------------------------------
    def add_turn(self, role: str, content: str) -> None:
        self.history.append({"role": role, "content": content})
        if len(self.history) > HISTORY_LIMIT:
            self.history = self.history[-HISTORY_LIMIT:]

    def start(self) -> Optional[dt.date]:
        return dt.date.fromisoformat(self.start_date) if self.start_date else None

    def has_workforce_info(self) -> bool:
        return bool(self.deadline_days or self.workers_available or self.use_roster)

    def missing_slots(self) -> List[str]:
        missing = []
        if not self.crop:
            missing.append("crop")
        if not self.area_acres:
            missing.append("area")
        if not self.has_workforce_info():
            missing.append("workforce")
        return missing

    def summary(self) -> Dict[str, Any]:
        """Compact view for the LLM prompt and the UI sidebar."""
        keys = ("crop", "area_text", "area_acres", "method", "hours_per_day", "start_date", "deadline_days",
                "workers_available", "use_roster", "region")
        out = {k: getattr(self, k) for k in keys if getattr(self, k) not in (None, False)}
        if self.worker_overrides:
            out["worker_overrides"] = dict(list(sorted(self.worker_overrides.items()))[:10])
        if self.blocked_dates:
            out["blocked_dates"] = self.blocked_dates
        if self.last_plan:
            out["plan_version"] = self.plan_version
            out["planned_crew"] = self.last_plan.get("crew")
            out["planned_finish"] = self.last_plan.get("finish_date")
        return out

    def plan_fields(self) -> Dict[str, Any]:
        return {k: getattr(self, k) for k in PLAN_FIELDS}

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "DialogueState":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})
