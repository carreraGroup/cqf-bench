---
title: Scenario Catalog
description: The Q## query set — pool-backed and fixture-backed — and the conformance probes, and what each one is intended to test.
---

CQF Bench runs two families of check. The `Q##` query set is a single namespace with
two execution styles, each with its own execute script; `CONF###` is separate.

- **Pool-backed queries (`Q01`–`Q09`) — capability + performance.** Each query is a
  single CQL construct evaluated over the realistic
  [Synthea pool](/cqf-bench/concepts/synthea-corpus/), checked against an
  independent **tally** answer key and cross-checked across engines. Timed only on
  correct responses. Run by `execute_synthea.py`.
- **Fixture-backed queries (`Q10`–`Q19`) — correctness against a published oracle.**
  Ten self-contained fixtures — each a FHIR transaction bundle plus its own CQL —
  checked against a published expected population count. They bring their own data,
  so they run against a fresh, empty engine rather than the pool. Run by
  `execute_fixtures.py`.
- **Conformance (`CONF###`) — CQF REST framework capabilities.** Does the engine
  implement a given CQF / Clinical Reasoning REST operation, over a given verb and
  addressing form (type-level vs. instance-level), and return a conformant status
  code? This tests the REST framework, **not** CQL capability. Untimed PASS /
  UNSUPPORTED / WARNING / FAIL checks. Folder-based; run by `execute_conf.py`.

The engine-neutral definition of the query set and these families is the
[CQL Benchmark Specification](/cqf-bench/reference/specification/) (the normative
spec). For the scoring rules, see [Test Cases](/cqf-bench/concepts/test-cases/),
[Golden Validation](/cqf-bench/concepts/golden-validation/), and
[Results](/cqf-bench/concepts/results/).

## Pool-backed queries (`Q01`–`Q09`)

The pool-backed query set lives in
[`cqf_bench/answerkey.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/answerkey.py)
(the Python tally oracle) and its executable CQL twin in
[`cqf_bench/querycatalog.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/querycatalog.py)
(one `Library` named `BenchSynthea`, whose `define`s are named `Q01`…`Q09`, plus a
`Q05Pop` boolean wrapper so the count query can drive a cohort measure). Every query
is written against **real Synthea codes** at **measured selectivity**, and the CQL
mirrors the Python predicate exactly so engine results can be checked against the
tally (and each other).

CQL runs in **`context Patient`**, so each result is per patient. The tally records,
per query, both `per_patient` (`{patient id → value}`) and a `population_count`
(qualifying patients) that composes K× at scale.

| ID | Shape | Code / predicate | Selectivity | Result |
|---|---|---|--:|---|
| `Q01` | simple code | `exists` Observation pain score (LOINC `72514-3`) | ~100% | boolean |
| `Q02` | simple code | `exists` Condition gingivitis (SNOMED `66383009`) | ~78% | boolean |
| `Q03` | simple code | `exists` Condition obesity BMI30+ (SNOMED `162864005`) | ~44% | boolean |
| `Q04` | value threshold | `exists` body weight (LOINC `29463-7`) `> 100 kg` | ~8% | boolean |
| `Q05` | value-set count | `Count` of Conditions in `VS_Dental` | n/a | count |
| `Q06` | reference semi-join | `exists` Procedure whose `reasonReference` resolves to a `VS_Dental` Condition | — | boolean |
| `Q07` | reference anti-join | `exists` `VS_Dental` Condition **not** referenced by any Procedure | — | boolean |
| `Q08` | compound predicate | `exists` body weight `> 50 kg` **and** `status = 'final'` | — | boolean |
| `Q09` | aggregate threshold | patient has **≥ 30** Conditions | — | boolean |

The selectivity figures are **measured** on the `tiny` pool, not curated — they
span a continuous spectrum and reproduce comparison design points (the pain code at
~100%; the body-weight threshold near the median). The set deliberately spans
distinct CQL shapes — simple coded existence, a numeric value threshold, a
value-set count, reference semi- and anti-joins, a compound predicate, and an
aggregate threshold — while keeping every predicate **tally-able** so the oracle
stays trustworthy. **Q07–Q09 are novel operators** beyond the fixture-backed set:
the anti-join, the compound predicate, and the aggregate-count threshold exercise
CQL shapes the upstream fixtures do not.

### The `BenchSynthea` CQL

