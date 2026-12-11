# UC4: Replanning when worker availability and weather change

*Goal:* Forecast rain days, a per-day worker cap and a lasting worker loss are applied to the day-by-day simulation; the assistant offers concrete options when the deadline is missed.

*Run:* 2026-12-07 01:25 · NLU mode `rules` · reference date 2026-12-07 · result **PASS**

**Turn 1: User:** Plan 40 acres of wheat in Ludhiana with 25 workers, we must finish within 15 days

**Assistant:**

Noted crop: Wheat. Noted area: 40 acres. Noted deadline: 15 days. Noted available workers: 25. Noted region: Ludhiana (mock forecast applied).

**Harvest plan v1: Wheat, 40 acres (manual, 8 h/day)**

- **Crew:** 25 workers (19 harvesters/pickers + 6 carriers/bundlers; 3 of them act as crew leads)
- **Timeline:** start Tue 08 Dec 2026 -> finish **Tue 22 Dec 2026** (15 calendar days, 13 working days)
- **Workload:** 320.0 worker-days at 0.125 acres per worker per 8-hour day
- **Deadline:** Tue 22 Dec 2026: on track

**Notes:**
- Non-working days: Thu 10 Dec (rain 25.1 mm (forecast)), Fri 11 Dec (rain 9.9 mm (forecast)).
- Start date assumed to be tomorrow (Tue 08 Dec). Say 'start on <date>' to change it.
- Assumed manual harvesting. Ask 'what if we use a machine?' to compare.
- Assumed 8 working hours per day.

| Date | Status | Workers | Acres done | Acres left |
|---|---|---|---|---|
| Tue 08 Dec | work | 25 | 3.12 | 36.88 |
| Wed 09 Dec | work | 25 | 3.12 | 33.75 |
| Thu 10 Dec | rain 25.1 mm (forecast) | 0 | 0 | 33.75 |
| Fri 11 Dec | rain 9.9 mm (forecast) | 0 | 0 | 33.75 |
| Sat 12 Dec | work | 25 | 3.12 | 30.62 |
| Sun 13 Dec | work | 25 | 3.12 | 27.5 |
| Mon 14 Dec | work | 25 | 3.12 | 24.38 |
| Tue 15 Dec | work | 25 | 3.12 | 21.25 |
| Wed 16 Dec | work | 25 | 3.12 | 18.12 |
| Thu 17 Dec | work | 25 | 3.12 | 15 |
| Fri 18 Dec | work | 25 | 3.12 | 11.88 |
| Sat 19 Dec | work | 25 | 3.12 | 8.75 |
| Sun 20 Dec | work | 25 | 3.12 | 5.62 |
| Mon 21 Dec | work | 25 | 3.12 | 2.5 |
| ... | 1 more day(s) | | | |

You can correct any value, report rain or worker changes, ask *what if...*, or say *explain*.

<sub>intent=`provide_info` · nlu=`rules` · events=`plan_v1` · 0.8 ms · check: PASS</sub>

---

**Turn 2: User:** only 15 workers on day 2

**Assistant:**

Availability updated: 15 workers on Wed 09 Dec.

**Harvest plan v2: Wheat, 40 acres (manual, 8 h/day)**

- **Crew:** 25 workers (19 harvesters/pickers + 6 carriers/bundlers; 3 of them act as crew leads)
- **Timeline:** start Tue 08 Dec 2026 -> finish **Wed 23 Dec 2026** (16 calendar days, 14 working days)
- **Workload:** 320.0 worker-days at 0.125 acres per worker per 8-hour day
- **Deadline:** Tue 22 Dec 2026: **missed** by 1 day(s)
- **Workers needed on each working day to meet the deadline:** 25

**Options:**
1. Keep at least 25 workers on every working day (currently as low as 15) to finish by Tue 22 Dec.
2. Work 10 h/day instead of 8: finishes Sun 20 Dec (meets the deadline).
3. Switch to machine-assisted harvesting: finishes Sat 12 Dec (meets the deadline).
4. Keep the current crew and extend the deadline by 1 day(s) to Wed 23 Dec.

**What changed:** finish 2026-12-22 -> 2026-12-23; deadline now missed

**Notes:**
- Non-working days: Thu 10 Dec (rain 25.1 mm (forecast)), Fri 11 Dec (rain 9.9 mm (forecast)).

| Date | Status | Workers | Acres done | Acres left |
|---|---|---|---|---|
| Tue 08 Dec | work | 25 | 3.12 | 36.88 |
| Wed 09 Dec | work | 15 | 1.88 | 35 |
| Thu 10 Dec | rain 25.1 mm (forecast) | 0 | 0 | 35 |
| Fri 11 Dec | rain 9.9 mm (forecast) | 0 | 0 | 35 |
| Sat 12 Dec | work | 25 | 3.12 | 31.88 |
| Sun 13 Dec | work | 25 | 3.12 | 28.75 |
| Mon 14 Dec | work | 25 | 3.12 | 25.62 |
| Tue 15 Dec | work | 25 | 3.12 | 22.5 |
| Wed 16 Dec | work | 25 | 3.12 | 19.38 |
| Thu 17 Dec | work | 25 | 3.12 | 16.25 |
| Fri 18 Dec | work | 25 | 3.12 | 13.12 |
| Sat 19 Dec | work | 25 | 3.12 | 10 |
| Sun 20 Dec | work | 25 | 3.12 | 6.88 |
| Mon 21 Dec | work | 25 | 3.12 | 3.75 |
| ... | 2 more day(s) | | | |

You can correct any value, report rain or worker changes, ask *what if...*, or say *explain*.

<sub>intent=`availability_change` · nlu=`rules` · events=`plan_v2` · 1.5 ms · check: PASS</sub>

