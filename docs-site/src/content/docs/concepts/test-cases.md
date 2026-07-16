---
title: Test Cases
description: The two check kinds — the per-patient Synthea query set and the conformance probes — and how each is defined and scored.
---

A **test case** is a single check. CQF Bench runs two kinds, defined in two
different places.

:::tip
For the full, check-by-check list — the Synthea query set and every `CONF###`
spec-conformance probe — see the
[Scenario Catalog](/cqf-bench/reference/scenario-catalog/).
:::

## Synthea query set (`Q##`)

**Purpose:** data-backed CQL capability and performance over realistic data. Does
the CQL produce the correct result per patient, and how fast?

**Where defined:** in code — the tally oracle in
[`cqf_bench/answerkey.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/answerkey.py)
and its executable CQL twin in
[`cqf_bench/querycatalog.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/querycatalog.py)
(one `Library` named `BenchSynthea`, defines `Q01`…`Q06`). Each query is written
against **real Synthea codes** at **measured selectivity**, and the CQL mirrors the
Python predicate exactly.

**How it runs:** `execute_synthea.py` preloads the `Library` + `ValueSet`, then
evaluates each `define` **per patient** via `GET /Library/{lib}/$evaluate?subject=…`,
addressing the exact tiled patients the loader created.

**Scoring (differential against the tally):**

- `PASS` — an HTTP success **and** the engine's value matches the tally for **every**
  exercised patient.
- `FAIL` — an error status, or a correctness mismatch for any patient (a wrong
  boolean or count, even when HTTP is `200`).
- `UNSUPPORTED` — the engine does not offer per-patient `Library/$evaluate`; a
  capability finding, not a failure (it reuses the conformance bucket the report
  already understands).

With ≥2 engines run, all agreeing with the tally therefore agree with each other —
so a disagreement is a real defect, not spec ambiguity. See
[Golden Validation](/cqf-bench/concepts/golden-validation/).

**Timing:** recorded **only** for correct requests. A fast wrong answer never
receives a latency number.

The set spans distinct CQL shapes — simple coded existence (`Q01`–`Q03`), a numeric
value threshold (`Q04`), a value-set count (`Q05`), and an intra-patient reference
semi-join (`Q06`) — while keeping every predicate **tally-able** so the oracle stays
trustworthy. Population `Measure/$evaluate-measure` mode (whole-cohort, Blaze-comparable)
is a planned follow-on; the answer key already carries the composable
`population_count` for it.

## Conformance (`CONF###`)

**Purpose:** verify that an engine's CQF REST operation/verb is reachable and
returns a CQF-conformant status code. These are untimed red/green checks, unaffected
by the corpus.

**Where defined:** folder-based under `bench/scenarios/tpcqf/<CONF_ID>/scenario.yaml`.
Each probe is a single request — there is no CQL file, no expected-answer file, and
no data fixtures.

**Scoring (by HTTP class):**

| Outcome | Status | Meaning |
| --- | --- | --- |
| `success` (green) | 2xx | Endpoint/verb reachable and conformant. |
| `unsupported` (gray) | 422 | Operation not supported by this engine. |
| `warning` (yellow) | other 4xx | Server/config attention may be needed. |
| `fail` (red) | 5xx, timeout, crash | Not conformant. |

**Timing:** excluded from performance metrics entirely.

A conformance scenario is a minimal record: an `id` and `name`, the `method` and
`path` (plus an optional `query` and `payload`), and an `expected_http` policy that
maps status codes into the four buckets. The single response is issued and
classified — that is the whole check.

Example `scenario.yaml`:

```yaml
id: CONF010
name: GET /Library/$evaluate conformance
method: GET
path: /Library/$evaluate
query:
  library: Library/BenchCONF010|1.0.0
  subject: Patient/example
  expression: ConformanceTrue
expected_http:
  success: [200, 201, 202, 204]
  unsupported: [422]
  warning: [400, 401, 403, 404, 405, 406, 409, 410, 412, 415, 429]
  fail: [500, 501, 502, 503, 504]
```

The CONF catalog covers the CQF operation families across verbs and instance vs.
type-level forms — `/metadata`, `/$cql`, `Library/$evaluate`,
`Library/$data-requirements`, `Measure/$evaluate-measure`, `Measure/$care-gaps`,
`Measure/$collect-data`, `Measure/$submit-data`, `PlanDefinition/$apply`,
`PlanDefinition/$package`, `ActivityDefinition/$apply`, and more.

## CQL and the corpus

Query CQL runs in **`context Patient`**, so counts and booleans are **per patient**,
not totals across the whole server. Every query evaluates against the realistic
[Synthea corpus](/cqf-bench/concepts/synthea-corpus/): a small seeded reference pool
of real Synthea patients, tiled up to the requested scale by a deterministic,
predicate-preserving expander. Because tiling holds every query-relevant field
invariant, the answer key computed once over the pool composes exactly at any scale
(`answer(k·pool) = k·answer(pool)`). See
[Golden Validation](/cqf-bench/concepts/golden-validation/) for how the answer key is
derived and checked.

## Selectivity

Selectivity — the fraction of patients a query matches — is **measured, not
designed**. `profile.py` fingerprints the pool and reports per-code patient-level
prevalence across a continuous 3%→100% spectrum, and each query targets a known point
on it (e.g. `Q01` pain ~100%, `Q03` obesity ~44%, `Q04` body-weight `>100 kg` ~8%).
Those fractions are invariant across tiles, so the exact expected count at any scale
is known and asserted on every run.

## Legacy: `CAP###` families

The earlier capability suite was 11 `CAP###` families over a bespoke parametric
corpus with per-archetype answer keys and `-P`/`-I` (resident/inline) deliveries. It
is being retired in favor of the query set above. A
[construct-coverage map](/cqf-bench/reference/scenario-catalog/#legacy-cap-construct-coverage)
tracks which CQL shapes have been ported so none are lost.