```cql
library BenchSynthea version '1.0.0'
using FHIR version '4.0.1'
include FHIRHelpers version '4.0.1' called FHIRHelpers

codesystem loinc: 'http://loinc.org'
codesystem snomed: 'http://snomed.info/sct'
valueset "VS_Dental": 'http://cqf-bench/fhir/ValueSet/vs-dental'

context Patient

define "Q01": exists [Observation: Code '72514-3' from loinc]
define "Q02": exists [Condition: Code '66383009' from snomed]
define "Q03": exists [Condition: Code '162864005' from snomed]
define "Q04":
  exists ([Observation: Code '29463-7' from loinc] O where (O.value as Quantity).value > 100)
define "Q05": Count([Condition: "VS_Dental"])
define "Q06":
  exists (
    [Procedure] P
      with [Condition: "VS_Dental"] C
        such that exists (P.reasonReference R where EndsWith(R.reference, C.id))
  )
define "Q07":
  exists (
    [Condition: "VS_Dental"] C
      without [Procedure] P
        such that exists (P.reasonReference R where EndsWith(R.reference, C.id))
  )
define "Q08":
  exists ([Observation: Code '29463-7' from loinc] O
          where (O.value as Quantity).value > 50 and O.status = 'final')
define "Q09": Count([Condition]) >= 30
// Boolean population wrapper for the count query (a patient is in the population
// iff the count is > 0), so Q05 can drive a cohort $evaluate-measure.
define "Q05Pop": exists [Condition: "VS_Dental"]
```

