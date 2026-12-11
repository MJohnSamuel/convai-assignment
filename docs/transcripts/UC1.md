# UC1: Complete request in a single message

*Goal:* User states crop, area and deadline at once; the assistant returns a crew-size plan straight away.

*Run:* 2026-12-07 01:25 · NLU mode `rules` · reference date 2026-12-07 · result **PASS**

**Turn 1: User:** I need to harvest 30 acres of wheat in 5 days

**Assistant:**

Noted crop: Wheat. Noted area: 30 acres. Noted deadline: 5 days.

**Harvest plan v1: Wheat, 30 acres (manual, 8 h/day)**

- **Crew needed:** 48 workers (36 harvesters/pickers + 12 carriers/bundlers; 4 of them act as crew leads)
- **Timeline:** start Tue 08 Dec 2026 -> finish **Sat 12 Dec 2026** (5 calendar days, 5 working days)
- **Workload:** 240.0 worker-days at 0.125 acres per worker per 8-hour day
- **Deadline:** Sat 12 Dec 2026: on track

**Notes:**
- Start date assumed to be tomorrow (Tue 08 Dec). Say 'start on <date>' to change it.
- Assumed manual harvesting. Ask 'what if we use a machine?' to compare.
- Assumed 8 working hours per day.

| Date | Status | Workers | Acres done | Acres left |
|---|---|---|---|---|
| Tue 08 Dec | work | 48 | 6 | 24 |
| Wed 09 Dec | work | 48 | 6 | 18 |
| Thu 10 Dec | work | 48 | 6 | 12 |
| Fri 11 Dec | work | 48 | 6 | 6 |
| Sat 12 Dec | work | 48 | 6 | 0 |

You can correct any value, report rain or worker changes, ask *what if...*, or say *explain*.

<sub>intent=`provide_info` · nlu=`rules` · events=`plan_v1` · 14.1 ms · check: PASS</sub>

---
