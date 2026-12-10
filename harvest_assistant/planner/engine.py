"""Deterministic harvest-crew planning engine.

Owner: Member 3.

Design choice: all arithmetic lives here, in plain Python. The LLM only
*understands* the user. It never computes crew sizes or dates, so the numbers
are reproducible and testable (see tests/test_planner.py).

Core model
----------
    worker_days   = area_acres / rate(crop, method)       # in 8-hour days
    day_capacity  = workers_on_day * rate * hours / 8     # acres per day
    workable day  = no forecast rain >= threshold AND not blocked by the user
    workers_on_day= min(crew or roster_count(day), user cap for that day)

The plan is a day-by-day simulation, so rain days, per-day worker caps and
roster availability are handled the same way.
"""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import asdict, dataclass, field, replace
from typing import Dict, List, Optional

from harvest_assistant.config import MAX_PLAN_DAYS
from harvest_assistant.planner import tools
from harvest_assistant.planner.catalog import CatalogError, load_catalog


class PlanningError(ValueError):
    """Inputs that cannot produce any plan (e.g. no workable days)."""


@dataclass
class PlanInputs:
    crop: str
    area_acres: float
    start_date: dt.date
    method: str = "manual"
    hours_per_day: float = 8.0
    deadline_days: Optional[int] = None
    workers_available: Optional[int] = None
    use_roster: bool = False
    region: Optional[str] = None
    worker_caps: Dict[dt.date, int] = field(default_factory=dict)
    blocked_dates: Dict[dt.date, str] = field(default_factory=dict)

    @property
    def mode(self) -> str:
        has_workforce = self.workers_available is not None or self.use_roster
        if self.deadline_days and has_workforce:
            return "both"
        if self.deadline_days:
            return "deadline"
        if has_workforce:
            return "workforce"
        raise PlanningError("Need a deadline, a worker count, or the roster to plan.")

    @property
    def deadline_end(self) -> Optional[dt.date]:
        if not self.deadline_days:
            return None
        return self.start_date + dt.timedelta(days=int(self.deadline_days) - 1)


@dataclass
class DayPlan:
    date: dt.date
    workable: bool
    reason: str
    workers: int
    acres_done: float
    acres_remaining: float

    def to_row(self) -> dict:
        return {
            "date": self.date.strftime("%a %d %b"),
            "status": "work" if self.workable and self.workers > 0 else (self.reason or "idle"),
            "workers": self.workers,
            "acres_done": round(self.acres_done, 2),
            "acres_left": round(self.acres_remaining, 2),
        }


@dataclass
class PlanResult:
    mode: str
    crop: str
    crop_display: str
    method: str
    area_acres: float
    hours_per_day: float
    rate: float
    worker_days: float
    start_date: dt.date
    deadline_end: Optional[dt.date]
    crew: int
    crew_breakdown: Dict[str, int]
    finish_date: Optional[dt.date]
    calendar_days: Optional[int]
    workable_days_used: int
    feasible: bool
    required_crew_for_deadline: Optional[int]
    deadline_workable_days: Optional[int]
    schedule: List[DayPlan]
    options: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def summary(self) -> dict:
        """Small JSON-safe dict kept in dialogue state for diffs/explanations."""
        return {
            "mode": self.mode,
            "crop": self.crop,
            "method": self.method,
            "area_acres": round(self.area_acres, 2),
            "hours_per_day": self.hours_per_day,
            "crew": self.crew,
            "finish_date": self.finish_date.isoformat() if self.finish_date else None,
            "calendar_days": self.calendar_days,
            "feasible": self.feasible,
            "required_crew_for_deadline": self.required_crew_for_deadline,
            "worker_days": round(self.worker_days, 2),
            "rate": self.rate,
        }

    def schedule_rows(self) -> List[dict]:
        return [d.to_row() for d in self.schedule]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _validate(inp: PlanInputs) -> None:
    cat = load_catalog()
    crop = cat.get_crop(inp.crop)
    crop.rate(inp.method)  # raises CatalogError if the method is unavailable
    if not (0 < inp.area_acres <= 5000):
        raise PlanningError("Area must be greater than 0 and at most 5,000 acres.")
    if not (1 <= inp.hours_per_day <= crop.max_hours_per_day):
        raise PlanningError(
            f"Working hours must be between 1 and {crop.max_hours_per_day:g} per day for {crop.display}."
        )
    if inp.deadline_days is not None and not (1 <= inp.deadline_days <= MAX_PLAN_DAYS):
        raise PlanningError(f"Deadline must be between 1 and {MAX_PLAN_DAYS} days.")
    if inp.workers_available is not None and not (1 <= inp.workers_available <= 500):
        raise PlanningError("Available workers must be between 1 and 500.")