`execute_synthea.py` preloads the `Library` + `ValueSet`, then evaluates each
`define` per patient via `Library/$evaluate`. See
[CLI Reference](/cqf-bench/reference/cli/#execute_syntheapy).

### Scoring

- **PASS** requires an HTTP success **and** agreement with the tally on **every**
  exercised patient (per query). A `200` with a wrong value for any patient is
  **FAIL** — and no latency is recorded.
- **Differential:** with ≥2 engines run, all agreeing with the tally therefore agree
  with each other. Disagreements are pinned findings, not silent passes.
- **Capability probe:** an engine that does not offer per-patient `Library/$evaluate`
  surfaces as `UNSUPPORTED` (reusing the conformance bucket) — informative, not a
  failure.

---

## Fixture-backed queries (`Q10`–`Q19`)

`Q10`–`Q19` anchor CQF Bench to an independent, published oracle. Each is a
self-contained fixture — a FHIR transaction bundle plus its own CQL — living under
`bench/scenarios/blaze-derived/`, carrying full **provenance** (repository,
revision, source file paths, license) and a **published expected population count**.

These fixtures were originally leveraged from the
[Blaze](https://github.com/samply/blaze) project's `$evaluate-measure`
integration-test fixtures, imported with `scripts/import_blaze_fixtures.py`. Our
thanks go to the Blaze maintainers: publishing a careful, well-documented test suite
openly is what makes this kind of external anchoring possible at all, and CQF Bench
is better for it.

Each anchor `POST`s `/Measure/{id}/$evaluate-measure` with `reportType=population`
and checks that the engine's first population count equals the published number.
Because the expected answer comes from a different, independently maintained engine,
agreement is **strong external evidence** — not a self-consistency check.

The fixtures reuse ids (`Patient/0`, `Measure/0`), so each needs fresh engine state.
Run them against a **dedicated, empty engine** — never one loaded with a pool:

```bash
python scripts/execute_fixtures.py --engines bench/config/local.engines.yaml
```

Each fixture declares the CQL features it exercises. Across the ten:

| ID | Anchor | Features |
|---|---|---|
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

New anchors are added by importing more upstream fixtures rather than by authoring
answers by hand, keeping the oracle external.

---

## Conformance scenarios (`CONF###`)

These verify the engine's CQF REST framework — whether it implements the operations,
**not** whether its CQL is correct. Each probe issues a single request and classifies
the HTTP status, with no CQL evaluation and no expected answer. For each operation, CQF Bench checks the verbs and addressing forms the IG
defines — type-level (`/Resource/$op`) and instance-level (`/Resource/{id}/$op`), via
`GET` and/or `POST`. A `PASS` means the endpoint is reachable and returns a conformant
status; `422` is reported as `UNSUPPORTED`, other `4xx` as `WARNING`, and
`5xx`/timeout as `FAIL`.

**Folder schema.** Each CONF probe lives under
`bench/scenarios/tpcqf/<CONF_ID>/scenario.yaml` and issues a single request. The
schema is minimal: `id`, `name`, `method`, `path`, an optional `query`, an optional
`payload`, and an `expected_http` map bucketing status codes into `success`,
`unsupported`, `warning`, and `fail`. The suite's `suite.yaml` lists only CONF ids.

### System operations

| ID | Operation | Verb | Intended to test |
| --- | --- | --- | --- |
| CONF001 | `/metadata` | GET | Server publishes a CapabilityStatement (capability discovery). |
| CONF002 | `/$cql` | GET | Ad-hoc system-level CQL evaluation via GET. |
| CONF003 | `/$cql` | POST | Ad-hoc system-level CQL evaluation via POST. |

### `Library` operations

`$evaluate` runs a library's expressions; `$data-requirements` computes the data a
library needs.

| ID | Operation | Verb | Intended to test |
| --- | --- | --- | --- |
| CONF010 | `/Library/$evaluate` | GET | Type-level library evaluation via GET. |
| CONF011 | `/Library/$evaluate` | POST | Type-level library evaluation via POST. |
| CONF012 | `/Library/{id}/$evaluate` | POST | Instance-level library evaluation. |
| CONF013 | `/Library/$data-requirements` | GET | Type-level data-requirements via GET. |
| CONF014 | `/Library/$data-requirements` | POST | Type-level data-requirements via POST. |
| CONF015 | `/Library/{id}/$data-requirements` | GET | Instance-level data-requirements via GET. |
| CONF016 | `/Library/{id}/$data-requirements` | POST | Instance-level data-requirements via POST. |

### `Measure` operations

The measure family covers quality-measure evaluation and the reporting operations
around it.

| ID | Operation | Verb | Intended to test |
| --- | --- | --- | --- |
| CONF020 | `/Measure/$evaluate-measure` | GET | Type-level measure evaluation via GET. |
| CONF021 | `/Measure/$evaluate-measure` | POST | Type-level measure evaluation via POST. |
| CONF022 | `/Measure/{id}/$evaluate-measure` | GET | Instance-level measure evaluation via GET. |
| CONF023 | `/Measure/{id}/$evaluate-measure` | POST | Instance-level measure evaluation via POST. |
| CONF030 | `/Measure/$care-gaps` | POST | Type-level gaps-in-care reporting. |
| CONF031 | `/Measure/{id}/$care-gaps` | POST | Instance-level gaps-in-care reporting. |
| CONF032 | `/Measure/$collect-data` | POST | Type-level data collection for a measure. |
| CONF033 | `/Measure/{id}/$collect-data` | POST | Instance-level data collection. |
| CONF034 | `/Measure/$submit-data` | POST | Type-level submission of collected measure data. |
| CONF035 | `/Measure/{id}/$submit-data` | POST | Instance-level submission of collected data. |
| CONF036 | `/Measure/$data-requirements` | GET | Type-level measure data-requirements via GET. |
| CONF037 | `/Measure/$data-requirements` | POST | Type-level measure data-requirements via POST. |
| CONF038 | `/Measure/{id}/$data-requirements` | GET | Instance-level measure data-requirements via GET. |
| CONF039 | `/Measure/{id}/$data-requirements` | POST | Instance-level measure data-requirements via POST. |

### `PlanDefinition` operations

`$apply` is the clinical-decision-support entry point; `$package` bundles a
definition with its dependencies.

| ID | Operation | Verb | Intended to test |
| --- | --- | --- | --- |
| CONF040 | `/PlanDefinition/$apply` | GET | Type-level apply (CDS) via GET. |
| CONF041 | `/PlanDefinition/$apply` | POST | Type-level apply (CDS) via POST. |
| CONF042 | `/PlanDefinition/{id}/$apply` | GET | Instance-level apply via GET. |
| CONF043 | `/PlanDefinition/{id}/$apply` | POST | Instance-level apply via POST. |
| CONF044 | `/PlanDefinition/$package` | GET | Type-level packaging via GET. |
| CONF045 | `/PlanDefinition/$package` | POST | Type-level packaging via POST. |
| CONF046 | `/PlanDefinition/{id}/$package` | GET | Instance-level packaging via GET. |
| CONF047 | `/PlanDefinition/{id}/$package` | POST | Instance-level packaging via POST. |
| CONF048 | `/PlanDefinition/$data-requirements` | GET | Type-level data-requirements via GET. |
| CONF049 | `/PlanDefinition/$data-requirements` | POST | Type-level data-requirements via POST. |
| CONF050 | `/PlanDefinition/{id}/$data-requirements` | GET | Instance-level data-requirements via GET. |
| CONF051 | `/PlanDefinition/{id}/$data-requirements` | POST | Instance-level data-requirements via POST. |

### `ActivityDefinition` operations

| ID | Operation | Verb | Intended to test |
| --- | --- | --- | --- |
| CONF060 | `/ActivityDefinition/$apply` | GET | Type-level apply via GET. |
| CONF061 | `/ActivityDefinition/$apply` | POST | Type-level apply via POST. |
| CONF062 | `/ActivityDefinition/{id}/$apply` | GET | Instance-level apply via GET. |
| CONF063 | `/ActivityDefinition/{id}/$apply` | POST | Instance-level apply via POST. |
