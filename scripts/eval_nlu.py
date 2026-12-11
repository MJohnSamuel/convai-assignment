"""Evaluate an NLU backend on the labelled set data/nlu_eval.jsonl.

    python scripts/eval_nlu.py --mode rules
    python scripts/eval_nlu.py --mode llm --repeats 3      # needs GROQ_API_KEY
    python scripts/eval_nlu.py --mode hybrid --repeats 3

Metrics, chosen because the planner can only be as right as the extracted slots:
  * intent accuracy                    : routes the turn correctly
  * slot precision / recall / micro-F1 : over (slot, value) pairs, exact match
  * frame exact-match rate             : intent AND every slot correct (strictest)
  * latency mean / p50 / p95 (ms) and mean tokens per call (LLM cost proxy)
With --repeats N the whole set runs N times; we report mean and std of each
metric, because LLM outputs and network latency vary between runs.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import statistics as stats
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from harvest_assistant import config  # noqa: E402
from harvest_assistant.nlu.hybrid import HybridNLU  # noqa: E402
from harvest_assistant.nlu.schema import NLUContext  # noqa: E402

TODAY = dt.date(2026, 12, 7)
START = dt.date(2026, 12, 8)
SLOT_KEYS = ("crop", "area_value", "area_unit", "method", "hours_per_day", "deadline_days", "deadline_date",
             "start_date", "workers_available", "use_roster", "region", "ambiguous_number")


def canon_changes(changes) -> list:
    out = []
    for c in changes:
        loc = c.date.isoformat() if c.date else (f"day{c.day_number}" if c.day_number else "start")
        if c.blocked:
            out.append(f"blocked@{loc}")
        elif c.workers is not None:
            out.append(f"workers={c.workers}@{loc}{'+' if c.onwards else ''}")
        elif c.delta is not None:
            out.append(f"delta={c.delta}@{loc}{'+' if c.onwards else ''}")
    return sorted(out)


def predicted_pairs(res) -> set:
    s = res.slots
    pairs = set()
    for k in SLOT_KEYS:
        v = getattr(s, k)
        if v in (None, False):
            continue
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        pairs.add((k, str(v)))
    for a in canon_changes(s.availability_changes):
        pairs.add(("availability", a))
    return pairs


def gold_pairs(slots: dict) -> set:
    pairs = set()
    for k, v in slots.items():
        if k == "availability":
            pairs |= {("availability", a) for a in v}
        else:
            if isinstance(v, float) and v.is_integer():
                v = int(v)
            pairs.add((k, str(v)))
    return pairs


def run_once(nlu, rows, sleep_s=0.0):
    tp = fp = fn = intent_ok = exact = 0
    lat, toks, errors, details = [], [], 0, []
    for row in rows:
        if sleep_s:
            time.sleep(sleep_s)
        ctx = NLUContext(today=TODAY, start_date=START, **row.get("context", {}))
        t0 = time.perf_counter()
        res = nlu.parse(row["text"], ctx)
        lat.append((time.perf_counter() - t0) * 1000)
        toks.append(res.prompt_tokens + res.completion_tokens)
        errors += res.source == "rules-fallback"
        p, g = predicted_pairs(res), gold_pairs(row["slots"])
        tp += len(p & g); fp += len(p - g); fn += len(g - p)
        ok_i = res.intent == row["intent"]
        intent_ok += ok_i
        exact += ok_i and p == g
        details.append({"id": row["id"], "text": row["text"], "gold_intent": row["intent"], "pred_intent": res.intent,
                        "missing": sorted(map(list, g - p)), "extra": sorted(map(list, p - g)), "source": res.source})
    prec = tp / (tp + fp) if tp + fp else 1.0
    rec = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    lat_sorted = sorted(lat)
    return {
        "intent_accuracy": intent_ok / len(rows), "slot_precision": prec, "slot_recall": rec, "slot_f1": f1,
        "frame_exact_match": exact / len(rows), "latency_mean_ms": stats.mean(lat),
        "latency_p50_ms": lat_sorted[len(lat) // 2], "latency_p95_ms": lat_sorted[int(len(lat) * 0.95) - 1],
        "mean_tokens": stats.mean(toks), "fallbacks": errors,
    }, details


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="rules", choices=["rules", "llm", "hybrid"])
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--sleep", type=float, default=0.0, help="seconds to pause before each call (use ~11 on the Groq free tier)")
    args = ap.parse_args()
    rows = [json.loads(l) for l in (config.DATA_DIR / "nlu_eval.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    nlu = HybridNLU(mode=args.mode)
    if args.mode != "rules" and nlu.llm is None:
        print("GROQ_API_KEY not set or groq not installed; cannot evaluate LLM modes.")
        return 1
    runs, details = [], None
    for i in range(args.repeats):
        m, details = run_once(nlu, rows, args.sleep)
        runs.append(m)
        print(f"run {i + 1}: " + ", ".join(f"{k}={v:.3f}" for k, v in m.items()))
    agg = {k: {"mean": stats.mean(r[k] for r in runs),
               "std": stats.pstdev(r[k] for r in runs) if len(runs) > 1 else 0.0} for k in runs[0]}
    out_dir = config.ROOT_DIR / "docs" / "eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {"mode": args.mode, "model": config.GROQ_MODEL if nlu.llm else None, "repeats": args.repeats,
            "n_utterances": len(rows), "python": platform.python_version(), "temperature": 0,
            "run_at": dt.datetime.now().isoformat(timespec="seconds")}
    (out_dir / f"nlu_eval_{args.mode}.json").write_text(
        json.dumps({"meta": meta, "aggregate": agg, "runs": runs, "errors_last_run":
                    [d for d in details if d["missing"] or d["extra"] or d["gold_intent"] != d["pred_intent"]]},
                   indent=1), encoding="utf-8")
    lines = [f"# NLU evaluation: {args.mode}", "", "```", json.dumps(meta, indent=1), "```", "",
             "| Metric | Mean | Std |", "|---|---|---|"]
    lines += [f"| {k} | {v['mean']:.3f} | {v['std']:.3f} |" for k, v in agg.items()]
    lines += ["", "## Errors (last run)", "", "| id | text | gold intent | predicted | missing slots | extra slots |",
              "|---|---|---|---|---|---|"]
    for d in details:
        if d["missing"] or d["extra"] or d["gold_intent"] != d["pred_intent"]:
            lines.append(f"| {d['id']} | {d['text']} | {d['gold_intent']} | {d['pred_intent']} | "
                         f"{', '.join('='.join(x) for x in d['missing'])} | {', '.join('='.join(x) for x in d['extra'])} |")
    (out_dir / f"nlu_eval_{args.mode}.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved docs/eval/nlu_eval_{args.mode}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