def crew_breakdown(crop_key: str, crew: int) -> Dict[str, int]:
    cat = load_catalog()
    crop = cat.get_crop(crop_key)
    support = int(round(crew * crop.support_share))
    support = min(support, max(crew - 1, 0))
    leads = math.ceil(crew / cat.lead_ratio) if crew >= 6 else 0
    return {"harvesters": crew - support, "support": support, "leads_included": leads}


def _calendar(inp: PlanInputs, n_days: int):
    """Return (date, workable, reason, roster_count|None, user_override|None) per day."""
    weather = {}
    if inp.region:
        weather = tools.get_weather(inp.region, inp.start_date, n_days)
    roster = tools.roster_availability(inp.start_date, n_days) if inp.use_roster else {}
    out = []
    for i in range(n_days):
        d = inp.start_date + dt.timedelta(days=i)
        workable, reason = True, ""
        if d in inp.blocked_dates:
            workable, reason = False, inp.blocked_dates[d] or "blocked"
        elif d in weather and not weather[d].workable:
            workable, reason = False, f"rain {weather[d].rain_mm:g} mm (forecast)"
        out.append((d, workable, reason, roster.get(d) if inp.use_roster else None, inp.worker_caps.get(d)))
    return out


def simulate(inp: PlanInputs, crew: Optional[int], horizon: int = MAX_PLAN_DAYS,
             absolute_overrides: bool = True) -> List[DayPlan]:
    """Day-by-day simulation.

    ``crew`` None means 'use the roster count for each day'. A user override
    for a day ("only 6 workers on Friday", "2 more from day 3") is the number
    of workers on that day. In deadline mode (``absolute_overrides=False``)
    it acts as a cap on the computed crew instead.
    """
    cat = load_catalog()
    rate = cat.get_crop(inp.crop).rate(inp.method)
    factor = inp.hours_per_day / cat.standard_hours
    remaining = inp.area_acres
    days: List[DayPlan] = []
    for d, workable, reason, roster_n, override in _calendar(inp, horizon):
        if remaining <= 1e-9:
            break
        base = roster_n if crew is None else crew
        base = base or 0
        if override is None:
            workers = base
        elif absolute_overrides or crew is None:
            workers = override
        else:
            workers = min(base, override)
        workers = max(int(workers), 0)
        if not workable:
            days.append(DayPlan(d, False, reason, 0, 0.0, remaining))
            continue
        if workers <= 0:
            days.append(DayPlan(d, True, "no workers available", 0, 0.0, remaining))
            continue
        done = min(remaining, workers * rate * factor)
        remaining -= done
        days.append(DayPlan(d, True, "", workers, done, max(remaining, 0.0)))
    return days


def _finished(days: List[DayPlan]) -> bool:
    return bool(days) and days[-1].acres_remaining <= 1e-6


def _workable_in_window(inp: PlanInputs) -> int:
    cal = _calendar(replace(inp, use_roster=False, worker_caps={}), inp.deadline_days)
    return sum(1 for _, w, _, _, _ in cal if w)


