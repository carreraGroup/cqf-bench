---
title: Core Concepts
description: The model behind CQF Bench — engines, adapters, the Synthea corpus, the query set, scoring, and results.
slug: concepts
---

This page describes the model CQF Bench is built on. The detail pages —
[Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/),
[Benchmark Suites](/cqf-bench/concepts/benchmark-suites/),
[Test Cases](/cqf-bench/concepts/test-cases/),
[Golden Validation](/cqf-bench/concepts/golden-validation/),
[Engine Adapters](/cqf-bench/concepts/engine-adapters/), and
[Results](/cqf-bench/concepts/results/) — expand each piece.

## The big picture

A run tiles a shipped **Synthea reference pool** to the scale you ask for, loads it
into one or more **engines** through **adapters**, evaluates each **query** of the
Synthea-native set per patient, checks every answer against an independent **tally**,
and renders **results**.

```
pool ──▶ tile to --scale ──▶ [ load → execute → report ] ──▶ results (.json) + report (.html + .md)
  │                              │            ▲
  └── answer key (tally) ────────┘            │
                          adapters per engine ┘
```

Data generation is not a user step: `load.py --pool … --scale N` streams the tiled
pool straight into the engine. See
[Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/).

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
lists its `CONF###` scenarios by ID. The `Q` suite
(`bench/scenarios/blaze-derived/suite.yaml`) lists the fixture-backed `Q10`–`Q19`.
The pool-backed queries (`Q01`–`Q09`) are defined in code, not in a suite file. See
[Benchmark Suites](/cqf-bench/concepts/benchmark-suites/).

## Check (query / probe)

CQF Bench runs two families of check: the `Q##` query set and the `CONF###`
conformance probes.

The `Q##` query set is a single namespace with two execution styles:

- **Pool-backed queries (`Q01`–`Q09`)** — one CQL construct per query, evaluated per
  patient over the Synthea corpus and checked against the tally with
  [golden validation](/cqf-bench/concepts/golden-validation/). Defined in code in
  `cqf_bench/querycatalog.py` + `cqf_bench/answerkey.py`, run by
  `execute_synthea.py`. Timed only on correct responses.
- **Fixture-backed queries (`Q10`–`Q19`)** — ten self-contained FHIR transaction
  bundles with their own CQL under `bench/scenarios/blaze-derived/`, each carrying
  upstream provenance and a published expected population count. Originally derived
  from the [Blaze](https://github.com/samply/blaze) project's `$evaluate-measure`
  test suite — with thanks to the Blaze maintainers for making them available — so
  agreement is external evidence, not self-consistency. Run by
  `execute_fixtures.py` against a fresh, empty engine per fixture (the fixtures
  reuse ids such as `Patient/0`). Correctness-only.

**Conformance (`CONF###`)** checks endpoint/verb reachability and CQF-conformant
status codes. Folder-based under `bench/scenarios/tpcqf/`, one request per probe,
untimed. Tests the REST framework, not CQL capability. Run by `execute_conf.py`.

See [Test Cases](/cqf-bench/concepts/test-cases/).

## Selectivity

**Selectivity** is the fraction of patients that match a query's logic. With the
Synthea corpus it is **measured, not designed**: `profile.py` fingerprints the pool
and reports per-code patient-level prevalence (a continuous 3%→100% spectrum), and
each query is written against real codes at a known point on that spectrum (e.g.
Q01 pain ~100%, Q04 body-weight `>100 kg` ~8%). Because tiling is
predicate-preserving, those fractions are invariant at any scale, so result counts
stay exact and correctness can be asserted.

## Scoring

Scoring is deliberately strict and separates HTTP outcome from correctness:

- **Query set (`Q##`)** rows `PASS` only when the HTTP outcome is success **and**
  the engine agrees with the **tally** on every exercised patient. Anything else is
  `FAIL` (including HTTP `200` with a wrong value). An engine without per-patient
  `Library/$evaluate` surfaces as `UNSUPPORTED` — a capability finding, not a
  failure. See [Golden Validation](/cqf-bench/concepts/golden-validation/).
- **Conformance** scenarios are scored by HTTP class against the scenario's
  `expected_http` policy: `PASS` (2xx), `UNSUPPORTED` (e.g. 422), `WARNING`
  (other 4xx needing attention), `FAIL` (5xx / timeout).
- **Timing is recorded only for PASS responses.** Failed, unsupported, and
  timed-out requests are excluded from latency percentiles, so an engine is never
  credited with fast timing for a wrong or unsupported answer.

## Results

`execute_synthea.py` writes one JSON report per engine (`results/<engine-name>.json`),
each carrying the `pool_sha256` and scale for provenance. `report.py` renders those
into `results/report.html` + `results/report.md` — a branded scorecard, a median-p50
latency chart, and a scenario matrix (query rows show ✓/✗ + p50; capability-probe
rows show the bucket). See [Results](/cqf-bench/concepts/results/) and the
[Output Format reference](/cqf-bench/reference/output-format/).

## The three scripts

| Script | What it does |
| --- | --- |
| **`load.py`** | Tiles a Synthea reference pool to `--scale N` and streams it into engine(s) over HTTP (`--pool bench/pools/tiny --scale N`). Loads all enabled engines concurrently by default. |
| **`execute_synthea.py`** | Evaluates the query set (`Q01`–`Q09`) per patient against an engine **sequentially**, checking each answer against the tally. Writes `results/<engine-name>.json`. |
| **`report.py`** | Renders the per-engine results JSON into branded HTML + Markdown. |

Run them in order: **load → execute → report**. Building a pool from Synthea
(`build_pool.py`) is a maintainer-only step. For a comparison across machines, run
separate `--engine` invocations and merge the results files with `report.py`. Data
model: [Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/).
