"""Run every scripted scenario and write report-ready transcripts and a test-results table.

    python scripts/run_scenarios.py                 # rules NLU (no key needed)
    python scripts/run_scenarios.py --nlu hybrid    # with GROQ_API_KEY set

Outputs:
    docs/transcripts/<ID>.md        one conversation transcript per scenario
    docs/test_results_<nlu>.md      expected vs actual, PASS/FAIL per turn
    docs/test_results_<nlu>.json    machine-readable results
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from harvest_assistant import config  # noqa: E402
from harvest_assistant.app.scenarios import load_scenarios, run_scenario  # noqa: E402

DOCS = config.ROOT_DIR / "docs"


def expected_text(exp: dict) -> str:
    parts = []
    if exp.get("events"):
        parts.append("events: " + ", ".join(exp["events"]))
    if exp.get("reply_contains"):
        parts.append("reply has: " + "; ".join(f"'{s}'" for s in exp["reply_contains"]))
    if exp.get("reply_not_contains"):
        parts.append("reply lacks: " + "; ".join(f"'{s}'" for s in exp["reply_not_contains"]))
    if exp.get("state"):
        parts.append("state: " + ", ".join(f"{k}={v}" for k, v in exp["state"].items()))
    return " | ".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nlu", default="rules", choices=["rules", "llm", "hybrid"])
    ap.add_argument("--only", nargs="*", help="scenario ids to run")
    args = ap.parse_args()

    data = load_scenarios()
    (DOCS / "transcripts").mkdir(parents=True, exist_ok=True)
    rows, all_json, n_pass, n_turns = [], [], 0, 0
    for sc in data["scenarios"]:
        if args.only and sc["id"] not in args.only:
            continue
        results = run_scenario(sc, nlu_mode=args.nlu, today=data["today"])
        ok = all(not r.failures for r in results)
        n_pass += ok
        md = [f"# {sc['id']}: {sc['title']}", "", f"*Goal:* {sc['goal']}", "",
              f"*Run:* {datetime.now():%Y-%m-%d %H:%M} · NLU mode `{args.nlu}` · reference date {data['today']} · "
              f"result **{'PASS' if ok else 'FAIL'}**", ""]
        for i, (turn, r) in enumerate(zip(sc["turns"], results), 1):
            n_turns += 1
            shown_user = "(600+ character message)" if turn["user"] == "LONG_INPUT" else (turn["user"] if turn["user"].strip() else "(blank message)")
            md += [f"**Turn {i}: User:** {shown_user}", "",
                   f"**Assistant:**", "", r.reply, "",
                   f"<sub>intent=`{r.intent}` · nlu=`{r.nlu_source}` · events=`{', '.join(r.events)}` · "
                   f"{r.latency_ms:.1f} ms · check: {'PASS' if not r.failures else 'FAIL: ' + '; '.join(r.failures)}</sub>",
                   "", "---", ""]
            rows.append((sc["id"], i, shown_user, expected_text(turn.get("expect", {})),
                         ", ".join(r.events), "PASS" if not r.failures else "FAIL: " + "; ".join(r.failures)))
            all_json.append({"scenario": sc["id"], "turn": i, "user": turn["user"], "expected": turn.get("expect", {}),
                             "events": r.events, "intent": r.intent, "nlu_source": r.nlu_source,
                             "latency_ms": round(r.latency_ms, 2), "failures": r.failures, "reply": r.reply})
        (DOCS / "transcripts" / f"{sc['id']}.md").write_text("\n".join(md), encoding="utf-8")
        print(f"{sc['id']:4s} {'PASS' if ok else 'FAIL'}  {sc['title']}")

    table = ["# Scenario test results", "",
             f"Run {datetime.now():%Y-%m-%d %H:%M} · NLU `{args.nlu}` · Python {platform.python_version()} · "
             f"{n_pass}/{len(set(r[0] for r in rows))} scenarios passed, {n_turns} turns checked.", "",
             "| Scenario | Turn | User input | Expected | Actual events | Result |", "|---|---|---|---|---|---|"]
    for r in rows:
        table.append("| " + " | ".join(str(x).replace("|", "\\|") for x in r) + " |")
    (DOCS / f"test_results_{args.nlu}.md").write_text("\n".join(table), encoding="utf-8")
    (DOCS / f"test_results_{args.nlu}.json").write_text(json.dumps(all_json, indent=1, default=str), encoding="utf-8")
    print(f"\n{n_pass} scenarios passed. Transcripts in docs/transcripts/, table in docs/test_results_{args.nlu}.md")
    return 0 if n_pass == len(set(r[0] for r in rows)) else 1


if __name__ == "__main__":
    sys.exit(main())
