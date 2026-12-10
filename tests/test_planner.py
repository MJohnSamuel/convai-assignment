"""Planning engine tests (Member 3)."""
import datetime as dt

import pytest

from harvest_assistant.planner.catalog import AmbiguousUnitError, CatalogError, load_catalog
from harvest_assistant.planner.engine import PlanInputs, PlanningError, compute_plan, crew_breakdown, explain
from harvest_assistant.planner import tools

START = dt.date(2026, 12, 8)


def test_deadline_mode_crew_size():
    # 30 acres / 0.125 = 240 worker-days; 5 days -> 48 workers
    p = compute_plan(PlanInputs("wheat", 30, START, deadline_days=5))
    assert p.mode == "deadline"
    assert p.crew == 48
    assert p.finish_date == dt.date(2026, 12, 12)
    assert p.feasible


def test_workforce_mode_duration_and_hours_factor():
    # 15 acres maize, 0.15/day/worker, 10 workers -> 1.5 acres/day -> 10 days
    p = compute_plan(PlanInputs("maize", 15, START, workers_available=10))
    assert p.calendar_days == 10
    # 10 h/day -> 1.875 acres/day -> 8 days
    p2 = compute_plan(PlanInputs("maize", 15, START, workers_available=10, hours_per_day=10))
    assert p2.calendar_days == 8


def test_rain_days_from_mock_forecast_are_skipped():
    p = compute_plan(PlanInputs("wheat", 10, START, workers_available=10, region="ludhiana"))
    idle = {d.date for d in p.schedule if not d.workable}
    assert dt.date(2026, 12, 10) in idle and dt.date(2026, 12, 11) in idle


def test_worker_override_and_alternatives_when_deadline_missed():
    caps = {START + dt.timedelta(days=i): 5 for i in range(2, 60)}
    p = compute_plan(PlanInputs("wheat", 20, START, workers_available=20, deadline_days=8, worker_caps=caps))
    assert not p.feasible
    assert any("extend the deadline" in o for o in p.options)
    assert p.required_crew_for_deadline == 20


def test_unit_conversion_and_ambiguous_unit():
    cat = load_catalog()
    assert cat.to_acres(10, "hectares") == pytest.approx(24.7105)
    assert cat.to_acres(40, "guntha") == pytest.approx(1.0)
    with pytest.raises(AmbiguousUnitError):
        cat.to_acres(5, "bigha")


def test_invalid_inputs_raise():
    with pytest.raises(PlanningError):
        compute_plan(PlanInputs("wheat", -1, START, deadline_days=3))
    with pytest.raises(CatalogError):
        compute_plan(PlanInputs("cotton", 5, START, method="machine", deadline_days=3))
    with pytest.raises(PlanningError):  # every day blocked
        blocked = {START + dt.timedelta(days=i): "holiday" for i in range(3)}
        compute_plan(PlanInputs("wheat", 5, START, deadline_days=3, blocked_dates=blocked))


def test_roster_availability_varies_by_weekday():
    counts = tools.roster_availability(START, 7)
    assert len(counts) == 7 and all(0 < c <= tools.roster_size() for c in counts.values())
    p = compute_plan(PlanInputs("paddy", 5, START, use_roster=True))
    assert p.finish_date is not None


def test_crew_breakdown_and_explanation():
    b = crew_breakdown("potato", 10)
    assert b == {"harvesters": 6, "support": 4, "leads_included": 1}
    lines = explain(compute_plan(PlanInputs("wheat", 30, START, deadline_days=5)))
    assert any("240.0 worker-days" in l for l in lines)
