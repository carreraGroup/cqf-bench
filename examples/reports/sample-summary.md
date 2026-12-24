# CQF Bench results

_scale 100 · selection `all` · rules_hash `sample0000illustrative`_

## Scorecard

| Engine | Correct | Pass % | Median p50 | Max p95 | Total |
|---|---:|---:|---:|---:|---:|
| **mercury-local** | 8/9 | 89% | 12ms | 25ms | 4.2s |
| **hapi-cqf-ruler-local** | 7/9 | 78% | 48ms | 99ms | 38.5s |

## Scenarios (correctness · p50 latency)

| Scenario | mercury-local | hapi-cqf-ruler-local |
|---|---|---|
| `CAP01-P` | ✅ 11ms | ✅ 44ms |
| `CAP02-H-P` | ✅ 12ms | ✅ 48ms |
| `CAP04-M-P` | ✅ 18ms | ✅ 70ms |
| `CAP06-P` | ✅ 14ms | ✅ 57ms |
| `CAP10-P` | ✅ 13ms | ✅ 53ms |
| `CAP01-I` | ✅ 16ms | ❌ 66ms |
| `CONF001` | 🟢 ok | 🟢 ok |
| `CONF010` | 🟡 warn | 🟡 warn |
| `CONF020` | ⚪ n/s | ⚪ n/s |
