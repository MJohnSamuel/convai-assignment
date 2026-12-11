"""Persistence and facade tests (Member 4)."""
from harvest_assistant.app.assistant import HarvestAssistant
from harvest_assistant.app.store import SessionStore


def test_session_persists_across_assistant_instances(tmp_path):
    db = tmp_path / "s.db"
    bot = HarvestAssistant(store=SessionStore(db), nlu_mode="rules")
    sid = bot.start().session_id
    bot.handle(sid, "I need to plan the wheat harvest")
    bot.store.close()
    bot2 = HarvestAssistant(store=SessionStore(db), nlu_mode="rules")   # new process / new UI
    r = bot2.handle(sid, "30 acres in 5 days")                          # context carried from saved state
    assert r.state.last_plan["crew"] == 48
    turns = bot2.store.turns(sid)
    assert [t["turn_no"] for t in turns] == [1, 2]
    assert turns[1]["intent"] == "provide_info" and turns[1]["total_latency_ms"] > 0


def test_unhandled_exception_returns_polite_reply(monkeypatch):
    bot = HarvestAssistant(store=SessionStore(":memory:"), nlu_mode="rules")
    sid = bot.start().session_id
    monkeypatch.setattr(bot.manager, "handle", lambda *a, **k: 1 / 0)
    r = bot.handle(sid, "30 acres of wheat in 5 days")
    assert "something went wrong" in r.text
    assert bot.store.turns(sid)[0]["error"].startswith("ZeroDivisionError")
