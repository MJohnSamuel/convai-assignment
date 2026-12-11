"""End-to-end scripted conversations: 5 use cases + 4 negative/edge scenarios (Member 4).

Each scenario in tests/scenarios.json is one test; every turn is checked for
expected events, reply text and dialogue-state values.
"""
import pytest

from harvest_assistant.app.scenarios import load_scenarios, run_scenario

DATA = load_scenarios()


@pytest.mark.parametrize("sc", DATA["scenarios"], ids=[s["id"] for s in DATA["scenarios"]])
def test_scenario(sc):
    results = run_scenario(sc, nlu_mode="rules", today=DATA["today"])
    failures = [f"turn {i + 1} {r.user!r}: {f}" for i, r in enumerate(results) for f in r.failures]
    assert not failures, "\n".join(failures)
