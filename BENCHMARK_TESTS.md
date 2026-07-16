# Benchmark test definitions

Benchmark semantics and scoring rules. The full test inventory (every `Q##`, `BZX###`, and
`CONF###`) lives in [docs/TEST_CATALOG.md](docs/TEST_CATALOG.md).

## Test families

CQF Bench has three families, each answering a different question:

| Family | Question | Runner | Data |
|---|---|---|---|
| `Q##` | Is CQL **capability** correct (and how fast)? | `scripts/execute_synthea.py` | Synthea pool, tiled to `--scale` |
| `BZX###` | Does the engine reproduce a **reference** (Blaze) answer? | `scripts/execute_bzx.py` | Blaze fixtures (fresh-engine-state) |
| `CONF###` | Does the engine **expose the REST operations**? | `scripts/execute_conf.py` | none (endpoint probes) |

## Q## — CQL capability + performance

- **Definition:** a CQL library (`cqf_bench/querycatalog.py`) whose defines are the executable
  form of the tally oracle (`cqf_bench/answerkey.py`), evaluated per patient
  (`GET Library/{id}/$evaluate?subject=…&expression=Q0n`) and whole-cohort
  (`POST Measure/{id}/$evaluate-measure?…reportType=population`).
- **Correctness = tally + differential.** The Python tally is the independent oracle; a run
  passes a query only when the engine agrees with it on **every** patient. With ≥2 engines,
  agreement with the tally implies agreement with each other. The answer key is frozen per pool
  and composes at scale (`answer(K·pool) = K·answer(pool)`).
- **Scoring:**
  - PASS: 2xx **and** the value equals the tally answer for that patient. A wrong
    count/boolean/value is always FAIL — never a pass with timing credit.
  - UNSUPPORTED: the engine doesn't offer per-patient `Library/$evaluate` (a capability finding,
    not a failure).
- **Timing:** `p50`/`p95`/`max`/`mean` recorded per query, **only for correct responses**
  (correctness-gated). Measure mode additionally reports whole-cohort **patients/s**.

## BZX### — Blaze-derived correctness anchors

- **Definition:** byte-for-byte Blaze evaluate-measure fixtures with an expected
  `first_population_count` Blaze publishes. Provenance-pinned (upstream revision + Apache-2.0).
- **Isolation:** fresh-engine-state per fixture (they reuse ids); run against a dedicated, empty
  engine. Correctness-only — latency is not comparable (setup is outside timing).
- **Scoring:** PASS iff the engine's `MeasureReport` initial-population count equals Blaze's.

## CONF### — REST endpoint conformance

- **Definition:** a folder `scenario.yaml` — `id`, `name`, `method`, `path`, optional
  `query`/`payload`, and an `expected_http` status→bucket policy. One request, no data.
- **Scoring (by HTTP status):** PASS = `success` (2xx). UNSUPPORTED = `unsupported` (422; a clean
  decline, still a pass). WARNING = `warning` (other 4xx — often a missing placeholder resource).
  FAIL = `fail` (5xx) or any unclassified status/timeout/crash.
- **Timing:** excluded from performance metrics.

## Reporting

`report.py` renders every family from the per-engine results JSON: a scorecard (correctness first,
then correctness-gated latency), a scenario matrix (`Q##`/`BZX###` ✓/✗ + `p50`; `CONF###`
conformance bucket + HTTP status), and a latency chart. Timing is never compared across incorrect
or unsupported responses.
