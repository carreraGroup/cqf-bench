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

- a `name` and an `adapter` (which adapter class to use),
- a `base_url` plus base paths (`cqf_base_path`, `fhir_base_path`,
  `data_base_path`),
- optional `headers` (with `${VAR}` expansion for secrets),
- a list of `capabilities` it supports,
- optional `docker` settings for local container management,
- optional `disabled` / `disabled_reason` flags.

Documented first-class targets are **HAPI CQF Ruler** (public image) and
**Mercury** (local benchmark image). Any other FHIR Clinical Reasoning endpoint
can be added with a config block — see [Add an engine](/cqf-bench/guides/add-an-engine/).

## Capability

A **capability** is a tag describing what an engine can do, for example:

- `resident_data_load` — accepts data preloaded into the server,
- `resident_execute` — evaluates against resident (preloaded) data,
- `inline_bundle_execute` — accepts data inline in the request payload,
- `system_cql` — supports system-level `$cql`,
- `library_write_once_execute_many` — supports persisting a library and
  re-evaluating it.

A scenario declares the capabilities it requires. If an engine lacks them, the
scenario is **skipped** for that engine rather than failed. See
[Engine Adapters](/cqf-bench/concepts/engine-adapters/).

## Adapter

Engines differ in how they accept the same logical request. An **adapter**
encapsulates those differences — rewriting the path, HTTP method, query
parameters, and payload — so a single scenario definition runs unchanged across
engines. Adapters are selected per engine via the `adapter` field. See
[Engine Adapters](/cqf-bench/concepts/engine-adapters/).

## Suite

A **suite** is an ordered collection of scenarios with shared defaults
(`timeout_seconds`, `concurrency`, …) and a default HTTP outcome
policy. The reference suite is `TPCQF`, defined in
`bench/scenarios/tpcqf/suite.yaml`, which lists its scenarios by ID under
`scenario_ids`. See [Benchmark Suites](/cqf-bench/concepts/benchmark-suites/).

## Scenario (test case)

A **scenario** is one check. It lives in its own folder and describes the
operation under test, its CQL, the expected HTTP outcome, correctness validators,
and — for data-backed tests — how to generate its data. Scenarios come in two
classes:

- **Conformance (`CONF###`)** — endpoint/verb reachability and CQF-conformant
  status codes. Untimed.
- **Capability + Performance (`CAP###-P` / `CAP###-I`)** — data-backed CQL
  with **golden validation** (expected counts, booleans, lists). Timed only on
  correct responses.

See [Test Cases](/cqf-bench/concepts/test-cases/).

## Selectivity

**Selectivity** is the fraction of corpus data expected to match a scenario's
logic. It is **baked into the data design** rather than set by a CLI flag: the
corpus varies along two axes — resource-level (within a patient) and
population-level (across patients), each banded at 20/50/80 — and each scenario's
predicate samples the band it targets. Because the generator is deterministic,
result counts are predictable and correctness can be asserted.

## Scoring

Scoring is deliberately strict and separates HTTP outcome from correctness:

- **Conformance** scenarios are scored by HTTP class against the scenario's
  `expected_http` policy: `PASS` (2xx), `UNSUPPORTED` (e.g. 422), `WARNING`
  (other 4xx needing attention), `FAIL` (5xx / timeout).
- **Capability** scenarios `PASS` only when the HTTP outcome is success **and**
  every golden validator in `expected.yaml` passes. Anything else is `FAIL`
  (including HTTP `200` with a wrong answer). See
  [Golden Validation](/cqf-bench/concepts/golden-validation/).
- **Timing is recorded only for PASS responses.** Failed, unsupported, and
  timed-out requests are excluded from latency percentiles, so an engine is never
  credited with fast timing for a wrong or unsupported answer.

Each scenario is scored against its own `expected_http` policy (inherited from the
suite when not set).

## Results

`execute.py` writes one JSON report per engine (`results/<engine-name>.json`),
each carrying a hash of the suite files and the git commit. `report.py` renders
those into a **Conformance Matrix** and a **Capability + Performance Matrix** with
one column group per engine. See [Results](/cqf-bench/concepts/results/) and the
[Output Format reference](/cqf-bench/reference/output-format/).

## The four scripts

| Script | What it does |
| --- | --- |
| **`generate.py`** | Builds the shared corpus + scenario catalog for one scale (`--out corpus/ --scale N`). Selectivity is baked into the data design. |
| **`load.py`** | Streams the corpus into engine(s) over HTTP — base URLs, local or remote. Loads all enabled engines concurrently by default. |
| **`execute.py`** | Runs the selected scenarios (`--select`) against an engine **sequentially** so latency isn't distorted by contention. Writes `results/<engine-name>.json`. |
| **`report.py`** | Renders the per-engine results JSON into branded HTML + Markdown. |

Run them in order: **generate → load → execute → report**. For a comparison across
machines, run separate `execute.py --engine` invocations and merge the results
files with `report.py`. Layout reference: `bench/DATA_LAYOUT.md`.
