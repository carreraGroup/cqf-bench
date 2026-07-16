---
title: Overview
description: What CQF Bench is, who it's for, and how the harness is structured.
---

CQF Bench is an open benchmark harness for comparing the behavior and performance
of servers that implement the FHIR Clinical Reasoning module and the Clinical
Quality Framework (CQF) operation families. It runs a versioned catalog of
scenarios against one or more engines, normalizes each engine's API differences
through adapters, validates correctness beyond the HTTP status code, and writes
reproducible reports.

The methodology is written down as an engine-neutral open standard — the
[benchmark specification](/cqf-bench/reference/specification/) — so anyone can
implement it, reproduce the numbers, and criticize the design independently.

## Who it's for

- **Healthcare interoperability engineers** evaluating or operating CQF servers.
- **Clinical quality developers** who need to know which CQL constructs an engine
  evaluates correctly and how cost scales with data volume.
- **CQL / CQF implementers** who want a fixed, external conformance and
  performance target while developing an engine.
- **Open-source contributors** extending the scenario catalog or onboarding new
  engines.

## What problem it solves

CQF and CQL implementations diverge in ways that are hard to compare informally:

- **Operation coverage** — which `Library`, `Measure`, `PlanDefinition`, and
  `ActivityDefinition` operations are implemented, and over which verbs.
- **API shape** — how libraries and data are submitted (resident vs. inline,
  `Parameters` vs. `Bundle`, instance vs. type-level operations).
- **Correctness** — whether a given CQL pattern returns the right answer.
- **Performance** — how latency behaves as data scales.

CQF Bench turns those questions into a repeatable measurement. The same realistic
[Synthea corpus](/cqf-bench/concepts/synthea-corpus/), the same query set, and the
same scoring rules run against every engine, so results can be diffed, published,
and trusted.

## How it's structured

A normal run moves through three standalone steps that you invoke in sequence:

1. **Load** (`load.py`) — Tile the shipped **Synthea reference pool** to the scale
   you ask for (`--pool bench/pools/tiny --scale N`) and stream the resources into
   the target engine(s) over HTTP. There is no data-generation step: tiling is
   deterministic and happens at load time.
2. **Execute** (`execute_synthea.py`) — Evaluate the Synthea-native query set
   (`Q01`–`Q09`) per patient, check each answer against an independent **tally**
   answer key, and record timing for correct responses only. Engines run
   sequentially so latency never contends.
3. **Report** (`report.py`) — Render the per-engine results JSON into a branded
   HTML + Markdown report.

Building a pool from Synthea (`build_pool.py`) is a maintainer-only step; users
never run Synthea. Both load and execute show a progress bar.

The harness is intentionally dependency-light: a set of Python scripts under
`scripts/`, a shared library under `cqf_bench/` (pool/expander/answer-key, loading,
executing, reporting, progress), YAML configuration under `bench/`, and PyYAML as
the only runtime dependency. Engines run as Docker containers (or any reachable
endpoint you configure).

## Core building blocks

| Concept | What it is |
| --- | --- |
| **Engine** | A target server under test, described in an engines config file. |
| **Adapter** | Per-engine logic that rewrites paths, methods, and payloads. |
| **Pool** | A small seeded Synthea reference corpus, tiled to any scale at load time; ships an exact, composable answer key. |
| **Pool-backed query (`Q01`–`Q09`)** | One CQL construct evaluated per patient over the pool, checked against the tally. |
| **Fixture-backed query (`Q10`–`Q19`)** | A self-contained FHIR bundle + CQL with upstream provenance and a published expected population count, run against a fresh, empty engine. |
| **Suite** | The ordered list of `CONF###` conformance probes with shared defaults and HTTP policy. |
| **Selectivity** | *Measured* per code on the Synthea pool (a continuous 3%→100% spectrum) and targeted by each query; invariant across tiles. |
| **Result** | The per-query, per-engine outcome plus timing, written to JSON and Markdown. |

See [Core Concepts](/cqf-bench/concepts/) for the full model.

## Two classes of test

CQF Bench distinguishes **conformance** from **capability + performance**:

- **Conformance (`CONF###`)** — Is the endpoint and verb reachable, and does it
  return a CQF-conformant status code? Untimed, red/green by HTTP class. This tests
  the REST framework, not CQL capability.
- **Capability + Performance (`Q01`–`Q09`)** — Does data-backed CQL produce the
  correct result per patient (checked against an independent tally, cross-verified
  across engines), and how fast? Timed **only** on correct responses.
- **Correctness anchors (`Q10`–`Q19`)** — Fixture-backed queries that pin engine
  output to a published expected population count with upstream provenance.
  Originally derived from the [Blaze](https://github.com/samply/blaze) project's
  evaluate-measure test suite — with thanks to the Blaze maintainers for making them
  available — so agreement is external evidence rather than self-consistency. Run
  against a fresh, empty engine per fixture; correctness-only.

This separation keeps performance numbers honest: a server is never credited with
fast timing for a response that was wrong or unsupported.

## Example use cases

- **Engine selection** — Compare candidate CQF servers on the operations and CQL
  patterns your program uses before standardizing on one.
- **Regression tracking** — Re-run the suite on new engine builds; reports are keyed
  by suite hash and git commit.
- **Conformance auditing** — Produce a per-operation PASS / UNSUPPORTED / WARNING /
  FAIL matrix for a server's CQF REST surface.
- **Capability exploration** — See which CQL constructs an engine evaluates correctly
  and how cost scales with synthetic data volume.
- **Vendor-neutral reporting** — Publish numbers others can reproduce from the same
  hash-pinned Synthea pool and query set.

## What it is not

- It is **not** a CQL engine or a FHIR server. It exercises engines you provide.
- It is **not** a conformance certification. It is a transparent, reproducible
  measurement you can inspect and extend.
- It does **not** ship patient data. All fixtures are synthetic
  ([Synthea](https://synthetichealth.github.io/synthea/)-generated).

## Next steps

- [Getting Started](/cqf-bench/getting-started/) — a minimal end-to-end run.
- [Installation](/cqf-bench/installation/) — prerequisites and setup.
- [Engine guides](/cqf-bench/engines/) — configure HAPI CQF Ruler or add your own engine.
- [Core Concepts](/cqf-bench/concepts/) — the full model behind the harness.
