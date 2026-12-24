# Test catalog

CQF Bench has **two test families**, each answering a different question. They are named,
scoped, and executed independently.

| Family | Question it answers | Runner |
|---|---|---|
| **`Q##`** | Does the engine evaluate CQL **capability** correctly (and how fast)? | `scripts/execute_synthea.py` (Q01–Q09), `scripts/execute_fixtures.py` (Q10–Q19) |
| **`CONF###`** | Does the engine **expose the REST operations** at all? | `scripts/execute_conf.py` |

`Q##` is one namespace for CQL correctness, with two execution styles:

- **Q01–Q09 (pool-backed)** — run over the shipped Synthea pool by `scripts/execute_synthea.py`
  and checked against the Python tally oracle plus a ≥2-engine differential.
- **Q10–Q19 (fixture-backed)** — each is a self-contained FHIR transaction bundle plus its own
  CQL, run by `scripts/execute_fixtures.py` against a published expected population count.

`CONF###` is orthogonal — it tests the REST framework, **not** CQL capability. A framework you
can't reach over REST can't be benchmarked at all, so knowing *which operations an engine serves*
is its own signal.

## Q01–Q09 — pool-backed CQL capability

Synthea-native queries over real codes at measured selectivity, checked per patient
(`Library/$evaluate`) and whole-cohort (`Measure/$evaluate-measure`) against the tally. Defined
in [`cqf_bench/querycatalog.py`](../cqf_bench/querycatalog.py) (CQL) and
[`cqf_bench/answerkey.py`](../cqf_bench/answerkey.py) (the independent Python oracle). Selectivity
is the patient-level prevalence in the shipped `tiny` pool.

| id | CQL operator exercised | selectivity | result | novel operator |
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

This is where CQF Bench's own capability coverage lives and is meant to grow; Q07–Q09 cover
operators (anti-join, compound `where`, aggregate) that the fixture-backed set doesn't exercise.
Both HAPI CQF Ruler and Mercury agree with the tally on all nine.

## Q10–Q19 — fixture-backed correctness anchors

Self-contained FHIR transaction bundles, each with its own CQL and an expected
`first_population_count`, run with fresh-engine-state isolation. See
[`bench/scenarios/blaze-derived/`](../bench/scenarios/blaze-derived) (each fixture pins its
upstream repository, revision, source paths, and license).

These fixtures were originally derived from the [Blaze](https://github.com/samply/blaze) project's
`$evaluate-measure` integration-test suite — with thanks to the Blaze maintainers for making them
available. Because the expected counts come from an independent, separately-maintained engine,
agreement is strong **external evidence** rather than self-consistency.

| id | fixture | features | expected count |
|---|---|---|---:|
| Q10 | Primitive gender and data-absent-reason extension | primitive-elements, extensions, null-semantics | 2 |
| Q11 | Specimen context and BMI quantity | specimen-context, quantity, resource-retrieve | 1 |
| Q12 | Procedure to Condition relationship join | with-clause, reference-join | 1 |
| Q13 | Incompatible quantity handling | quantity, ucum, incompatible-units, null-semantics | 1 |
| Q14 | Diagnosis and encounter temporal relationship | temporal, interval | 2 |
| Q15 | Choice date extraction and between | choice-types, date, between, temporal | 1 |
| Q16 | Sort with missing onset values | sort, missing-data, choice-types, stratifier | 1 |
| Q17 | Observation components and typed quantities | observation-component, ofType, quantity, ucum | 1 |
| Q18 | Primitive code membership in a ValueSet | valueset, membership, primitive-code | 1 |
| Q19 | Encounter interval during measurement period | encounter, interval, during, measurement-period | 2 |

Mercury reproduces all 10 (after the CQL fixes surfaced by this suite). These fixtures reuse ids
(`Patient/0`, `Measure/0`), so they need fresh engine state per fixture — point
`scripts/execute_fixtures.py` at a dedicated, empty engine, not one loaded with a pool. They are
correctness-only: latency is not comparable because setup (bundle load) is outside any timed
window.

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
