# UC2: Missing information collected over several turns (context carry-over)

*Goal:* Assistant asks for each missing slot and reads short answers against the question it last asked.

*Run:* 2026-12-07 01:25 · NLU mode `rules` · reference date 2026-12-07 · result **PASS**

**Turn 1: User:** Hi, I want to plan my paddy harvest

**Assistant:**

Noted crop: Paddy (rice).

How big is the field? For example '30 acres' or '12 hectares'.

<sub>intent=`provide_info` · nlu=`rules` · events=`ask:area` · 1.4 ms · check: PASS</sub>

---

**Turn 2: User:** 20

**Assistant:**

Noted area: 20 acres (unit assumed: acres).

Do you have a **deadline** (e.g. 'within 6 days') or a **fixed number of workers** (e.g. '15 workers')? You can also say 'use my roster'.

<sub>intent=`provide_info` · nlu=`rules` · events=`ask:workforce` · 0.8 ms · check: PASS</sub>

---

**Turn 3: User:** 12

**Assistant:**

Is 12 the number of **workers** or the number of **days**?

<sub>intent=`provide_info` · nlu=`rules` · events=`clarify:workers_or_days` · 0.3 ms · check: PASS</sub>

---

**Turn 4: User:** workers

**Assistant:**

Noted available workers: 12.

**Harvest plan v1: Paddy (rice), 20 acres (manual, 8 h/day)**

- **Crew:** 12 workers (8 harvesters/pickers + 4 carriers/bundlers; 1 of them acts as crew lead)
- **Timeline:** start Tue 08 Dec 2026 -> finish **Thu 24 Dec 2026** (17 calendar days, 17 working days)
- **Workload:** 200.0 worker-days at 0.1 acres per worker per 8-hour day

**Notes:**
- Start date assumed to be tomorrow (Tue 08 Dec). Say 'start on <date>' to change it.
- Assumed manual harvesting. Ask 'what if we use a machine?' to compare.
- Assumed 8 working hours per day.

| Date | Status | Workers | Acres done | Acres left |
|---|---|---|---|---|
| Tue 08 Dec | work | 12 | 1.2 | 18.8 |
| Wed 09 Dec | work | 12 | 1.2 | 17.6 |
| Thu 10 Dec | work | 12 | 1.2 | 16.4 |
| Fri 11 Dec | work | 12 | 1.2 | 15.2 |
| Sat 12 Dec | work | 12 | 1.2 | 14 |
| Sun 13 Dec | work | 12 | 1.2 | 12.8 |
| Mon 14 Dec | work | 12 | 1.2 | 11.6 |
| Tue 15 Dec | work | 12 | 1.2 | 10.4 |
| Wed 16 Dec | work | 12 | 1.2 | 9.2 |
| Thu 17 Dec | work | 12 | 1.2 | 8 |
| Fri 18 Dec | work | 12 | 1.2 | 6.8 |
| Sat 19 Dec | work | 12 | 1.2 | 5.6 |
| Sun 20 Dec | work | 12 | 1.2 | 4.4 |
| Mon 21 Dec | work | 12 | 1.2 | 3.2 |
| ... | 3 more day(s) | | | |

You can correct any value, report rain or worker changes, ask *what if...*, or say *explain*.

<sub>intent=`provide_info` · nlu=`rules` · events=`plan_v1` · 0.7 ms · check: PASS</sub>

---