def _min_crew_for_deadline(inp: PlanInputs) -> Optional[int]:
    """Smallest constant crew that finishes within the deadline.

    Ignores roster limits and per-day worker overrides (only rain/blocked days
    count), so it answers "how many people do I need on every working day?".
    """
    probe = replace(inp, use_roster=False, worker_caps={})
    workable = _workable_in_window(inp)
    if workable == 0:
        return None
    rate = load_catalog().get_crop(inp.crop).rate(inp.method)
    factor = inp.hours_per_day / load_catalog().standard_hours
    crew = max(1, math.ceil(inp.area_acres / rate / (workable * factor) - 1e-9))
    while crew <= 500:
        days = simulate(probe, crew, horizon=inp.deadline_days, absolute_overrides=False)
        if _finished(days):
            return crew
        crew += 1
    return None


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------
def compute_plan(inp: PlanInputs) -> PlanResult:
    _validate(inp)
    cat = load_catalog()
    crop = cat.get_crop(inp.crop)
    inp = replace(inp, crop=crop.key)
    rate = crop.rate(inp.method)
    worker_days = inp.area_acres / rate
    mode = inp.mode
    notes: List[str] = []
    options: List[str] = []

    required = _min_crew_for_deadline(inp) if inp.deadline_days else None

    if mode == "deadline":
        if required is None:
            raise PlanningError(
                "No workable days fall inside the deadline window (rain or blocked days). "
                "Please extend the deadline or change the start date."
            )
        crew = required
        days = simulate(inp, crew, horizon=inp.deadline_days, absolute_overrides=False)
    else:
        crew_param = None if inp.use_roster else inp.workers_available
        days = simulate(inp, crew_param)
        if inp.use_roster:
            crew = max((d.workers for d in days), default=0)
            notes.append(
                f"Worker numbers come from the roster ({tools.roster_size()} people, availability varies by weekday)."
            )
        else:
            crew = int(inp.workers_available)

    if inp.region and days:
        span = (days[-1].date - inp.start_date).days + 1
        if len(tools.get_weather(inp.region, inp.start_date, span)) < span:
            notes.append("Part of the plan falls outside the mock forecast window; those days are assumed dry.")

    finished = _finished(days)
    finish = days[-1].date if finished else None
    cal_days = (finish - inp.start_date).days + 1 if finish else None
    feasible = finished and (inp.deadline_end is None or finish <= inp.deadline_end)

    if not finished:
        notes.append(f"With this crew the harvest would not finish within {MAX_PLAN_DAYS} days.")

    if mode == "both" or (mode == "workforce" and not finished):
        if feasible and required is not None and required < crew:
            notes.append(
                f"You have slack: {required} workers would be enough to meet the deadline."
            )
        if not feasible:
            options.extend(_alternatives(inp, crew, required))

    result = PlanResult(
        mode=mode,
        crop=crop.key,
        crop_display=crop.display,
        method=inp.method,
        area_acres=inp.area_acres,
        hours_per_day=inp.hours_per_day,
        rate=rate,
        worker_days=worker_days,
        start_date=inp.start_date,
        deadline_end=inp.deadline_end,
        crew=crew,
        crew_breakdown=crew_breakdown(crop.key, crew),
        finish_date=finish,
        calendar_days=cal_days,
        workable_days_used=sum(1 for d in days if d.workable and d.workers > 0),
        feasible=feasible,
        required_crew_for_deadline=required,
        deadline_workable_days=_workable_in_window(inp) if inp.deadline_days else None,
        schedule=days,
        options=options,
        notes=notes,
    )
    rain = [d for d in days if not d.workable]
    if rain:
        result.notes.append(
            "Non-working days: " + ", ".join(f"{d.date:%a %d %b} ({d.reason})" for d in rain) + "."
        )
    return result


