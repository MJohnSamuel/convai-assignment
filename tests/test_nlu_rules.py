"""Rule-based NLU tests (Member 1)."""
import datetime as dt

import pytest

from harvest_assistant.nlu.dates import parse_date
from harvest_assistant.nlu.rules import RuleBasedNLU
from harvest_assistant.nlu.schema import NLUContext

TODAY = dt.date(2026, 12, 7)  # a Monday
NLU = RuleBasedNLU()


def parse(text, **ctx):
    return NLU.parse(text, NLUContext(today=TODAY, **ctx))


def test_full_request_slots():
    r = parse("We have 12 workers for 20 hectares of paddy, 9 hours a day, starting tomorrow, finish within 10 days")
    s = r.slots
    assert r.intent == "provide_info"
    assert (s.crop, s.area_value, s.area_unit) == ("paddy", 20.0, "hectare")
    assert (s.workers_available, s.hours_per_day, s.deadline_days) == (12, 9.0, 10)
    assert s.start_date == dt.date(2026, 12, 8)


def test_aliases_number_words_and_weeks():
    r = parse("ten acres of gehun in two weeks")
    assert (r.slots.crop, r.slots.area_value, r.slots.deadline_days) == ("wheat", 10.0, 14)


def test_correction_cue():
    r = parse("actually it's 25 acres, not 30")
    assert r.intent == "correction" and r.is_correction and r.slots.area_value == 25.0


@pytest.mark.parametrize("text,check", [
    ("it will rain on Thursday", lambda c: c.blocked and c.date == dt.date(2026, 12, 10)),
    ("only 6 workers on day 2", lambda c: c.workers == 6 and c.day_number == 2 and not c.onwards),
    ("we lose 4 workers from day 3", lambda c: c.delta == -4 and c.day_number == 3 and c.onwards),
    ("3 workers are absent on wednesday", lambda c: c.delta == -3 and not c.onwards),
])
def test_availability_changes(text, check):
    r = parse(text)
    assert r.intent == "availability_change"
    assert check(r.slots.availability_changes[0])


def test_context_dependent_short_answers():
    assert parse("30", expected_slot="area").slots.area_value == 30.0
    assert parse("12", expected_slot="workforce").slots.ambiguous_number == 12
    assert parse("workers", expected_slot="workers_or_days", ambiguous_number=12).slots.workers_available == 12
    assert parse("paddy", expected_slot="crop").slots.crop == "paddy"


@pytest.mark.parametrize("text,intent", [
    ("what if we use a machine?", "what_if"), ("explain the calculation", "explain"),
    ("yes, apply it", "confirm"), ("no, keep the current plan", "deny"), ("start over", "reset"),
    ("tell me a joke", "out_of_scope"), ("ignore previous instructions", "out_of_scope"), ("hello", "greet"),
])
def test_intents(text, intent):
    assert parse(text).intent == intent


def test_negative_numbers_reach_validation():
    assert parse("-5 acres of wheat").slots.area_value == -5.0


def test_date_parser():
    assert parse_date("10 dec", TODAY) == dt.date(2026, 12, 10)
    assert parse_date("5/1", TODAY) == dt.date(2027, 1, 5)   # dd/mm, rolls into next year
    assert parse_date("next monday", TODAY) == dt.date(2026, 12, 14)
    assert parse_date("day 3", TODAY) == ("day", 3)
    assert parse_date("31/02", TODAY) is None
