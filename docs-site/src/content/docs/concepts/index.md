---
title: Core Concepts
description: The model behind CQF Bench — engines, adapters, suites, scenarios, selectivity, scoring, and results.
slug: concepts
---

This page describes the model CQF Bench is built on. The detail pages —
[Benchmark Suites](/cqf-bench/concepts/benchmark-suites/),
[Test Cases](/cqf-bench/concepts/test-cases/),
[Golden Validation](/cqf-bench/concepts/golden-validation/),
[Engine Adapters](/cqf-bench/concepts/engine-adapters/), and
[Results](/cqf-bench/concepts/results/) — expand each piece.

## The big picture

A benchmark run generates one shared, deterministic **corpus**, loads it into one
or more **engines** through **adapters**, runs each **scenario** of a **suite**
against that resident data, scores the outcome, and renders **results**.

```
corpus ──▶ suite ──▶ scenarios ──▶ [ generate → load → execute → report ] ──▶ results (.json) + report (.html + .md)
                          │                              ▲
                          └──── adapters per engine ─────┘
```

## Engine

An **engine** is a target server under test — anything that exposes CQF /
Clinical Reasoning REST operations. Engines are declared in an engines config
file (for local runs, `bench/config/local.engines.yaml`). Each engine entry
carries:

- a `name` and an `adapter` (one of `hapi-cqf-ruler`, `mercury-cqf`, or
  `generic-cqf`),
- a `base_url` plus base paths (`cqf_base_path`, `fhir_base_path`,
  `data_base_path`),
- optional `headers` (with `${VAR}` expansion for secrets),
- optional `disabled` / `disabled_reason` flags.

Documented first-class targets are **HAPI CQF Ruler** (public image) and
**Mercury** (local benchmark image). Any other FHIR Clinical Reasoning endpoint
can be added with a config block — see [Add an engine](/cqf-bench/guides/add-an-engine/).

## Adapter

Engines differ in how they accept the same logical request. An **adapter**
encapsulates those differences — rewriting the path, HTTP method, query
parameters, and payload — so a single scenario definition runs unchanged across
engines. Adapters are selected per engine via the `adapter` field. See
[Engine Adapters](/cqf-bench/concepts/engine-adapters/).

## Suite

A **suite** is the reference set of conformance probes with shared defaults
(`timeout_seconds`, `concurrency`, …) and a default HTTP outcome policy. The
reference suite is `TPCQF`, defined in `bench/scenarios/tpcqf/suite.yaml`, which
lists its `CONF###` scenarios by ID. Capability scenarios are defined in code, not
in the suite file. See [Benchmark Suites](/cqf-bench/concepts/benchmark-suites/).

## Scenario (test case)

A **scenario** is one check. Scenarios come in two kinds:

- **Conformance (`CONF###`)** — endpoint/verb reachability and CQF-conformant
  status codes. Folder-based under `bench/scenarios/tpcqf/`, one request per
  probe, untimed.
- **Capability + Performance (`CAP###-P` / `CAP###-I`)** — data-backed CQL with
  **golden validation** (expected counts, booleans, lists). Defined in code in
  `cqf_bench/catalog.py` and materialized by `generate.py`. Timed only on correct
  responses.

See [Test Cases](/cqf-bench/concepts/test-cases/).

## Selectivity

**Selectivity** is the fraction of corpus data expected to match a scenario's
logic. It is **a property of the data design**, not a runtime flag: the shared
corpus varies along two axes — resource-level (within a patient) and
population-level (across patients), each banded at 20/50/80 — and each scenario's
predicate targets a band. Because the generator is deterministic, result counts
are exact and correctness can be asserted.

## Scoring

Scoring is deliberately strict and separates HTTP outcome from correctness:

- **Conformance** scenarios are scored by HTTP class against the scenario's
  `expected_http` policy: `PASS` (2xx), `UNSUPPORTED` (e.g. 422), `WARNING`
  (other 4xx needing attention), `FAIL` (5xx / timeout).
- **Capability** scenarios `PASS` only when the HTTP outcome is success **and**
  the engine returns the **exact expected answer** for the scenario. Anything else
  is `FAIL` (including HTTP `200` with a wrong answer). See
  [Golden Validation](/cqf-bench/concepts/golden-validation/).
- **Timing is recorded only for PASS responses.** Failed, unsupported, and
  timed-out requests are excluded from latency percentiles, so an engine is never
  credited with fast timing for a wrong or unsupported answer.

Each scenario is scored against its own `expected_http` policy (inherited from the
suite when not set).

## Results

`execute.py` writes one JSON report per engine (`results/<engine-name>.json`),
each carrying a hash of the suite files and the git commit. `report.py` renders
those into `results/report.html` + `results/report.md` — a branded scorecard, a
median-p50 latency chart, and a scenario matrix (CAP rows show ✓/✗ + p50; CONF
rows show the conformance bucket). See [Results](/cqf-bench/concepts/results/) and
the [Output Format reference](/cqf-bench/reference/output-format/).

## The four scripts

| Script | What it does |
| --- | --- |
| **`generate.py`** | Materializes the shared corpus + scenario artifacts from `cqf_bench/catalog.py` for one scale (`--out corpus/ --scale N`). Selectivity is a property of the data design. |
| **`load.py`** | Streams the corpus into engine(s) over HTTP — base URLs, local or remote. Loads all enabled engines concurrently by default. |
| **`execute.py`** | Runs the selected scenarios (`--select`) against an engine **sequentially** so latency isn't distorted by contention. Writes `results/<engine-name>.json`. |
| **`report.py`** | Renders the per-engine results JSON into branded HTML + Markdown. |

Run them in order: **generate → load → execute → report**. For a comparison across
machines, run separate `execute.py --engine` invocations and merge the results
files with `report.py`. Layout reference: `bench/DATA_LAYOUT.md`.
