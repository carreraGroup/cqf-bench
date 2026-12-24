---
title: Output Format
description: The JSON report schema and Markdown summary produced by a benchmark run.
---

`execute_synthea.py` writes **one results JSON per engine** to the output directory
(default `results/`):

- `results/<engine-name>.json` — the machine-readable results for that engine.

`report.py` then renders one or more of those JSON files into a branded report:

- `results/report.html` — a branded, self-contained HTML report (see [HTML report](#html-report)).
- `results/report.md` — a human-readable Markdown summary.

Run engines together (sequentially, one report) or separately on different
machines and merge their JSONs at the `report.py` step.

## Results JSON (per engine)

`execute_synthea.py` writes one file per engine, named `<engine-name>.json`.

### Top-level fields

```jsonc
{
  "engine": "hapi-cqf-ruler-local",
  "adapter": "hapi-cqf-ruler",
  "base_url": "http://localhost:8081",
  "pool_sha256": "…",                 // sha256 of the reference pool (provenance)
  "scale": 500,                        // patients exercised (after tiling to --scale)
  "patients": 500,                     // patients actually exercised
  "seconds": 12.3,                     // wall-clock time for this engine
  "scenarios": [ /* per-query result objects */ ]
}
```

### Query result object

Each entry in `scenarios` is one query (`Q01`…`Q09`) evaluated across every
exercised patient:

```jsonc
{
  "id": "Q02",
  "description": "exists Condition gingivitis (SNOMED 66383009)",
  "result_type": "boolean",           // boolean | count
  "requests": 500,                    // one request per exercised patient
  "ok": 500,                          // HTTP 2xx responses
  "correct": 500,                     // responses matching the tally for that patient
  "timed": 500,                       // correct requests that contributed a latency sample
  "passed": true,                     // correct == requests and requests > 0
  "expected_population": 434,         // tally population at this scale (= k · pool_population)
  "engine_population": 434,           // patients the engine reported as qualifying
  "pool_population": 217,             // tally population over the pool (k = 1 base)
  "latency_ms": {
    "p50": 21.0,
    "p95": 25.0,
    "max": 60.1,
    "mean": 22.4
  },
  "errors": []                        // up to 3 human-readable disagreement notes
}
```

An engine that does not offer per-patient `Library/$evaluate` produces a capability
record instead (reusing the conformance bucket the report already understands):

```jsonc
{
  "id": "Q02",
  "conformance": "unsupported",       // surfaced as UNSUPPORTED, not as a wrong answer
  "http_status": 404,
  "status": "UNSUPPORTED",
  "passed": false,                    // never counts toward the engine's correct total
  "description": "exists Condition gingivitis (SNOMED 66383009)"
}
```

A request that gets no response does not end the run. The query's `status` becomes
`TIMEOUT` (or `ERROR` for a refused or dropped connection), and the query stops after three
such requests in a row.

### Field notes

| Field | Meaning |
| --- | --- |
| `requests` | Requests issued — one per exercised patient. |
| `ok` | Requests that returned an HTTP 2xx status. |
| `correct` | Requests whose value matched the tally for that patient. |
| `timed` | Correct requests that contributed a latency sample. |
| `passed` | Every exercised patient's answer agreed with the tally (`correct == requests`). |
| `expected_population` | Qualifying patients per the tally at this scale — `k · pool_population` (composability). |
| `engine_population` | Qualifying patients per the engine's own answers. |
| `pool_population` | Qualifying patients per the tally over the base pool (`k = 1`). |
| `latency_ms` | Latency stats (`p50`, `p95`, `max`, `mean`) over the timed (correct) requests. |
| `errors` | Up to three human-readable disagreement notes (`<id>: got X want Y`, or `<id>: HTTP nnn`). |

The other execute scripts write results JSON in the same envelope, rendered through
the same `report.py`: `execute_fixtures.py` emits `Q10`–`Q19` rows (published
expected vs. reported population counts) to `results/<engine-name>-fixtures.json`,
and `execute_conf.py` emits `CONF###` conformance rows (with `conformance` and
`http_status`). See the
[Scenario Catalog](/cqf-bench/reference/scenario-catalog/).

## Markdown summary

`report.py` renders `results/report.md` from the per-engine JSON files. It opens
with a run header (scale and provenance) and a per-engine scorecard, then renders
the scenario matrix.

### Scenario matrix

One row per query. For each engine: a **result** cell showing ✅/❌ with the p50
latency on a pass, or the capability bucket (`unsupported` / `warning`) when the
engine can't evaluate per patient. `population`/latency columns come straight from
the JSON above.

```markdown
| Scenario | hapi-cqf-ruler-local |
|---|---|
| Q02 | ✅ 21.0ms |
| Q06 | ❌ — |
```

Fixture, CONF and measure-mode files get their own column, such as `engine (CONF)`. If files
differ in scale, mode or pool, the report says they are not directly comparable.

When several engines are selected, each adds its own result column, placing engines
side by side.

## Merging engines

Because `execute_synthea.py` writes one JSON per engine, comparison happens at the
`report.py` step — there is no separate comparison-bundle script. Run engines
together (sequentially, in one `execute_synthea.py` invocation) or separately on
different machines, then render them into a single report by passing the JSON files
to `report.py`:

```bash
python scripts/report.py \
  results/mercury-local.json \
  results/hapi-cqf-ruler-local.json \
  --out results/report
```

That writes `results/report.html` and `results/report.md`, each comparing the
engines side by side. With no file arguments, `report.py` renders every
`results/*.json` (skipping `report.json`).

## HTML report

`report.html` is a single, **self-contained** HTML document — no external CSS,
JavaScript, fonts, or image requests (the logo is embedded). Open it in a
browser, attach it to a PR, email it, or drop it on any static host.

It is generated from the same per-engine results JSON as the Markdown summary, so
its numbers always agree with `report.md`. The report contains:

- a branded header with run provenance (scale, selection, provenance hash);
- per-engine **scorecards** (correct/total, pass %, median p50, max p95);
- a **median-p50-per-engine** latency bar chart;
- a **scenario matrix** — query rows show correctness (✓/✗) with p50 latency;
  capability-probe rows show the bucket (unsupported / warning).

Read correctness first, speed second — timing is meaningful only where the query is
correct against the tally.
