---
title: Results
description: What a benchmark run produces, how outcomes are scored, and how to read the matrix.
---

Execution and reporting write artifacts to the `results/` directory:

- `results/<engine-name>.json` — `execute_synthea.py` writes one complete,
  machine-readable report per engine.
- `results/<engine-name>-fixtures.json` — `execute_fixtures.py` writes the
  fixture-backed (`Q10`–`Q19`) results per engine, with `"suite": "Q"`.
- `results/report.html` and `results/report.md` — `report.py` renders the
  per-engine JSON files into a branded scorecard (HTML) and a human-readable
  Markdown summary, including a median-p50 latency bar chart and the scenario
  matrix.

For the precise JSON schema and field-by-field reference, see
[Output Format](/cqf-bench/reference/output-format/).

## Provenance

Each per-engine JSON records enough to reproduce and trust it:

- `pool_sha256` — the sha256 of the reference pool the answer key was computed over,
- `scale` and `patients` — the tiled patient count exercised,
- `adapter` and `base_url` — how the engine was reached,
- `seconds` — the wall-clock time for that engine.

A benchmark run is reproducible from `(pool, scale, seed)`: the same three inputs
tile to the same patient ids, and the frozen `answer-key.json` composes to the same
expected counts. Two runs against the same `pool_sha256` are directly comparable.

## How outcomes are scored

### Pool-backed queries (`Q01`–`Q09`)

Query rows use [golden validation](/cqf-bench/concepts/golden-validation/): a correct
HTTP status **and** agreement with the **tally** answer key on **every** exercised
patient.

A query row is `PASS` only when:

- every exercised patient returned an HTTP 2xx status, and
- the engine's value matched the tally for **every** patient (`correct == requests`).

Otherwise the row is `FAIL`, annotated with the first few disagreements
(`<id>: got X want Y`, or `<id>: HTTP nnn`). An engine that does not offer
per-patient `Library/$evaluate` is reported as `UNSUPPORTED` — a capability finding,
not a wrong answer, but it does not count toward the engine's correct total. A query with
requests that got no response is `TIMEOUT` or `ERROR`. **Timing is shown only for PASS rows**, so a fast-but-wrong response
never earns a latency number.

### Fixture-backed queries (`Q10`–`Q19`)

Scored by correctness against a **published** expected count.
`execute_fixtures.py` loads each fixture into a fresh, empty engine state and
evaluates its measure; a row is `PASS` when the returned `MeasureReport` population
count equals the published count, `FAIL` otherwise. Because those counts come from an
independent, separately maintained engine — these fixtures were originally derived
from the [Blaze](https://github.com/samply/blaze) project's evaluate-measure test
suite, with thanks to the Blaze maintainers for making them available — agreement is
external evidence rather than self-consistency. Because setup isolation sits outside
timing, `Q10`–`Q19` rows are correctness-only and latency is not compared across
engines.

### Conformance scenarios

Scored purely by HTTP class against the scenario's `expected_http` policy:

- `PASS` — status in `success` (2xx).
- `UNSUPPORTED` — status in `unsupported` (e.g. 422).
- `WARNING` — status in `warning` (other 4xx).
- `FAIL` — status in `fail`, any unclassified status, 5xx, or timeout.

Conformance rows are never timed.

## Timing metrics

For PASS query rows, the report records latency in milliseconds over the timed
(correct) requests:

| Metric | Meaning |
| --- | --- |
| `p50`, `p95` | Latency percentiles across timed requests. |
| `max` | Slowest timed request. |
| `mean` | Arithmetic mean across timed requests. |

Only correct responses reach the latency samples (correctness-gated timing), so an
all-wrong query reports `null` rather than `0` — which would misread as "instant".
The report's headline time and its median-p50 chart use `p50`.

## Reading the Markdown report

The Markdown summary opens with a run header and a per-engine scorecard, then
presents the scenario matrix — one row per query, and one result column per engine.

```markdown
| Scenario | hapi-cqf-ruler-local | mercury-local |
|---|---|---|
| Q02 | ✅ 21.0ms | ✅ 14.6ms |
| Q06 | ❌ — | ✅ 44.1ms |
```

- A query row shows ✅ with the p50 latency on a pass, or ❌ with no time on a
  correctness fail.
- An `UNSUPPORTED` cell means the engine does not offer per-patient
  `Library/$evaluate`.
- Conformance rows (from the `execute_conf.py` flow) show the conformance bucket
  and observed HTTP status instead of a time.

When multiple engines are rendered together, each adds its own result column, so
engines sit side by side for direct comparison. See
[Compare Engines](/cqf-bench/guides/compare-engines/).

## Rendering the report

To turn the per-engine results JSON into the HTML + Markdown report:

```bash
python scripts/report.py
```

With no arguments `report.py` renders every `results/*.json`; pass specific files
to limit it. It writes `results/report.html` and `results/report.md`.
