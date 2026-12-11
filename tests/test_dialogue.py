"""Dialogue manager tests (Member 2)."""
from harvest_assistant.dialogue.manager import DialogueManager
from harvest_assistant.dialogue.state import DialogueState
from harvest_assistant.nlu.hybrid import HybridNLU


def new():
    return DialogueManager(HybridNLU(mode="rules")), DialogueState(session_id="t")


def test_asks_missing_slots_in_order_and_sets_expected_slot():
    dm, st = new()
    out = dm.handle(st, "hello, I grow tomatoes")
    assert st.crop == "tomato" and st.expected_slot == "area" and "ask:area" in out.events
    dm.handle(st, "4 acres")
    assert st.expected_slot == "workforce"


def test_correction_creates_new_version_with_diff():
    dm, st = new()
    dm.handle(st, "30 acres of wheat in 5 days")
    out = dm.handle(st, "actually 25 acres")
    assert st.plan_version == 2 and st.last_plan["crew"] == 40
    assert "crew 48 -> 40" in out.reply
    assert st.revisions[-1]["changes"]


def test_what_if_does_not_change_state_until_confirmed():
    dm, st = new()
    dm.handle(st, "20 acres of potato, 10 workers")
    dm.handle(st, "what if I had 5 more workers?")
    assert st.workers_available == 10 and st.pending_what_if
    dm.handle(st, "no")
    assert st.pending_what_if is None and st.workers_available == 10
    dm.handle(st, "what if I had 5 more workers?")
    dm.handle(st, "yes")
    assert st.workers_available == 15 and st.plan_version == 2


def test_availability_delta_uses_planned_crew_as_baseline():
    dm, st = new()
    dm.handle(st, "30 acres of wheat in 5 days")  # deadline mode, crew 48
    out = dm.handle(st, "we lose 8 workers from day 3")
    assert st.workers_available == 48
    assert st.worker_overrides["2026-12-10"] == 40
    assert "missed" in out.reply


def test_state_round_trip_and_reset():
    dm, st = new()
    dm.handle(st, "30 acres of wheat in 5 days")
    clone = DialogueState.from_dict(st.to_dict())
    assert clone.summary() == st.summary()
    dm.handle(st, "start over")
    assert st.crop is None and st.plan_version == 0 and st.session_id == "t"
