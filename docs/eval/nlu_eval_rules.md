# NLU evaluation: rules

```
{
 "mode": "rules",
 "model": null,
 "repeats": 3,
 "n_utterances": 45,
 "python": "3.13.18",
 "temperature": 0,
 "run_at": "2026-12-07T01:22:40"
}
```

| Metric | Mean | Std |
|---|---|---|
| intent_accuracy | 0.889 | 0.000 |
| slot_precision | 0.986 | 0.000 |
| slot_recall | 0.934 | 0.000 |
| slot_f1 | 0.959 | 0.000 |
| frame_exact_match | 0.844 | 0.000 |
| latency_mean_ms | 0.205 | 0.141 |
| latency_p50_ms | 0.104 | 0.004 |
| latency_p95_ms | 0.231 | 0.120 |
| mean_tokens | 0.000 | 0.000 |
| fallbacks | 0.000 | 0.000 |

## Errors (last run)

| id | text | gold intent | predicted | missing slots | extra slots |
|---|---|---|---|---|---|
| 8 | the field is roughly twelve and a half acres of mustard | provide_info | provide_info | area_unit=acre, area_value=12.5 |  |
| 11 | we start harvesting cotton on 14 Dec, 10 acres, 20 pickers | provide_info | provide_info | start_date=2026-12-14 |  |
| 23 | Saturday is a festival holiday, nobody will work | availability_change | out_of_scope | availability=blocked@2026-12-12 |  |
| 24 | Rain is forecast for the 12th | availability_change | unclear | availability=blocked@2026-12-12 |  |
| 25 | half the crew won't turn up on Friday | availability_change | unclear |  |  |
| 29 | could we finish sooner if we bring in a reaper? | what_if | provide_info |  |  |
| 41 | what's the price of wheat in the mandi today? | out_of_scope | provide_info |  | crop=wheat |