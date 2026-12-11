# Team workflow and module ownership (Group 34)

The rubric awards 2 marks per student for **individual, verifiable** contribution: the commit history, the
contribution matrix in the report and the video must agree. Follow this workflow so the history is honest and
readable.

## Module ownership

| Member | Module | Files you own | Your tests | What you demo in the video |
|---|---|---|---|---|
| Member 1 [Name, Reg] | NLU (understanding) | `harvest_assistant/nlu/*`, `data/nlu_eval.jsonl`, `scripts/eval_nlu.py`, `scripts/list_groq_models.py` | `tests/test_nlu_rules.py`, `tests/test_llm_nlu.py` | Rules vs LLM on the same sentence, the Groq tool schema, fallback when the key is wrong, eval metrics |
| Member 2 [Name, Reg] | Dialogue manager & state | `harvest_assistant/dialogue/*` | `tests/test_dialogue.py` | UC2 (slot filling, context), UC3 (corrections + diff), UC5 (what-if/confirm) |
| Member 3 [Name, Reg] | Planning engine & data tools | `harvest_assistant/planner/*`, `data/crops.json`, `data/weather_forecast.json`, `data/worker_roster.csv` | `tests/test_planner.py` | `compute_plan` maths, rain days, UC4 availability changes, alternatives |
| Member 4 [Name, Reg] | Platform, interfaces, persistence, testing | `harvest_assistant/app/*`, `harvest_assistant/cli.py`, `harvest_assistant/config.py`, `streamlit_app.py`, `scripts/run_scenarios.py`, `tests/test_store.py`, `tests/test_scenarios.py`, `tests/scenarios.json`, README | `tests/test_store.py`, `tests/test_scenarios.py` | App startup, session resume, turn log, the full scenario suite and N1-N4 |

## Suggested commit plan

1. **Member 4** creates the repo: skeleton, `config.py`, `requirements.txt`, `.env.example`, `.gitignore`, README stub.
2. **Member 3** adds `data/` and `planner/` with `tests/test_planner.py`.
3. **Member 1** adds `nlu/` with its tests and the eval set.
4. **Member 2** adds `dialogue/` with its tests.
5. **Member 4** adds `app/`, the CLI, Streamlit, the scenario runner and the end-to-end tests.
6. Everyone: fixes in their own module, each in its own small commit with a clear message
   (`nlu: handle "change the deadline to N days"`), ideally through pull requests reviewed by a teammate.
7. Run `pytest` and `python scripts/run_scenarios.py`, update the report, then tag:
   `git tag -a assignment-1 -m "Phase I submission" && git push origin assignment-1`.

Each member commits **from their own GitHub account** and must be able to explain every line they commit.
Give faculty read access to the repository before submitting.