---

**Turn 3: User:** we lose 5 workers from Saturday

**Assistant:**

Availability updated: -5 workers from Sat 12 Dec onwards.

**Harvest plan v3: Wheat, 40 acres (manual, 8 h/day)**

- **Crew:** 25 workers (19 harvesters/pickers + 6 carriers/bundlers; 3 of them act as crew leads)
- **Timeline:** start Tue 08 Dec 2026 -> finish **Sat 26 Dec 2026** (19 calendar days, 16 working days)
- **Workload:** 320.0 worker-days at 0.125 acres per worker per 8-hour day
- **Deadline:** Tue 22 Dec 2026: **missed** by 4 day(s)
- **Workers needed on each working day to meet the deadline:** 25

**Options:**
1. Keep at least 25 workers on every working day (currently as low as 15) to finish by Tue 22 Dec.
2. Work 10 h/day instead of 8: finishes Tue 22 Dec (meets the deadline).
3. Switch to machine-assisted harvesting: finishes Sat 12 Dec (meets the deadline).
4. Keep the current crew and extend the deadline by 4 day(s) to Sat 26 Dec.

**What changed:** finish 2026-12-23 -> 2026-12-26

**Notes:**
- Non-working days: Thu 10 Dec (rain 25.1 mm (forecast)), Fri 11 Dec (rain 9.9 mm (forecast)), Thu 24 Dec (rain 24.5 mm (forecast)).

| Date | Status | Workers | Acres done | Acres left |
|---|---|---|---|---|
| Tue 08 Dec | work | 25 | 3.12 | 36.88 |
| Wed 09 Dec | work | 15 | 1.88 | 35 |
| Thu 10 Dec | rain 25.1 mm (forecast) | 0 | 0 | 35 |
| Fri 11 Dec | rain 9.9 mm (forecast) | 0 | 0 | 35 |
| Sat 12 Dec | work | 20 | 2.5 | 32.5 |
| Sun 13 Dec | work | 20 | 2.5 | 30 |
| Mon 14 Dec | work | 20 | 2.5 | 27.5 |
| Tue 15 Dec | work | 20 | 2.5 | 25 |
| Wed 16 Dec | work | 20 | 2.5 | 22.5 |
| Thu 17 Dec | work | 20 | 2.5 | 20 |
| Fri 18 Dec | work | 20 | 2.5 | 17.5 |
| Sat 19 Dec | work | 20 | 2.5 | 15 |
| Sun 20 Dec | work | 20 | 2.5 | 12.5 |
| Mon 21 Dec | work | 20 | 2.5 | 10 |
| ... | 5 more day(s) | | | |

You can correct any value, report rain or worker changes, ask *what if...*, or say *explain*.

<sub>intent=`availability_change` · nlu=`rules` · events=`plan_v3` · 1.7 ms · check: PASS</sub>

---

**Turn 4: User:** it will rain on 14 Dec

**Assistant:**

Marked Mon 14 Dec as a non-working day (rain (reported)).

**Harvest plan v4: Wheat, 40 acres (manual, 8 h/day)**

- **Crew:** 25 workers (19 harvesters/pickers + 6 carriers/bundlers; 3 of them act as crew leads)
- **Timeline:** start Tue 08 Dec 2026 -> finish **Sun 27 Dec 2026** (20 calendar days, 16 working days)
- **Workload:** 320.0 worker-days at 0.125 acres per worker per 8-hour day
- **Deadline:** Tue 22 Dec 2026: **missed** by 5 day(s)
- **Workers needed on each working day to meet the deadline:** 27

**Options:**
1. Keep at least 27 workers on every working day (currently as low as 15) to finish by Tue 22 Dec.
2. Work 10 h/day instead of 8: finishes Wed 23 Dec (still late).
3. Switch to machine-assisted harvesting: finishes Sat 12 Dec (meets the deadline).
4. Keep the current crew and extend the deadline by 5 day(s) to Sun 27 Dec.

**What changed:** finish 2026-12-26 -> 2026-12-27

**Notes:**
- Non-working days: Thu 10 Dec (rain 25.1 mm (forecast)), Fri 11 Dec (rain 9.9 mm (forecast)), Mon 14 Dec (rain (reported)), Thu 24 Dec (rain 24.5 mm (forecast)).

| Date | Status | Workers | Acres done | Acres left |
|---|---|---|---|---|
| Tue 08 Dec | work | 25 | 3.12 | 36.88 |
| Wed 09 Dec | work | 15 | 1.88 | 35 |
| Thu 10 Dec | rain 25.1 mm (forecast) | 0 | 0 | 35 |
| Fri 11 Dec | rain 9.9 mm (forecast) | 0 | 0 | 35 |
| Sat 12 Dec | work | 20 | 2.5 | 32.5 |
| Sun 13 Dec | work | 20 | 2.5 | 30 |
| Mon 14 Dec | rain (reported) | 0 | 0 | 30 |
| Tue 15 Dec | work | 20 | 2.5 | 27.5 |
| Wed 16 Dec | work | 20 | 2.5 | 25 |
| Thu 17 Dec | work | 20 | 2.5 | 22.5 |
| Fri 18 Dec | work | 20 | 2.5 | 20 |
| Sat 19 Dec | work | 20 | 2.5 | 17.5 |
| Sun 20 Dec | work | 20 | 2.5 | 15 |
| Mon 21 Dec | work | 20 | 2.5 | 12.5 |
| ... | 6 more day(s) | | | |

You can correct any value, report rain or worker changes, ask *what if...*, or say *explain*.

<sub>intent=`availability_change` · nlu=`rules` · events=`plan_v4` · 1.8 ms · check: PASS</sub>

---
