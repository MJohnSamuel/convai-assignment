"""LLM NLU tests with a fake Groq client: no network or API key needed (Member 1)."""
import datetime as dt
import json
from types import SimpleNamespace

from harvest_assistant.nlu.hybrid import HybridNLU
from harvest_assistant.nlu.llm import GroqNLU, TOOL_SCHEMA
from harvest_assistant.nlu.schema import NLUContext

CTX = NLUContext(today=dt.date(2026, 12, 7))


class FakeCompletions:
    def __init__(self, args=None, fail=False):
        self.args, self.fail, self.calls = args, fail, []

    def create(self, **kw):
        self.calls.append(kw)
        if self.fail:
            raise TimeoutError("simulated timeout")
        tc = SimpleNamespace(function=SimpleNamespace(name="extract_harvest_info", arguments=json.dumps(self.args)))
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[tc]))],
                               usage=SimpleNamespace(prompt_tokens=900, completion_tokens=60))


def fake_client(**kw):
    return SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions(**kw)))


def test_tool_call_is_parsed_and_validated():
    args = {"intent": "provide_info", "is_correction": False, "crop": "Rice", "area_value": 20,
            "area_unit": "ha", "workers_available": "12", "deadline_date": "2026-12-15", "method": "robot",
            "availability_changes": [{"day_number": 3, "delta": -4, "onwards": True, "blocked": False}]}
    client = fake_client(args=args)
    r = GroqNLU(client=client, model="m1", fallback_model="").parse("...", CTX)
    assert r.source == "llm"
    assert r.slots.crop == "paddy"                      # alias resolved
    assert r.slots.area_unit == "hectare"
    assert r.slots.workers_available == 12              # cast from string
    assert r.slots.method is None                       # invalid enum dropped
    assert r.slots.deadline_date == dt.date(2026, 12, 15)
    assert r.slots.availability_changes[0].delta == -4
    assert r.prompt_tokens == 900
    call = client.chat.completions.calls[0]
    assert call["temperature"] == 0 and call["tools"] == [TOOL_SCHEMA]
    assert call["tool_choice"]["function"]["name"] == "extract_harvest_info"


def test_hybrid_falls_back_to_rules_on_llm_failure():
    llm = GroqNLU(client=fake_client(fail=True), model="m1", fallback_model="m2")
    nlu = HybridNLU(mode="hybrid", llm=llm)
    r = nlu.parse("30 acres of wheat in 5 days", CTX)
    assert r.source == "rules-fallback" and r.slots.area_value == 30.0 and "timeout" in r.error


def test_hybrid_gap_fills_from_rules():
    llm = GroqNLU(client=fake_client(args={"intent": "provide_info", "is_correction": False, "crop": "wheat"}),
                  model="m1", fallback_model="")
    r = HybridNLU(mode="hybrid", llm=llm).parse("30 acres of wheat in 5 days", CTX)
    assert r.source == "hybrid" and r.slots.area_value == 30.0 and r.slots.deadline_days == 5