def _alternatives(inp: PlanInputs, crew: int, required: Optional[int]) -> List[str]:
    """Concrete options when the current resources miss the deadline."""
    cat = load_catalog()
    crop = cat.get_crop(inp.crop)
    opts: List[str] = []
    if required is not None:
        sched = simulate(inp, None if inp.use_roster else crew)
        working = [d.workers for d in sched if d.workable]
        lowest = min(working) if working else crew
        if inp.worker_caps or inp.use_roster:
            if required > lowest:
                opts.append(
                    f"Keep at least {required} workers on every working day (currently as low as {lowest}) "
                    f"to finish by {inp.deadline_end:%a %d %b}."
                )
        elif required > crew:
            n_more = required - crew
            opts.append(f"Hire {n_more} more worker{'' if n_more == 1 else 's'} (crew of {required}) to finish by {inp.deadline_end:%a %d %b}.")
    if inp.hours_per_day < crop.max_hours_per_day:
        longer = replace(inp, hours_per_day=crop.max_hours_per_day)
        d = simulate(longer, None if inp.use_roster else crew)
        if _finished(d):
            ok = inp.deadline_end is None or d[-1].date <= inp.deadline_end
            opts.append(
                f"Work {crop.max_hours_per_day:g} h/day instead of {inp.hours_per_day:g}: finishes {d[-1].date:%a %d %b}"
                + (" (meets the deadline)." if ok else " (still late).")
            )
    if inp.method == "manual" and crop.supports("machine"):
        mech = replace(inp, method="machine")
        d = simulate(mech, None if inp.use_roster else crew)
        if _finished(d):
            ok = inp.deadline_end is None or d[-1].date <= inp.deadline_end
            opts.append(
                f"Switch to machine-assisted harvesting: finishes {d[-1].date:%a %d %b}"
                + (" (meets the deadline)." if ok else " (still late).")
            )
    d = simulate(inp, None if inp.use_roster else crew)
    if _finished(d) and inp.deadline_end is not None:
        extra = (d[-1].date - inp.deadline_end).days
        opts.append(f"Keep the current crew and extend the deadline by {extra} day(s) to {d[-1].date:%a %d %b}.")
    return opts


def explain(result: PlanResult) -> List[str]:
    """Human-readable calculation steps for the 'explain' intent."""
    cat = load_catalog()
    factor = result.hours_per_day / cat.standard_hours
    lines = [
        f"Work rate for {result.crop_display} ({result.method}): {result.rate:g} acres per worker per 8-hour day (sample data).",
        f"Total work: {round(result.area_acres, 2):g} acres / {result.rate:g} = {result.worker_days:.1f} worker-days.",
        f"At {result.hours_per_day:g} h/day each worker does {result.rate * factor:.3f} acres/day "
        f"(rate x {result.hours_per_day:g}/8).",
    ]
    if result.mode in ("deadline", "both") and result.required_crew_for_deadline:
        workable = result.deadline_workable_days or 1
        lines.append(
            f"Deadline window: {result.start_date:%d %b} to {result.deadline_end:%d %b}; "
            f"the smallest crew that finishes in time, after skipping non-working days, is "
            f"{result.required_crew_for_deadline} (simple estimate: {result.worker_days:.1f} / "
            f"({workable} days x {factor:.2f}) rounded up)."
        )
    if result.mode in ("workforce", "both"):
        lines.append(
            f"With {result.crew} workers: {result.crew * result.rate * factor:.2f} acres per working day, "
            f"so {result.workable_days_used} working day(s) are needed"
            + (f", finishing {result.finish_date:%a %d %b}." if result.finish_date else ".")
        )
    lines.append(
        "Crew split uses the crop's support share (carriers/bundlers), with 1 lead per "
        f"{cat.lead_ratio} workers counted inside the crew."
    )
    return lines


def to_jsonable(result: PlanResult) -> dict:
    d = asdict(result)
    d["schedule"] = result.schedule_rows()
    for k in ("start_date", "deadline_end", "finish_date"):
        d[k] = d[k].isoformat() if d[k] else None
    return d
