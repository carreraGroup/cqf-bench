---
title: Scenario Catalog
description: Every CQF Bench scenario and what it is intended to test — spec conformance checks and engine stress probes.
---

This is the exhaustive list of scenarios in the reference **TPCQF** suite, with
what each one is intended to test. Scenarios fall into two intents:

- **Conformance (`CONF###`) — CQF specification capabilities.** Does the engine
  implement a given CQF / Clinical Reasoning operation, over a given verb and
  addressing form (type-level vs. instance-level), and return a CQF-conformant
  status code? These are untimed PASS / UNSUPPORTED / WARNING / FAIL checks.
  CONF scenarios are folder-based.
- **Capability + Performance (`CAP###`) — engine stress probes.** Each one
  isolates a single CQL construct and exercises it against the deterministically
  generated shared corpus, to see whether the engine evaluates it *correctly* and
  *how hard it has to work* as data scales. Timed only on correct responses.
  CAP scenarios are defined in code in `cqf_bench/catalog.py`.

For the scoring rules behind these, see [Test Cases](/cqf-bench/concepts/test-cases/),
[Golden Validation](/cqf-bench/concepts/golden-validation/), and
[Results](/cqf-bench/concepts/results/). The editable source of truth for
intent and audit status is `catalog.md` in the repository root.

## Reading this catalog

- **Delivery.** Each capability scenario ships in two delivery forms that share
  identical CQL but differ in how data reaches the engine:
  `-P` (**resident** — data preloaded into the server, with an optional restart
  before timed execution) and `-I` (**inline** — data sent in the request payload
  as a bundle). Comparing `-P` vs. `-I` for the same logic shows how an engine's
  resident-data path compares to its inline-data path.
- **Selectivity bands.** Result-shaping CAP families come in three selectivity
  bands — **L** (low), **M** (medium), and **H** (high) — so the same logic runs
  against predictably different result sizes. Selectivity is baked into the corpus
  design (resource-level within a patient and population-level across patients) and
  sampled by each scenario's predicate; it is not a runtime flag. Unfiltered
  families (count / return all) run over the full generated set without bands.
- **Expected answers.** Each CAP family pairs its CQL with the **exact expected
  answer per archetype**, computed from the corpus design rules in
  `cqf_bench/catalog.py`. `generate.py` materializes the libraries, ValueSets,
  `expected/<id>.yaml`, and inline-data templates from the catalog.
- **Golden validation.** Each `CAP###` scenario asserts that expected answer
  (counts, booleans, list length, sort order). HTTP `200` with a wrong answer is
  **FAIL** / incorrect result — not timed. See
  [Golden Validation](/cqf-bench/concepts/golden-validation/).

---

## Conformance scenarios (`CONF###`)

