# Benchmark Test Definitions

This file defines benchmark semantics and scoring rules. Detailed scenario
inventory and intents live in `catalog.md`.

## Where things live

- Shared corpus + scenario catalog: produced by `scripts/generate.py` from
  `cqf_bench/corpus.py` (the deterministic data substrate) and
  `cqf_bench/catalog.py` (the CAP scenario definitions).
- Conformance suite file: `bench/scenarios/tpcqf/suite.yaml` (lists `CONF###`).
- Conformance scenario folder: `bench/scenarios/tpcqf/<CONF_ID>/scenario.yaml`.
- Capability scenarios: defined in code in `cqf_bench/catalog.py` (not folders).

## Test classes

### Conformance: `CONF###`

- Purpose: endpoint/verb conformance for CQF REST operations.
- Definition: a folder `scenario.yaml` — `id`, `name`, `method`, `path`, optional
  `query`/`payload`, and an `expected_http` policy. One request, no resident data.
- Scoring (by HTTP status, per the scenario's `expected_http`):
  - PASS (green): status in `success`.
  - UNSUPPORTED (gray): status in `unsupported` (still counts as passed — the
    engine cleanly declined an operation it doesn't implement).
  - WARNING (yellow): status in `warning` (server/config attention needed).
  - FAIL (red): status in `fail`, or any unclassified status / timeout / crash.
- Timing: excluded from performance metrics.

### Capability + Performance: `CAP###`

- Purpose: data-backed CQL capability and performance checks against the shared
  corpus.
- Definition: 11 CAP families in `cqf_bench/catalog.py`. Result-shaping families
  carry **L/M/H** selectivity bands; each family is delivered **resident (`-P`)**
  and **inline (`-I`)** — 33 scenarios total. Each scenario pairs a CQL library
  with the **exact expected answer per archetype**, computed from the corpus
  design rules and written to `expected/<id>.yaml` by `generate.py`.
- Delivery:
  - `-P`: evaluate against preloaded resident data (`GET /Library/{id}/$evaluate`).
  - `-I`: data supplied inline in the request (`POST /Library/{id}/$evaluate` with
    a `Parameters` body carrying the patient's data Bundle).
- Scoring:
  - PASS: 2xx **and** the returned value exactly equals the expected answer for
    that patient's archetype.
  - FAIL: error/timeout, a non-2xx status, or a correctness mismatch. A wrong
    count/boolean/list-length is always a FAIL — never a pass with timing credit.
- Timing: `p50`/`p95`/`max`/`mean` recorded per scenario over its requests.

## HTTP outcome policy (CONF)

Each `CONF###` scenario defines `expected_http`:

- `success`: statuses considered valid for that operation.
- `unsupported`: statuses treated as a clean "not implemented".
- `warning`: statuses flagging server/config attention.
- `fail`: explicit failure statuses.

## Selectivity

Selectivity is **not** a runtime knob — it is a property of the shared corpus
design (two axes, resource-level and population-level, each banded 20/50/80) and
of each scenario's predicate. The CAP `L`/`M`/`H` bands sample those levels.

## Reporting

`report.py` renders both classes side by side across engines:

- Conformance matrix: the conformance bucket per engine (untimed).
- Capability matrix: correctness (✓/✗) with `p50` latency, shown only where the
  scenario is correct.
