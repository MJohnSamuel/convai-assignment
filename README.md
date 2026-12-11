# Harvest Crew Planning Assistant

**Conversational AI (S1-26_AIMLCZG521) · Assignment 1, Phase I · Group 34**

A task-oriented conversational assistant for farm managers. It **estimates the harvest crew size and duration**
from sample work rates, and **revises the plan** when the field area, working hours, worker availability or
weather changes. It carries context across turns, asks for missing or invalid information, applies corrections,
and supports what-if comparisons. All data is synthetic.

```
You: I need to harvest 30 acres of wheat in 5 days
Bot: Harvest plan v1: Wheat, 30 acres (manual, 8 h/day)
     - Crew needed: 48 workers (36 harvesters + 12 carriers/bundlers; 4 act as crew leads)
     - Timeline: start Tue 08 Dec 2026 -> finish Sat 12 Dec 2026 ...
You: actually it's 25 acres
Bot: Updated area: 30 acres -> 25 acres.  Harvest plan v2 ... What changed: crew 48 -> 40
```

## Quick start

```bash
git clone <repo-url> && cd harvest-crew-assistant
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # add GROQ_API_KEY (optional; without it the app runs in rules mode)

streamlit run streamlit_app.py  # web chat UI  -> http://localhost:8501
python -m harvest_assistant.cli # terminal chat (add --nlu rules|llm|hybrid, --session <id>)
pytest                          # 45 tests: unit + 9 end-to-end scenarios
```

**On BITS Prayogshala (Jupyter):** open a terminal and run the same commands. To reach Streamlit, run
`streamlit run streamlit_app.py --server.port 8501 --server.headless true` and open it through the lab's
port/proxy link. If no port is exposed, use the CLI in the terminal for the demo.

**Reproducible demo:** the mock forecast covers 2026-12-01 to 2027-01-31. Set `HARVEST_TODAY=2026-12-07` in `.env`
so dates, rain days and transcripts match the report exactly.

## What it does (Phase I use cases)

| ID | Use case | Shown by |
|---|---|---|
| UC1 | Complete request in one message gives an immediate plan | `tests/scenarios.json` UC1 |
| UC2 | Missing slots asked one at a time; short answers ("20", "12", "workers") read against the last question | UC2 |
| UC3 | Corrections ("Sorry, I meant 18 acres", "make it 10 hours a day") give a new plan version with a diff | UC3 |
| UC4 | Forecast rain, "only 15 workers on day 2", "we lose 5 workers from Saturday" give a re-simulated plan with options | UC4 |
| UC5 | "What if we use a machine?" is evaluated on a copy, applied only after "yes", then explained step by step | UC5 |
| N1-N4 | Negative/edge: negative/zero area, hours over the limit, unknown crop, ambiguous *bigha*, out-of-scope, prompt injection, empty and over-long input, past start date, unsupported method | N1-N4 |

Generate transcripts and the expected-vs-actual table: `python scripts/run_scenarios.py [--nlu hybrid]`
(writes `docs/transcripts/*.md` and `docs/test_results_<mode>.md`).

## Architecture

![architecture](docs/diagrams/architecture.png)

| Layer | Module | Responsibility | Owner |
|---|---|---|---|
| Understanding | `harvest_assistant/nlu/` | `schema.py` typed NLU contract · `rules.py` + `dates.py` regex/lexicon parser · `llm.py` Groq forced tool call with JSON schema · `hybrid.py` LLM first, rules as fallback and gap-filler | Member 1 |
| Dialogue | `harvest_assistant/dialogue/` | `state.py` task state kept outside the model · `manager.py` per-turn policy: slot filling, validation, corrections, availability changes, what-if/confirm, explain · `responses.py` deterministic templates | Member 2 |
| Planning | `harvest_assistant/planner/` + `data/` | `engine.py` day-by-day simulation, deadline solver, alternatives · `catalog.py` crops/rates/units · `tools.py` mock weather + roster | Member 3 |
| Platform | `harvest_assistant/app/`, `cli.py`, `streamlit_app.py`, `config.py`, `scripts/` | SQLite sessions + per-turn metadata, error guard, logging, UIs, scenario runner, evaluation | Member 4 |

Per-turn pipeline: [`docs/diagrams/turn_sequence.png`](docs/diagrams/turn_sequence.png) ·
dialogue states: [`docs/diagrams/dialogue_states.png`](docs/diagrams/dialogue_states.png) (Mermaid sources in the same folder).

**Key design decisions**
* **The LLM understands; code calculates.** The LLM only fills a schema (intent + slots). Crew sizes and dates come
  from a deterministic engine, and replies with numbers come from templates, so numbers cannot be hallucinated.
* **Hybrid NLU (cascade with fallback).** Groq `openai/gpt-oss-20b` (temperature 0, forced `tool_choice`) handles
  free phrasing. The rule parser keeps the app working without a key, network or quota, gives deterministic tests,
  and fills slots the LLM missed.
* **Stateless model, stateful system.** `DialogueState` (slots, expected slot, plan versions, history) is JSON in SQLite,
  so sessions resume across processes (`--session <id>` or "Resume" in the UI).
* **Simulation instead of one formula.** Rain days, per-day caps and roster availability all fall out of one day-by-day loop.

## Configuration (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `GROQ_API_KEY` | (empty) | Groq key (console.groq.com). Empty means rules-only mode |
| `GROQ_MODEL` / `GROQ_FALLBACK_MODEL` | `openai/gpt-oss-20b` / `openai/gpt-oss-120b` | Check with `python scripts/list_groq_models.py`; Groq retires models (Llama 3.3 70B was retired 16 Aug 2026) |
| `NLU_MODE` | `hybrid` if key else `rules` | `rules`, `llm` or `hybrid` |
| `HARVEST_TODAY` | real date | Fixed reference date for reproducible runs |
| `HARVEST_DB_PATH` | `harvest_sessions.db` | SQLite file |

## Evaluation

```bash
python scripts/eval_nlu.py --mode rules --repeats 3
python scripts/eval_nlu.py --mode hybrid --repeats 3      # needs GROQ_API_KEY
```
45 labelled utterances (`data/nlu_eval.jsonl`). Metrics: intent accuracy, slot precision/recall/micro-F1, frame
exact match, latency mean/p50/p95 and tokens per call. Rules baseline (Python 3.13, 3 runs): intent accuracy 0.889,
slot F1 0.959, frame exact match 0.844, mean latency about 0.1 ms. Results are written to `docs/eval/`.

## Repository layout

```
harvest_assistant/   nlu/  dialogue/  planner/  app/  cli.py  config.py
data/                crops.json  weather_forecast.json  worker_roster.csv  nlu_eval.jsonl   (all synthetic)
tests/               test_*.py  scenarios.json
scripts/             run_scenarios.py  eval_nlu.py  list_groq_models.py
docs/                diagrams/  transcripts/  eval/  screenshots/  test_results_*.md
streamlit_app.py     requirements.txt  .env.example  pytest.ini
```

## Limitations (Phase I)

Work rates, forecast and roster are synthetic. The rule parser misses some phrasings (e.g. "twelve and a half
acres", "the 12th", "half the crew"); the LLM mode is meant to cover these. Crew roles are advisory splits, not
separate rates. English only. No authentication (single-user demo). See the report for the full list and the Phase II plan.

## AI assistance

AI assistance was used to help design, write and test this code. See the "AI assistance disclosure" section of
the report. Every member has reviewed, run and can explain the module they own.
