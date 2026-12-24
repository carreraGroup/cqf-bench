---
title: Test Cases
description: The two check families — the Q## query set with its pool-backed and fixture-backed styles, and the conformance probes — and how each is defined and scored.
---

A **test case** is a single check. CQF Bench runs two families: the `Q##` query
set and the `CONF###` conformance probes.

The `Q##` namespace is one family with two execution styles. `Q01`–`Q09` are
**pool-backed**: they run over the shipped Synthea pool and are checked against
the Python tally oracle plus a ≥2-engine differential. `Q10`–`Q19` are
**fixture-backed**: each is a self-contained FHIR transaction bundle with its own
CQL, checked against a published expected population count.

:::tip
For the full, check-by-check list — every `Q##` query and every `CONF###`
spec-conformance probe — see the
[Scenario Catalog](/cqf-bench/reference/scenario-catalog/).
:::

## Pool-backed queries (`Q01`–`Q09`)

**Purpose:** data-backed CQL capability and performance over realistic data. Does
the CQL produce the correct result per patient, and how fast?

**Where defined:** in code — the tally oracle in
[`cqf_bench/answerkey.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/answerkey.py)
and its executable CQL twin in
[`cqf_bench/querycatalog.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/querycatalog.py)
(one `Library` named `BenchSynthea`, defines `Q01`…`Q09` plus a `Q05Pop` wrapper).
Each query is written against **real Synthea codes** at **measured selectivity**, and
the CQL mirrors the Python predicate exactly.

**How it runs:** `execute_synthea.py` preloads the `ValueSet`s, `Library`, and
`Measure` resources, then evaluates each `define` **per patient** via
`GET /Library/{lib}/$evaluate?subject=…`, addressing the exact tiled patients the
loader created. A population mode (`--mode measure`) instead runs
`POST /Measure/{id}/$evaluate-measure?…reportType=population` over the whole cohort.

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

The nine queries span distinct CQL shapes — simple coded existence (`Q01`–`Q03`), a
numeric value threshold (`Q04`), a value-set count (`Q05`), an intra-patient reference
semi-join (`Q06`), an anti-join (`Q07`), a compound predicate (`Q08`), and an aggregate
threshold (`Q09`) — while keeping every predicate **tally-able** so the oracle stays
trustworthy. `Q07`–`Q09` are novel operators beyond the fixture-backed set. The answer key carries
a composable `population_count` for each, so the same queries run whole-cohort under
`--mode measure` (`Measure/$evaluate-measure`, Blaze-comparable) as well as per patient.

## Fixture-backed queries (`Q10`–`Q19`)

**Purpose:** cross-engine correctness anchors, so results can be checked against a
published ground truth from outside CQF Bench.

These ten queries were originally derived from the
[Blaze](https://github.com/samply/blaze) project's `$evaluate-measure`
integration-test suite — with thanks to the Blaze maintainers for making them
available. Because the expected counts come from an independent, separately
maintained engine, agreement is strong **external evidence** rather than
self-consistency.

**Where defined:** ten folder-based fixtures `Q10`–`Q19` under
`bench/scenarios/blaze-derived/` (suite_id `Q`). Each is a self-contained FHIR
transaction bundle plus its own CQL, and carries its upstream **provenance**
(repository, revision, source CQL/data/assertion paths, license) and a **published
expected population count** in `scenario.yaml`.

**How it runs:** `execute_fixtures.py` loads each fixture's bundle into a fresh
engine state and issues `POST /Measure/{id}/$evaluate-measure?…reportType=population`.
Fixtures reuse ids (`Patient/0`, `Measure/0`), so each needs fresh engine state — a
dedicated, empty engine, not one loaded with a pool. A **PASS** means the returned
`MeasureReport` population count equals the published count. Because setup isolation
sits outside timing, these are treated as **correctness-only** — latency is not
comparable across engines.

| ID | Name | Declared features |
| --- | --- | --- |
| `Q10` | Primitive gender and data-absent-reason extension | primitive-elements, extensions, null-semantics |
| `Q11` | Specimen context and BMI quantity | specimen-context, quantity, resource-retrieve |
| `Q12` | Procedure to Condition relationship join | with-clause, reference-join |
| `Q13` | Incompatible quantity handling | quantity, ucum, incompatible-units, null-semantics |
| `Q14` | Diagnosis and encounter temporal relationship | temporal, interval |
| `Q15` | Choice date extraction and between | choice-types, date, between, temporal |
| `Q16` | Sort with missing onset values | sort, missing-data, choice-types, stratifier |
| `Q17` | Observation components and typed quantities | observation-component, ofType, quantity, ucum |
| `Q18` | Primitive code membership in a ValueSet | valueset, membership, primitive-code |
| `Q19` | Encounter interval during measurement period | encounter, interval, during, measurement-period |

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
not totals across the whole server. The pool-backed queries evaluate against the
realistic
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
on it (e.g. `Q01` pain ~100%, `Q02` gingivitis ~78%, `Q03` obesity ~44%, `Q04`
body-weight `>100 kg` ~8%). Those fractions are invariant across tiles, so the exact
expected count at any scale is known and asserted on every run.
