# Test catalog

CQF Bench has **three test families**, each answering a different question. They are named,
scoped, and executed independently.

| Family | Question it answers | Source | Runner |
|---|---|---|---|
| **`Q##`** | Does the engine evaluate CQL **capability** correctly (and how fast)? | Novel, CQF-Bench-authored, Synthea-native (TPC-style `Q` numbering) | `scripts/execute_synthea.py` |
| **`BZX###`** | Does the engine reproduce a **reference implementation's** answers? | Blaze's own `$evaluate-measure` integration tests (Apache-2.0, provenance-pinned) | `scripts/execute_bzx.py` |
| **`CONF###`** | Does the engine **expose the REST operations** at all? | CQF / Clinical Reasoning endpoint conformance probes | `scripts/execute_conf.py` |

`Q##` and `BZX###` are CQL correctness (checked against the frozen tally answer key and Blaze's
published counts, respectively). `CONF###` is orthogonal — a framework you can't reach over REST
can't be benchmarked at all, so knowing *which operations an engine serves* is its own signal.

## Q## — novel CQL capability (CQF Bench)

Synthea-native queries over real codes at measured selectivity, checked per patient
(`Library/$evaluate`) and whole-cohort (`Measure/$evaluate-measure`) against the tally. Defined
in [`cqf_bench/querycatalog.py`](../cqf_bench/querycatalog.py) (CQL) and
[`cqf_bench/answerkey.py`](../cqf_bench/answerkey.py) (the independent Python oracle). Selectivity
is the patient-level prevalence in the shipped `tiny` pool.

| id | CQL operator exercised | selectivity | result | novel vs Blaze |
|---|---|---:|---|:-:|
| Q01 | retrieve by code + `exists` (LOINC) | ~100% | boolean | |
| Q02 | retrieve by code + `exists` (SNOMED) | ~78% | boolean | |
| Q03 | retrieve by code + `exists` (SNOMED) | ~44% | boolean | |
| Q04 | `where` + Quantity value threshold | ~8% | boolean | |
| Q05 | retrieve by ValueSet + `Count` | ~87% | count | |
| Q06 | reference **semi-join** (`with … such that`) | ~87% | boolean | |
| Q07 | reference **anti-join** (`without … such that`) | ~59% | boolean | ✓ |
| Q08 | **compound predicate** (value threshold `and` status) | ~82% | boolean | ✓ |
| Q09 | **aggregate threshold** (`Count(...) >= N`) | ~49% | boolean | ✓ |

The `Q##` namespace is where CQF Bench's own capability coverage lives and is meant to grow;
Q07–Q09 cover operators (anti-join, compound `where`, aggregate) that the Blaze/BZX set doesn't
exercise. Both HAPI CQF Ruler and Mercury agree with the tally on all nine.

## BZX### — Blaze-derived correctness anchors

Byte-for-byte imports of Blaze's own evaluate-measure fixtures, run with fresh-engine-state
isolation and checked against Blaze's published `first_population_count`. See
[`bench/scenarios/blaze-derived/`](../bench/scenarios/blaze-derived) (each fixture pins its
upstream revision + license).

| id | fixture | features | Blaze count |
|---|---|---|---:|
| BZX001 | Primitive gender and data-absent-reason extension | primitive-elements, extensions, null-semantics | 2 |
| BZX002 | Specimen context and BMI quantity | specimen-context, quantity, resource-retrieve | 1 |
| BZX003 | Procedure to Condition relationship join | with-clause, reference-join | 1 |
| BZX004 | Incompatible quantity handling | quantity, ucum, incompatible-units | 1 |
| BZX005 | Diagnosis and encounter temporal relationship | temporal, condition, encounter, interval | 2 |
| BZX006 | Choice date extraction and between | choice-types, date, between | 1 |
| BZX007 | Sort with missing onset values | sort, missing-data, stratifier | 1 |
| BZX008 | Observation components and typed quantities | observation-component, ofType, ucum | 1 |
| BZX009 | Primitive code membership in a ValueSet | valueset, membership, primitive-code | 1 |
| BZX010 | Encounter interval during measurement period | encounter, interval, during | 2 |

Mercury reproduces all 10 (after the CQL fixes surfaced by this suite). BZX is correctness-only —
latency is not comparable because setup (bundle load) is outside any timed window.

## CONF### — REST endpoint conformance

40 probes under [`bench/scenarios/tpcqf/CONF*/`](../bench/scenarios/tpcqf), one request each,
classified by HTTP status into **success** (2xx) / **unsupported** (422) / **warning** (other 4xx)
/ **fail** (5xx). `UNSUPPORTED` counts as a pass (a clean decline is informative). Covered
operations: `/metadata`, `Library/$evaluate`, `Library/$data-requirements`,
`Measure/$evaluate-measure`, `$care-gaps`, `$collect-data`, `$submit-data`,
`PlanDefinition/$apply`, `ActivityDefinition/$apply` — each in GET / POST / instance variants.

Caveat: many probes reference placeholder resources (e.g. `Measure/Test`), so a *working*
endpoint with no such resource returns 404 (warning). The buckets characterize *how an endpoint
responds*, not merely whether the path exists.

## Operational note: recompilation on query-set change

When the CQL query set changes, engines must recompile the library:
- **Mercury** recompiles on every `PUT Library/{id}` (verified), and `execute_synthea --reset-cache`
  (→ `POST /cqf/$clear-cache`) forces a clean slate.
- **HAPI CQF Ruler** caches compiled ELM keyed by library **version**; a same-version re-`PUT`
  with changed CQL is *not* recompiled (evaluating a new define returns "Could not resolve
  expression reference"). Bump the library version or restart the server to pick up changes.
