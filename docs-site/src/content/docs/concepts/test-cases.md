---
title: Test Cases
description: The two scenario kinds — conformance and capability+performance — and how each is defined and scored.
---

A **test case** (scenario) is a single check. Scenarios come in two kinds, defined
in two different places.

:::tip
For the full, scenario-by-scenario list of what every check is intended to test —
all `CONF###` spec-conformance checks and all `CAP###` engine stress probes — see
the [Scenario Catalog](/cqf-bench/reference/scenario-catalog/).
:::

## Conformance (`CONF###`)

**Purpose:** verify that an engine's CQF REST operation/verb is reachable and
returns a CQF-conformant status code. These are untimed red/green checks.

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

## Capability + Performance (`CAP###-P` / `CAP###-I`)

**Purpose:** data-backed CQL capability and performance. Does the CQL produce the
correct result, and how fast?

**Where defined:** in code, in `cqf_bench/catalog.py` — not in folders. The catalog
declares **11 CAP families**: count, terminology/valueset retrieve, where-predicate,
projection, tuple, `with`-join (semi-join), `without`-join (anti-join), sort,
compound predicate, `exists`, and `let`. The result-shaping families carry **L/M/H
selectivity bands**, which expands the set to **33 scenarios**, each available in
two deliveries:

- **`-P` (Resident):** data is loaded into the server first, then evaluated against
  that resident data with `GET /Library/{lib}/$evaluate`.
- **`-I` (Inline):** data is sent in the request payload as a `Parameters` body
  carrying a data `Bundle`.

Each catalog scenario pairs a CQL library with the **exact expected answer per
archetype**, computed from the corpus design rules. `generate.py` materializes the
catalog into:

- `libraries/` — base64-encoded CQL,
- `valuesets/` — terminology used by retrieve scenarios,
- `expected/<id>.yaml` — the exact expected answer per archetype,
- per-archetype `inline-data/` templates for the `-I` delivery.

**Scoring:**

- `PASS` — expected HTTP outcome **and** the engine returns the **exact expected
  answer** for the scenario (see
  [Golden Validation](/cqf-bench/concepts/golden-validation/)).
- `FAIL` — error status, an unsupported status for that scenario, or a correctness
  mismatch (wrong count, boolean, list length, etc., even when HTTP is `200`).

**Timing:** recorded **only** for PASS requests. Failed requests are excluded from
latency percentiles. A fast wrong answer never receives a latency number.

The CAP catalog exercises representative CQL constructs: counting retrieves,
valueset retrieves and predicates, return projections, tuples populated from other
defines, `with` / `without` join clauses, sorts, compound predicates, `exists`, and
`let` expressions — each in both resident and inline deliveries, across the
selectivity bands where result shaping applies.

## CQL and the corpus

Capability CQL runs in **`context Patient`**, so counts and booleans are **per
patient**, not totals across the whole server. Every scenario evaluates against the
one **shared, deterministic corpus** (TPC-H style) that `generate.py` builds: per
patient, `D` Conditions + `D` Observations (default `D = 100`), with every attribute
a deterministic function of a per-resource rank so counts are exact and
scale-invariant. The population is heterogeneous — four archetypes (`pL`/`pM`/`pH`/
`pOUT`, ~20% qualifying nothing) — which is why expected answers are recorded per
archetype. See [Golden Validation](/cqf-bench/concepts/golden-validation/) for how
those answers are derived.

## Selectivity and result shaping

Selectivity is a property of the corpus design, not a runtime flag. The data varies
along two banded (20/50/80) axes — resource-level (within a patient) and
population-level (across patients) — and a result-shaping CAP family's L/M/H bands
target those bands directly. Because the data is deterministic, the expected answer
for each band is known exactly and asserted on every run.
