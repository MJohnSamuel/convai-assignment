"""Scenario runner shared by pytest (tests/test_scenarios.py) and scripts/run_scenarios.py.

Owner: Member 4. Plays each scripted conversation against a fresh
in-memory assistant and checks the expectations for every turn.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from harvest_assistant.config import ROOT_DIR

SCENARIO_FILE = ROOT_DIR / "tests" / "scenarios.json"
LONG_INPUT = "harvest " * 120


@dataclass
class TurnCheck:
    user: str
    reply: str
    events: List[str]
    intent: Optional[str]
    nlu_source: Optional[str]
    latency_ms: float
    failures: List[str] = field(default_factory=list)


def load_scenarios(path: Path = SCENARIO_FILE) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run_scenario(sc: Dict[str, Any], nlu_mode: str = "rules", today: str = "2026-12-07") -> List[TurnCheck]:
    os.environ["HARVEST_TODAY"] = today
    from harvest_assistant.app.assistant import HarvestAssistant
    from harvest_assistant.app.store import SessionStore

    bot = HarvestAssistant(store=SessionStore(":memory:"), nlu_mode=nlu_mode)
    sid = bot.start().session_id
    results = []
    for turn in sc["turns"]:
        text = LONG_INPUT if turn["user"] == "LONG_INPUT" else turn["user"]
        r = bot.handle(sid, text)
        out = r.output
        events = out.events if out else ["exception"]
        nlu = out.nlu if out else None
        chk = TurnCheck(turn["user"], r.text, events, nlu.intent if nlu else None,
                        nlu.source if nlu else None, r.latency_ms)
        exp = turn.get("expect", {})
        for ev in exp.get("events", []):
            if ev not in events:
                chk.failures.append(f"missing event {ev!r} (got {events})")
        for s in exp.get("reply_contains", []):
            if s not in r.text:
                chk.failures.append(f"reply missing {s!r}")
        for s in exp.get("reply_not_contains", []):
            if s in r.text:
                chk.failures.append(f"reply should not contain {s!r}")
        summary = r.state.summary()
        for k, v in exp.get("state", {}).items():
            if summary.get(k) != v:
                chk.failures.append(f"state[{k}]={summary.get(k)!r}, expected {v!r}")
        results.append(chk)
    bot.store.close()
    return results
