---
title: Golden Validation
description: How CQF Bench proves CQL results are correct — an independent tally oracle plus a cross-engine differential check.
---

**Golden validation** is CQF Bench's name for asserting the **correct answer** of a
query, not only that the server returned HTTP 200.

A timed **PASS** on a `Q##` query requires:

1. An HTTP success status, and
2. The engine's value matching the **tally** answer key for **every** exercised
   patient.

If the engine returns `200` with the wrong boolean or count for any patient, the
query is **FAIL** with a disagreement note (`got X want Y`) — and **no latency is
recorded** for that request. Performance numbers are only meaningful when the answer
is right.

This is the same idea as benchmark suites like TPC-H: realistic data, a known correct
result, and a scoring rule that rejects wrong answers.

## The tally oracle

The answer key does not come from the engine — it is computed independently from the
data. `cqf_bench/answerkey.py` makes **one streaming pass** over the reference pool
and, for each query, records:

- `per_patient` — `{pool patient id → value}`, the ground truth for per-patient
  `Library/$evaluate`.
- `population_count` — the number of qualifying patients, which composes K× at scale.

These values are computed in Python (the **tally**). Query predicates are
deliberately kept **tally-able** — membership, value thresholds, simple intra-patient
reference joins — so the second implementation stays simple enough to trust. The
tally is frozen into `answer-key.json` alongside the pool.

## Composability — verified once, trusted at scale

Because the tiling expander is deterministic and predicate-preserving, a query's
answer for a tiled patient equals its pool source's answer, and the population count
scales exactly:

```
answer(k · pool) == k · answer(pool)
```

So the tally computed once over the small pool is the exact oracle at **any** scale —
the same "validate at scale factor 1, trust the generator" principle TPC-H uses. See
[Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/).

## The cross-engine differential

The tally is the oracle; the **differential** check is the second, independent path.
`execute_synthea.py` requires an engine to agree with the tally on every patient, so
with ≥2 engines run, all passing engines necessarily agree with each other. A
disagreement is adjudicated and becomes a pinned finding — something a single-engine
benchmark (which reports whatever hit count its one engine produced) structurally
cannot do.

This also pins semantic precision: where CQL is under-specified (null handling,
`~` vs `=`, terminology matching), a differential disagreement means a real defect,
not spec ambiguity.

## What golden validation does not cover

- **Conformance (`CONF###`)** — wire-level HTTP checks only; there is no CQL and no
  expected answer, just status-code classification. See
  [Test Cases](/cqf-bench/concepts/test-cases/#conformance-conf).
- **Cross-engine JSON shape differences** — the runner normalizes common `$evaluate`
  `Parameters` patterns; engine adapters may reshape responses.
- **Certification** — golden validation is a reproducible measurement harness, not
  an official CQF conformance certificate.

## Related

- [Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/) — the pool, the expander, and the answer key
- [Test Cases](/cqf-bench/concepts/test-cases/) — check kinds and where they're defined
- [Scenario Catalog](/cqf-bench/reference/scenario-catalog/) — the query set and its expectations
- [Results](/cqf-bench/concepts/results/) — how disagreements appear in reports
