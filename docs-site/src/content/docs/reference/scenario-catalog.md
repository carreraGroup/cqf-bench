---
title: Scenario Catalog
description: The Synthea-native query set and the conformance probes — what each one is intended to test.
---

CQF Bench runs two kinds of check:

- **Synthea-native query set (`Q##`) — capability + performance.** Each query is a
  single CQL construct evaluated per patient over the realistic
  [Synthea corpus](/cqf-bench/concepts/synthea-corpus/), checked against an
  independent **tally** answer key and cross-checked across engines. Timed only on
  correct responses.
- **Conformance (`CONF###`) — CQF specification capabilities.** Does the engine
  implement a given CQF / Clinical Reasoning operation, over a given verb and
  addressing form (type-level vs. instance-level), and return a CQF-conformant
  status code? Untimed PASS / UNSUPPORTED / WARNING / FAIL checks. Folder-based.

For the scoring rules, see [Test Cases](/cqf-bench/concepts/test-cases/),
[Golden Validation](/cqf-bench/concepts/golden-validation/), and
[Results](/cqf-bench/concepts/results/).

:::note[The `CAP###` parametric catalog is being retired]
The earlier capability suite was 11 `CAP###` families over a bespoke, parametric
TPC-H-style corpus with per-archetype answer keys. It is being replaced by the
Synthea-native query set below (Phase D of the pivot). The old families still exist
in [`cqf_bench/catalog.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/catalog.py)
for now; a [construct-coverage map](#legacy-cap-construct-coverage) tracks which
CQL shapes have been ported so none are lost.
:::

## Synthea-native query set (`Q##`)

The query set lives in
[`cqf_bench/answerkey.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/answerkey.py)
(the Python tally oracle) and its executable CQL twin in
[`cqf_bench/querycatalog.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/querycatalog.py)
(one `Library` named `BenchSynthea`, whose `define`s are named `Q01`…`Q06`). Every
query is written against **real Synthea codes** at **measured selectivity**, and the
CQL mirrors the Python predicate exactly so engine results can be checked against the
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

The selectivity figures are **measured** on the `tiny` pool, not curated — they
span a continuous spectrum and reproduce comparison design points (the pain code at
~100%; the body-weight threshold near the median). The set deliberately spans
distinct CQL shapes — simple coded existence, a numeric value threshold, a
value-set count, and an intra-patient reference join — while keeping every predicate
**tally-able** so the oracle stays trustworthy.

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

## Conformance scenarios (`CONF###`)

These verify the engine's CQF REST surface and are unaffected by the corpus pivot —
they issue a single request and classify the HTTP status, with no CQL and no expected
answer. For each operation, CQF Bench checks the verbs and addressing forms the IG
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

---

## Legacy: `CAP` construct coverage

The retiring parametric suite isolated one CQL construct per family. This table maps
each construct to the Synthea query that now covers it, so a valid use case is never
silently dropped — the **not yet ported** rows are the explicit backlog for growing
the `Q##` set (they are still exercisable via the legacy `execute.py` while
`cqf_bench/catalog.py` exists).

| Legacy family | CQL construct | Status in the `Q##` set |
| --- | --- | --- |
| CAP01 | Unfiltered retrieve + `Count` (retrieve-cost floor) | **Not yet ported** — no unfiltered-count baseline query yet. |
| CAP02 | Value-set retrieve, membership inside the retrieve | Covered by **Q05** (`Count([Condition: "VS_Dental"])`). |
| CAP03 | Value-set membership as a post-retrieve `where … in` predicate | Logically equivalent to Q05; the predicate-form variant is **not yet ported**. |
| CAP04 | `return` projection (materialize a value per resource) | **Not yet ported**. |
| CAP05 | Tuple populated from another `define` (+ `Coalesce`, nested paths) | **Not yet ported**. |
| CAP06 | `with`-clause semi-join across resources | Covered by **Q06** (Procedure → `reasonReference` → Condition). |
| CAP07 | `without`-clause anti-join | **Not yet ported** (anti-join). |
| CAP08 | Query with `sort by` | **Not yet ported**. |
| CAP09 | Compound predicate with user function + string/temporal ops | Partially — **Q04** covers a numeric value threshold; the compound function predicate is **not yet ported**. |
| CAP10 | `exists` over a filtered set (short-circuit) | Covered by **Q01–Q04** (each is `exists` over a coded / value-thresholded set). |
| CAP11 | `let` binding scoped inside a query | **Not yet ported**. |

For the full historical write-up of each family (CQL, why it's hard, and its
selectivity bands), see the file history of this page and
[`cqf_bench/catalog.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/catalog.py).
