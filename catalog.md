# CQF Bench Scenario Catalog

This catalog is the editable source of truth for scenario intent and audit status.

## How to use this file

- Update `Name`/intent as tests evolve.
- During audits, set `Audit Status` and `Last Audit`.
- Keep CONF ids aligned with `bench/scenarios/tpcqf/suite.yaml`; keep CAP families
  aligned with `cqf_bench/catalog.py`.

Audit status vocabulary: `Not Audited`, `Pass`, `Needs Work`, `Deprecated`.

## Conformance Tests (CONF###)

Purpose: strict endpoint/verb conformance checks for CQF IG operation families. Untimed red/green checks based on expected HTTP outcomes.

**Scope (wire only):** CONF scenarios probe a route/verb and are classified by HTTP status; they do **not** validate evaluation results. Audit status here means route/verb HTTP policy review, not clinical correctness. Each is a folder `scenario.yaml` (`id`, `name`, `method`, `path`, optional `query`/`payload`, `expected_http`).

| ID | Name | Endpoint | Verb | Intent | Audit Status | Last Audit | Notes |
|---|---|---|---|---|---|---|---|
| CONF001 | GET /metadata conformance | `/metadata` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF002 | GET /$cql conformance | `/$cql` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF003 | POST /$cql conformance | `/$cql` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF010 | GET /Library/$evaluate conformance | `/Library/$evaluate` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF011 | POST /Library/$evaluate conformance | `/Library/$evaluate` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF012 | POST /Library/{id}/$evaluate conformance | `/Library/BenchCONF012/$evaluate` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF013 | GET /Library/$data-requirements conformance | `/Library/$data-requirements` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF014 | POST /Library/$data-requirements conformance | `/Library/$data-requirements` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF015 | GET /Library/{id}/$data-requirements conformance | `/Library/BenchCONF015/$data-requirements` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF016 | POST /Library/{id}/$data-requirements conformance | `/Library/BenchCONF016/$data-requirements` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF020 | GET /Measure/$evaluate-measure conformance | `/Measure/$evaluate-measure` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF021 | POST /Measure/$evaluate-measure conformance | `/Measure/$evaluate-measure` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF022 | GET /Measure/{id}/$evaluate-measure conformance | `/Measure/Test/$evaluate-measure` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF023 | POST /Measure/{id}/$evaluate-measure conformance | `/Measure/Test/$evaluate-measure` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF030 | POST /Measure/$care-gaps conformance | `/Measure/$care-gaps` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF031 | POST /Measure/{id}/$care-gaps conformance | `/Measure/Test/$care-gaps` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF032 | POST /Measure/$collect-data conformance | `/Measure/$collect-data` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF033 | POST /Measure/{id}/$collect-data conformance | `/Measure/Test/$collect-data` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF034 | POST /Measure/$submit-data conformance | `/Measure/$submit-data` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF035 | POST /Measure/{id}/$submit-data conformance | `/Measure/Test/$submit-data` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF036 | GET /Measure/$data-requirements conformance | `/Measure/$data-requirements` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF037 | POST /Measure/$data-requirements conformance | `/Measure/$data-requirements` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF038 | GET /Measure/{id}/$data-requirements conformance | `/Measure/Test/$data-requirements` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF039 | POST /Measure/{id}/$data-requirements conformance | `/Measure/Test/$data-requirements` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF040 | GET /PlanDefinition/$apply conformance | `/PlanDefinition/$apply` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF041 | POST /PlanDefinition/$apply conformance | `/PlanDefinition/$apply` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF042 | GET /PlanDefinition/{id}/$apply conformance | `/PlanDefinition/Test/$apply` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF043 | POST /PlanDefinition/{id}/$apply conformance | `/PlanDefinition/Test/$apply` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF044 | GET /PlanDefinition/$package conformance | `/PlanDefinition/$package` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF045 | POST /PlanDefinition/$package conformance | `/PlanDefinition/$package` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF046 | GET /PlanDefinition/{id}/$package conformance | `/PlanDefinition/Test/$package` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF047 | POST /PlanDefinition/{id}/$package conformance | `/PlanDefinition/Test/$package` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF048 | GET /PlanDefinition/$data-requirements conformance | `/PlanDefinition/$data-requirements` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF049 | POST /PlanDefinition/$data-requirements conformance | `/PlanDefinition/$data-requirements` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF050 | GET /PlanDefinition/{id}/$data-requirements conformance | `/PlanDefinition/Test/$data-requirements` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF051 | POST /PlanDefinition/{id}/$data-requirements conformance | `/PlanDefinition/Test/$data-requirements` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF060 | GET /ActivityDefinition/$apply conformance | `/ActivityDefinition/$apply` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF061 | POST /ActivityDefinition/$apply conformance | `/ActivityDefinition/$apply` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF062 | GET /ActivityDefinition/{id}/$apply conformance | `/ActivityDefinition/Test/$apply` | `GET` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |
| CONF063 | POST /ActivityDefinition/{id}/$apply conformance | `/ActivityDefinition/Test/$apply` | `POST` | Verify endpoint/verb is reachable and returns a CQF-conformant status code. | Audited | 2026-03-11 |  |

