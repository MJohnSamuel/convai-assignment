# UC3: User corrections are applied and the plan is revised

*Goal:* Changing area and working hours triggers a recalculation with a visible diff and a new plan version.

*Run:* 2026-12-07 01:25 · NLU mode `rules` · reference date 2026-12-07 · result **PASS**

**Turn 1: User:** We have 10 workers for 15 acres of maize

**Assistant:**

Noted crop: Maize. Noted area: 15 acres. Noted available workers: 10.

**Harvest plan v1: Maize, 15 acres (manual, 8 h/day)**

- **Crew:** 10 workers (8 harvesters/pickers + 2 carriers/bundlers; 1 of them acts as crew lead)
- **Timeline:** start Tue 08 Dec 2026 -> finish **Thu 17 Dec 2026** (10 calendar days, 10 working days)
- **Workload:** 100.0 worker-days at 0.15 acres per worker per 8-hour day

**Notes:**
- Start date assumed to be tomorrow (Tue 08 Dec). Say 'start on <date>' to change it.
- Assumed manual harvesting. Ask 'what if we use a machine?' to compare.
- Assumed 8 working hours per day.

| Date | Status | Workers | Acres done | Acres left |
|---|---|---|---|---|
| Tue 08 Dec | work | 10 | 1.5 | 13.5 |
| Wed 09 Dec | work | 10 | 1.5 | 12 |
| Thu 10 Dec | work | 10 | 1.5 | 10.5 |
| Fri 11 Dec | work | 10 | 1.5 | 9 |
| Sat 12 Dec | work | 10 | 1.5 | 7.5 |
| Sun 13 Dec | work | 10 | 1.5 | 6 |
| Mon 14 Dec | work | 10 | 1.5 | 4.5 |
| Tue 15 Dec | work | 10 | 1.5 | 3 |
| Wed 16 Dec | work | 10 | 1.5 | 1.5 |
| Thu 17 Dec | work | 10 | 1.5 | 0 |

You can correct any value, report rain or worker changes, ask *what if...*, or say *explain*.

<sub>intent=`provide_info` · nlu=`rules` · events=`plan_v1` · 0.5 ms · check: PASS</sub>

---

**Turn 2: User:** Sorry, I meant 18 acres

**Assistant:**

Updated area: 15 acres -> 18 acres.

**Harvest plan v2: Maize, 18 acres (manual, 8 h/day)**

- **Crew:** 10 workers (8 harvesters/pickers + 2 carriers/bundlers; 1 of them acts as crew lead)
- **Timeline:** start Tue 08 Dec 2026 -> finish **Sat 19 Dec 2026** (12 calendar days, 12 working days)
- **Workload:** 120.0 worker-days at 0.15 acres per worker per 8-hour day

**What changed:** finish 2026-12-17 -> 2026-12-19; area 15 acres -> 18 acres

| Date | Status | Workers | Acres done | Acres left |
|---|---|---|---|---|
| Tue 08 Dec | work | 10 | 1.5 | 16.5 |
| Wed 09 Dec | work | 10 | 1.5 | 15 |
| Thu 10 Dec | work | 10 | 1.5 | 13.5 |
| Fri 11 Dec | work | 10 | 1.5 | 12 |
| Sat 12 Dec | work | 10 | 1.5 | 10.5 |
| Sun 13 Dec | work | 10 | 1.5 | 9 |
| Mon 14 Dec | work | 10 | 1.5 | 7.5 |
| Tue 15 Dec | work | 10 | 1.5 | 6 |
| Wed 16 Dec | work | 10 | 1.5 | 4.5 |
| Thu 17 Dec | work | 10 | 1.5 | 3 |
| Fri 18 Dec | work | 10 | 1.5 | 1.5 |
| Sat 19 Dec | work | 10 | 1.5 | 0 |

You can correct any value, report rain or worker changes, ask *what if...*, or say *explain*.

<sub>intent=`correction` · nlu=`rules` · events=`plan_v2` · 0.4 ms · check: PASS</sub>

---

**Turn 3: User:** make it 10 hours a day

**Assistant:**

Updated working hours: 8 h/day -> 10 h/day.

**Harvest plan v3: Maize, 18 acres (manual, 10 h/day)**

- **Crew:** 10 workers (8 harvesters/pickers + 2 carriers/bundlers; 1 of them acts as crew lead)
- **Timeline:** start Tue 08 Dec 2026 -> finish **Thu 17 Dec 2026** (10 calendar days, 10 working days)
- **Workload:** 120.0 worker-days at 0.15 acres per worker per 8-hour day

**What changed:** finish 2026-12-19 -> 2026-12-17; hours/day 8 -> 10

| Date | Status | Workers | Acres done | Acres left |
|---|---|---|---|---|
| Tue 08 Dec | work | 10 | 1.88 | 16.12 |
| Wed 09 Dec | work | 10 | 1.88 | 14.25 |
| Thu 10 Dec | work | 10 | 1.88 | 12.38 |
| Fri 11 Dec | work | 10 | 1.88 | 10.5 |
| Sat 12 Dec | work | 10 | 1.88 | 8.62 |
| Sun 13 Dec | work | 10 | 1.88 | 6.75 |
| Mon 14 Dec | work | 10 | 1.88 | 4.88 |
| Tue 15 Dec | work | 10 | 1.88 | 3 |
| Wed 16 Dec | work | 10 | 1.88 | 1.12 |
| Thu 17 Dec | work | 10 | 1.12 | 0 |

You can correct any value, report rain or worker changes, ask *what if...*, or say *explain*.

<sub>intent=`correction` · nlu=`rules` · events=`plan_v3` · 0.4 ms · check: PASS</sub>

---
