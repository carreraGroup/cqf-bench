---
title: Specification
description: CQF Bench is an engine-neutral open standard — the corpus, query set, answer-key format, and run rules any party can implement, reproduce, and criticize independently.
---

CQF Bench is not just a tool; it is a **specification** any party can implement, run, and
reproduce without trusting anything bespoke. The data comes from a community-standard
generator (Synthea), the correctness oracle is a transparent tally anyone can re-derive, and
every result must be cross-checked by at least two independent engines.

The normative document lives in the repository:
[**`docs/CQL_BENCHMARK_SPEC.md`**](https://github.com/carreraGroup/cqf-bench/blob/master/docs/CQL_BENCHMARK_SPEC.md).
This page summarizes it; the repository copy is authoritative.

:::note
The spec is at **Draft 0.1** — usable and stable enough to build against, but still open to
revision. The spec, the query set, the pool layout, and the answer-key format each carry an
independent version tag, and a conforming result cites all four.
:::

## What the standard defines

- **Corpus** — a seeded [Synthea reference pool](/cqf-bench/concepts/synthea-corpus/) with a
  pinned generator version, expanded to any scale by a **deterministic tiling** expander.
  Four invariants (identity tile, id uniqueness, referential consistency, predicate
  invariance) guarantee the composability identity `answer(k·pool) == k·answer(pool)`, so an
  answer key computed once over the small pool holds at every scale.
- **Query set** — two families:
  [`Q##`](/cqf-bench/reference/scenario-catalog/) and `CONF###` (REST endpoint conformance).
  The `Q##` namespace has two execution styles: `Q01`–`Q09` are **pool-backed** — novel
  CQL-capability queries against real Synthea codes, checked against the tally oracle, with
  predicates constrained to be *tally-able* so the oracle stays auditable — and `Q10`–`Q19`
  are **fixture-backed** anchors, self-contained bundles checked against a published
  population count on a fresh engine. The normative reference set is the pool-backed
  `Q01`–`Q09`.
- **Answer key** — a versioned artifact (`tally-v1`) giving each query's `population_count` and
  per-patient value over the pool, plus the pool hash it was computed against. Scaled
  expectations are *derived* (`k ×`), never recomputed.
- **Run rules** — two workloads (per-patient `Library/$evaluate` and population
  `Measure/$evaluate-measure`), a correctness gate (latency credited only on an exact match),
  a ≥2-engine differential requirement, `UNSUPPORTED` semantics for missing capabilities, and
  state isolation.
- **Disclosure** — a published result must state the pool identity and scale, the answer-key
  version, the exact queries run, the System Under Test and its limits, and **every query's
  outcome** — including the ones an engine failed or could not support. Silently omitting
  unfavorable results is out of conformance.

## Conformance levels

- **Level 1 — Correctness.** Runs the pool-backed reference set `Q01`–`Q09` in at least one workload, gates
  latency on correctness, and discloses the required fields.
- **Level 2 — Comparison.** Level 1 plus the ≥2-engine differential and both workloads where
  supported — credible cross-engine numbers.
- **Level 3 — Anchored.** Level 2 plus the fixture-backed anchors `Q10`–`Q19` reproduced
  against their published population counts, tying results to independent prior art.

## Governance and neutrality

The standard aims to become a shared, vendor-neutral benchmark, not one project's artifact.
Every published pool, answer key, and query set is content-addressed (SHA-256) so anyone can
fetch the identical inputs and re-run. New queries are additive and existing query ids are
stable. The maintainers intend to propose a neutral home once there is multi-implementation
adoption; until then the reference repository is the coordination point, and any party may
fork, run, and publish independently.

See also: [Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/),
[Test Catalog](/cqf-bench/reference/scenario-catalog/),
[Golden Validation](/cqf-bench/concepts/golden-validation/), and
[Publish Results](/cqf-bench/guides/publish-results/).
