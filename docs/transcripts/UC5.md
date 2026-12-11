# UC5: What-if comparison, confirmation and explanation

*Goal:* A hypothetical runs without changing the plan, is applied only after 'yes', and the calculation can be explained.

*Run:* 2026-12-07 01:25 · NLU mode `rules` · reference date 2026-12-07 · result **PASS**

**Turn 1: User:** 20 acres of potato, 10 workers, deadline 6 days

**Assistant:**

Noted crop: Potato. Noted area: 20 acres. Noted deadline: 6 days. Noted available workers: 10.

**Harvest plan v1: Potato, 20 acres (manual, 8 h/day)**

- **Crew:** 10 workers (6 harvesters/pickers + 4 carriers/bundlers; 1 of them acts as crew lead)
- **Timeline:** start Tue 08 Dec 2026 -> finish **Thu 24 Dec 2026** (17 calendar days, 17 working days)
- **Workload:** 166.7 worker-days at 0.12 acres per worker per 8-hour day
- **Deadline:** Sun 13 Dec 2026: **missed** by 11 day(s)
- **Workers needed on each working day to meet the deadline:** 28

**Options:**
1. Hire 18 more workers (crew of 28) to finish by Sun 13 Dec.
2. Work 9 h/day instead of 8: finishes Tue 22 Dec (still late).
3. Switch to machine-assisted harvesting: finishes Thu 10 Dec (meets the deadline).
4. Keep the current crew and extend the deadline by 11 day(s) to Thu 24 Dec.

**Notes:**
- Start date assumed to be tomorrow (Tue 08 Dec). Say 'start on <date>' to change it.
- Assumed manual harvesting. Ask 'what if we use a machine?' to compare.
- Assumed 8 working hours per day.

| Date | Status | Workers | Acres done | Acres left |
|---|---|---|---|---|
| Tue 08 Dec | work | 10 | 1.2 | 18.8 |
| Wed 09 Dec | work | 10 | 1.2 | 17.6 |
| Thu 10 Dec | work | 10 | 1.2 | 16.4 |
| Fri 11 Dec | work | 10 | 1.2 | 15.2 |
| Sat 12 Dec | work | 10 | 1.2 | 14 |
| Sun 13 Dec | work | 10 | 1.2 | 12.8 |
| Mon 14 Dec | work | 10 | 1.2 | 11.6 |
| Tue 15 Dec | work | 10 | 1.2 | 10.4 |
| Wed 16 Dec | work | 10 | 1.2 | 9.2 |
| Thu 17 Dec | work | 10 | 1.2 | 8 |
| Fri 18 Dec | work | 10 | 1.2 | 6.8 |
| Sat 19 Dec | work | 10 | 1.2 | 5.6 |
| Sun 20 Dec | work | 10 | 1.2 | 4.4 |
| Mon 21 Dec | work | 10 | 1.2 | 3.2 |
| ... | 3 more day(s) | | | |

You can correct any value, report rain or worker changes, ask *what if...*, or say *explain*.

<sub>intent=`provide_info` · nlu=`rules` · events=`plan_v1` · 0.7 ms · check: PASS</sub>

---

**Turn 2: User:** what if we use a machine?

**Assistant:**

**What-if (not applied yet): method: manual -> machine-assisted**

- Crew: 10 -> **10**
- Finish: 2026-12-24 -> **2026-12-10**
- Deadline Sun 13 Dec: met

Shall I apply this change to your plan? (yes / no)

<sub>intent=`what_if` · nlu=`rules` · events=`what_if` · 0.6 ms · check: PASS</sub>

---

**Turn 3: User:** yes

**Assistant:**

Applied: method: manual -> machine-assisted.

**Harvest plan v2: Potato, 20 acres (machine-assisted, 8 h/day)**

- **Crew:** 10 workers (6 harvesters/pickers + 4 carriers/bundlers; 1 of them acts as crew lead)
- **Timeline:** start Tue 08 Dec 2026 -> finish **Thu 10 Dec 2026** (3 calendar days, 3 working days)
- **Workload:** 28.6 worker-days at 0.7 acres per worker per 8-hour day
- **Deadline:** Sun 13 Dec 2026: on track

**What changed:** finish 2026-12-24 -> 2026-12-10; method manual -> machine-assisted; deadline now met

**Notes:**
- You have slack: 5 workers would be enough to meet the deadline.

| Date | Status | Workers | Acres done | Acres left |
|---|---|---|---|---|
| Tue 08 Dec | work | 10 | 7 | 13 |
| Wed 09 Dec | work | 10 | 7 | 6 |
| Thu 10 Dec | work | 10 | 6 | 0 |

You can correct any value, report rain or worker changes, ask *what if...*, or say *explain*.

<sub>intent=`confirm` · nlu=`rules` · events=`what_if_applied, plan_v2` · 1.0 ms · check: PASS</sub>

---

**Turn 4: User:** how did you calculate that?

**Assistant:**

**How plan v2 was calculated:**

1. Work rate for Potato (machine): 0.7 acres per worker per 8-hour day (sample data).
2. Total work: 20 acres / 0.7 = 28.6 worker-days.
3. At 8 h/day each worker does 0.700 acres/day (rate x 8/8).
4. Deadline window: 08 Dec to 13 Dec; the smallest crew that finishes in time, after skipping non-working days, is 5 (simple estimate: 28.6 / (6 days x 1.00) rounded up).
5. With 10 workers: 7.00 acres per working day, so 3 working day(s) are needed, finishing Thu 10 Dec.
6. Crew split uses the crop's support share (carriers/bundlers), with 1 lead per 12 workers counted inside the crew.

<sub>intent=`explain` · nlu=`rules` · events=`explain` · 0.4 ms · check: PASS</sub>

---