## Capability + Performance Tests (CAP###)

Purpose: data-backed CQL capability and performance checks. Timed only on PASS (2xx **and** the returned value exactly equals the expected answer for the patient's archetype).

**Definition:** CAP families are defined in code in `cqf_bench/catalog.py` (one CQL library per family). Result-shaping families carry **L/M/H** selectivity bands (separate defines in the same library); each family is delivered **resident (`-P`)** and **inline (`-I`)** — 33 scenarios total. Scenario ids are `<family>[-<band>]-<delivery>` (e.g. `CAP01-P`, `CAP02-H-P`, `CAP11-I`). The **exact expected answer per archetype** (`pL/pM/pH/pOUT`) is computed from the corpus design rules and written by `generate.py` to `expected/<id>.yaml` — no per-scenario data files or mutators.

| Family | Name | Result | Bands | Delivery | Audit Status | Last Audit |
|---|---|---|---|---|---|---|
| CAP01 | Count retrieve all of one resource | count | — | `-P`, `-I` | Audited | 2026-03-11 |
| CAP02 | Count filtered by ValueSet | count | L/M/H | `-P`, `-I` | Audited | 2026-03-11 |
| CAP03 | Where-predicate count | count | L/M/H | `-P`, `-I` | Audited | 2026-03-11 |
| CAP04 | Resource return projection (list) | list | L/M/H | `-P`, `-I` | Audited | 2026-03-11 |
| CAP05 | Tuple populated from another define | count | — | `-P`, `-I` | Audited | 2026-03-11 |
| CAP06 | Retrieve with `with`-clause join (semi-join) | count | — | `-P`, `-I` | Audited | 2026-03-11 |
| CAP07 | Retrieve with `without`-clause join (anti-join) | count | — | `-P`, `-I` | Audited | 2026-03-11 |
| CAP08 | Query with sort (list) | list | — | `-P`, `-I` | Audited | 2026-03-11 |
| CAP09 | Compound predicate with function calls | count | — | `-P`, `-I` | Audited | 2026-03-11 |
| CAP10 | Many returned results with `exists` | boolean | — | `-P`, `-I` | Audited | 2026-03-11 |
| CAP11 | `let` expression over non-null ids | count | — | `-I` only | Audited | 2026-03-11 |

CAP11 is inline-only: its body carries an inline edge slot (a Condition with no
`id`) that the resident corpus does not contain.

## Optional Audit Checklist (per family)

- The CQL in `cqf_bench/catalog.py` matches the stated intent.
- The per-archetype expected answers in `archetype_expected()` are exact and are
  re-derived independently by `tests/test_corpus_generation.py`.
- Resident (`-P`) and inline (`-I`) deliveries both return the expected value.
- FAIL results (wrong value or non-2xx) are excluded from timing; PASS results
  include timing.