These verify the engine's CQF REST surface. For each operation, CQF Bench checks
the verbs and addressing forms the IG defines — type-level (`/Resource/$op`) and
instance-level (`/Resource/{id}/$op`), via `GET` and/or `POST`. A `PASS` means the
endpoint is reachable and returns a conformant status; `422` is reported as
`UNSUPPORTED` (the engine doesn't implement that operation), other `4xx` as
`WARNING`, and `5xx`/timeout as `FAIL`.

**Correctness:** CONF scenarios do not use golden result validators — they only
check HTTP class.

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

## Capability + performance scenarios (`CAP###`)

CAP scenarios are defined in code in `cqf_bench/catalog.py` — not as folders. Each
**family** isolates one CQL construct: the point is not breadth of CQL in a single
query but a clean, comparable probe — change one thing, measure correctness and
cost. There are **11 families**. The result-shaping families (CAP02, CAP03, CAP04)
each come in three selectivity **bands** — **L**, **M**, **H** — which expands the
result-shaping families to **33 banded scenarios**. Every scenario runs in both
delivery forms, `-P` (resident) and `-I` (inline), except CAP11, which is inline
only. Scenario ids take the shape `<family>-<band>-<delivery>` (e.g. `CAP02-H-P`)
or `<family>-<delivery>` for unbanded families (e.g. `CAP06-P`).

Each family pairs its CQL with the **exact expected answer per archetype**,
computed directly from the corpus design rules in `cqf_bench/catalog.py`.
`generate.py` materializes the libraries, ValueSets, `expected/<id>.yaml`, and
inline-data templates from the catalog. A `200` with a wrong answer is **FAIL** —
not timed.

### CAP01 — Count retrieve all of one resource

```cql
define "CountAll": Count([Condition])
```

**Tests:** an unfiltered retrieve of every resource of a type, then an aggregate
`Count`. **Why it's hard:** this is the floor for retrieve cost — the engine must
materialize and model-map every `Condition`, with no filtering to amortize. Use it
as the baseline the filtered families are compared against. Unbanded.

### CAP02 — Retrieve based on valueset (L / M / H)

```cql
define "CountMed": Count([Condition: "VS Med"])
```

**Tests:** a terminology-filtered retrieve, with valueset membership expressed
inside the retrieve (`[Condition: "VS …"]`). **Why it's hard:** the engine must
resolve and expand the valueset and apply code membership during retrieval, and
ideally push the filter into the retrieve rather than fetching everything first.
Banded L/M/H by the selectivity of the targeted valueset.

### CAP03 — Valueset retrieve plus valueset predicate (L / M / H)

```cql
define "WhereMed": Count([Condition] C where C.code in "VS Med")
```

**Tests:** the *same logical result* as CAP02, but written as a post-retrieve
`where … in "VS …"` predicate instead of a typed retrieve. **Why it's hard:** it
reveals optimization differences — a naive engine retrieves all conditions and
filters in memory, while an optimizing engine recognizes the predicate is
equivalent to a filtered retrieve. **Comparing CAP02 vs. CAP03** at the same band
on the same engine is the interesting signal.

### CAP04 — Resource return projection (L / M / H)

```cql
define "ReturnMed": [Condition: "VS Med"] C return C.id.value
```

**Tests:** a `return` projection that materializes a value per resource rather
than aggregating. **Why it's hard:** unlike the `Count` families, the engine must
build and serialize a full result list, so response size feeds directly into
latency. Banded L/M/H.

### CAP05 — Tuple populated from another define

```cql
define "BaseMed": [Condition: "VS Med"]
define "TupleFromBase":
  Count("BaseMed" C return { id: Coalesce(C.id, ''), code: Coalesce(C.code.coding[0].code, '') })
```

**Tests:** one define consuming another define's result, plus tuple construction
with `Coalesce` and nested path navigation (`code.coding[0].code`). **Why it's
hard:** it exercises the define dependency graph together with structured-value
construction and null-safe accessors. Unbanded.

### CAP06 — Retrieve with `with`-clause join

```cql
define "WithJoin":
  Count([Condition] C
    with [Observation] O
      such that O.subject.reference.value = 'Patient/' + Patient.id.value
        and O.status.value = 'final'
        and O.code.coding[0].code = C.code.coding[0].code)
```

**Tests:** a correlated semi-join between `Condition` and `Observation` on subject
and code. **Why it's hard:** without optimization the cost is roughly
|Condition| × |Observation| per patient. It probes join evaluation strategy, and is
where engines with naive nested iteration show their cost most clearly. Unbanded.

### CAP07 — Retrieve with `without`-clause join

```cql
define "WithoutJoin":
  Count([Condition] C
    without [Observation] O
      such that O.subject.reference.value = 'Patient/' + Patient.id.value
        and O.status.value = 'cancelled'
        and O.code.coding[0].code = C.code.coding[0].code)
```

**Tests:** an anti-join — conditions with **no** matching cancelled observation.
**Why it's hard:** negation is harder to optimize than the semi-join in CAP06; the
engine must prove absence across the correlated set rather than stop at the first
match. Comparing CAP06 vs. CAP07 isolates semi-join vs. anti-join cost. Unbanded.

### CAP08 — Query with sort

```cql
define "SortedMed": [Condition: "VS Med"] C sort by id.value
```

**Tests:** a retrieve followed by `sort by` on a discriminating key (`id.value`).
**Why it's hard:** it exercises the engine's sort path and stable-ordering behavior
over a result list — separate machinery from filtering and aggregation, and a
common source of cost on large result sets. Unbanded.

### CAP09 — Compound predicate with function calls

```cql
define function "ComplexMatch"(C Condition):
  C.recordedDate is not null
    and StartsWith(ToString(C.recordedDate), '2024')
    and exists(C.clinicalStatus.coding CS where CS.code = 'active')
    and Length(Coalesce(C.id, '')) > 5
    and C.code in "VS High"
define "CompoundCount": Count([Condition] C where "ComplexMatch"(C))
```

**Tests:** a user-defined function invoked per row inside a `where`, combining null
checks, string/temporal handling (`ToString`, `StartsWith`), a nested `exists`,
`Length`/`Coalesce`, and valueset membership. **Why it's hard:** it stresses per-row
function-call overhead and breadth of the engine's function library at once — the
most computationally demanding predicate in the suite. Unbanded.

### CAP10 — Existence over a filtered set

```cql
define "ExistsHigh": exists([Condition: "VS High"])
```

**Tests:** existence over a filtered set. **Why it's hard:** the correct, efficient
behavior is to short-circuit at the first match; a naive engine materializes the
whole filtered set before answering. Unbanded.

### CAP11 — `let` expression (inline only)

```cql
define "LetNonNullId":
  Count([Condition] C let CId: C.id where CId is not null)
```

**Tests:** a `let` binding scoped inside a query, followed by a null filter and
count. **Why it's hard:** it exercises query-scoped variable binding and evaluation
order — a correctness probe for `let` handling more than a heavy performance load.
The inline body carries an edge slot (a `Condition` with no `id`) so the null
filter has something to exclude. Inline (`-I`) only; unbanded.

---

## Coverage at a glance

| Construct | Family | Bands | Compare against |
| --- | --- | --- | --- |
| Unfiltered retrieve + count | CAP01 | — | Baseline for all others |
| Valueset retrieve | CAP02 | L/M/H | CAP03 (predicate form) |
| Valueset predicate | CAP03 | L/M/H | CAP02 (retrieve form) |
| Return projection | CAP04 | L/M/H | CAP01 (count vs. materialize) |
| Define-to-define + tuples | CAP05 | — | — |
| Semi-join (`with`) | CAP06 | — | CAP07 (anti-join) |
| Anti-join (`without`) | CAP07 | — | CAP06 (semi-join) |
| Sort | CAP08 | — | — |
| Compound predicate + functions | CAP09 | — | — |
| `exists` short-circuit | CAP10 | — | CAP02 (count vs. exists) |
| `let` binding | CAP11 | — | — |

Each family runs as both resident (`-P`) and inline (`-I`) — except CAP11, inline
only — so you can compare an engine's resident-data path against its inline-data
path. The expected answer for every scenario is computed per archetype in
`cqf_bench/catalog.py`.
