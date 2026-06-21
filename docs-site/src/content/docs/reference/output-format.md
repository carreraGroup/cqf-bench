---
title: Output Format
description: The JSON report schema and Markdown summary produced by a benchmark run.
---

`execute.py` writes **one results JSON per engine** to the output directory
(default `results/`):

- `results/<engine-name>.json` — the machine-readable results for that engine.

`report.py` then renders one or more of those JSON files into a branded report:

- `results/report.html` — a branded, self-contained HTML report (see [HTML report](#html-report)).
- `results/report.md` — a human-readable Markdown summary.

Run engines together (sequentially, one report) or separately on different
machines and merge their JSONs at the `report.py` step.

## Results JSON (per engine)

`execute.py` writes one file per engine, named `<engine-name>.json`.

### Top-level fields

```jsonc
{
  "engine": "hapi-cqf-ruler-local",
  "adapter": "hapi-cqf-ruler",
  "base_url": "http://localhost:8081",
  "rules_hash": "…",                 // hash of the scenario rules used
  "scale": 100,                       // patient count from the corpus
  "patients": 100,                    // patients actually exercised
  "select": "all",                    // the --select value used
  "seconds": 0.43,                    // wall-clock time for this engine
  "scenarios": [ /* per-scenario result objects */ ]
}
```

If an engine errors, its file instead contains
`{ "engine": "…", "error": "…" }`.

### Capability (CAP) result object

```jsonc
{
  "id": "CAP02-H-P",
  "delivery": "preload",             // delivery mode (e.g. preload | inline)
  "band": "H",                        // selectivity band
  "requests": 100,                    // one request per exercised patient
  "ok": 100,                          // HTTP 2xx responses
  "correct": 100,                     // responses matching the expected answer
  "passed": true,                     // correct == requests and requests > 0
  "latency_ms": {
    "p50": 43.0,
    "p95": 47.0,
    "max": 60.1,
    "mean": 44.9
  },
  "errors": []                        // up to 3 human-readable failure notes
}
```

### Conformance (CONF) result object

```jsonc
{
  "id": "CONF010",
  "type": "conformance",
  "method": "GET",
  "path": "/Library/$evaluate",
  "http_status": 200,
  "conformance": "success",          // success | unsupported | warning | fail
  "passed": true,                     // true when bucket is success or unsupported
  "requests": 1,
  "latency_ms": { "p50": 12.0, "p95": 12.0, "max": 12.0, "mean": 12.0 },
  "errors": []
}
```

### Field notes

| Field | Meaning |
| --- | --- |
| `requests` | Number of requests issued (one per exercised patient for CAP; one for CONF). |
| `ok` | Requests that returned an HTTP 2xx status. |
| `correct` | Requests whose result matched the expected answer for the scenario's band. |
| `passed` | CAP: every request was correct. CONF: classified `success` or `unsupported`. |
| `conformance` | CONF bucket: `success` / `unsupported` / `warning` / `fail`. |
| `latency_ms` | Latency stats (`p50`, `p95`, `max`, `mean`) over the scenario's requests. |
| `errors` | Up to three human-readable failure notes (wrong result or HTTP status). |

## Markdown summary

`report.py` renders `results/report.md` from the per-engine JSON files. It opens
with a run header (scale, the `--select` value, and `rules_hash`) and then
renders the comparison matrices.

### Conformance Matrix

One row per `CONF###` scenario. For each engine: **Result** (`PASS`/`FAIL`),
**Time** (always blank — conformance is untimed), and **Note** (`unsupported` /
`warning`, the endpoint used, and the observed HTTP status).

```markdown
## Conformance Matrix

| Scenario | Intent | <engine> Result | <engine> Time | <engine> Note |
|---|---|---|---|---|
| CONF010 | GET /Library/$evaluate conformance | PASS |  | endpoint: GET /Library/$evaluate; HTTP 200 |
```

### Capability + Performance Matrix

One row per `CAP###` scenario. For each engine: **Result**, **Time** (only on
PASS), and **Note** (failure reason, unsupported/warning/timeout counts, endpoint,
HTTP status).

```markdown
## Capability + Performance Matrix

| Scenario | Intent | <engine> Result | <engine> Time | <engine> Note |
|---|---|---|---|---|
| CAP02-H-P | Filtered count, high band (preload) | PASS | 47.0ms |  |
```

When several engines are selected, each adds its own `Result` / `Time` / `Note`
column group, placing engines side by side.

A row reads `FAIL` with `not executed` when the scenario was skipped for that
engine (missing capability) or excluded by a filter.

## Merging engines

Because `execute.py` writes one JSON per engine, comparison happens at the
`report.py` step — there is no separate comparison-bundle script. Run engines
together (sequentially, in one `execute.py` invocation) or separately on
different machines, then render them into a single report by passing the JSON
files to `report.py`:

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

- a branded header with run provenance (scale, the `--select` value, `rules_hash`);
- per-engine **scorecards** (correct/total, pass %, median p50, max p95);
- a **median-p50-per-engine** latency bar chart;
- a **scenario matrix** — CAP rows show correctness (✓/✗) with p50 latency; CONF
  rows show the conformance bucket (success / unsupported / warning / fail).

Read correctness first, speed second — for CAP, timing is meaningful only where
the scenario is correct.
