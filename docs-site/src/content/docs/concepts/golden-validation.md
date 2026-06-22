---
title: Golden Validation
description: How CQF Bench proves CQL results are correct — not just that the HTTP call succeeded.
---

**Golden validation** is CQF Bench's name for asserting the **expected answer** of a
capability scenario, not only that the server returned HTTP 200.

A timed **PASS** on a `CAP###` row requires:

1. An HTTP status in the scenario's `success` policy (usually `200`), and
2. The engine returning the **exact expected answer** for that scenario.

If the engine returns `200` with the wrong count, boolean, or list length, the row is
**FAIL** with an **incorrect result** note — and **no latency is recorded** for that
request. Performance numbers are only meaningful when the answer is right.

This is the same idea as benchmark suites like TPC-H: fixed data, a known correct
result, and a scoring rule that rejects wrong answers.

## How the golden answer is derived

Every capability scenario evaluates against the one **shared, deterministic corpus**
that `generate.py` builds. Because every resource attribute is a deterministic
function of a per-resource rank, the answer a correct engine must return is known
exactly — there is nothing random to reconcile.

Expected answers are **derived in code** in `cqf_bench/catalog.py`, **per archetype**,
straight from the corpus design rules, and written to `expected/<id>.yaml` during
generation. The population is heterogeneous — four archetypes (`pL`/`pM`/`pH`/`pOUT`,
roughly 20% of patients qualifying nothing) — so the expected answer is recorded per
archetype rather than as a single global number.

CQL runs in **`context Patient`**, so the counts and booleans being checked are **per
patient**, evaluated against that patient's `D` Conditions + `D` Observations
(default `D = 100`).

## Selectivity is baked in, not asserted at runtime

The corpus varies along two banded (20/50/80) axes — resource-level (within a
patient) and population-level (across patients). Result-shaping CAP families carry
L/M/H bands that target those axes. Selectivity is therefore a property of the data
design and each scenario's predicate; the **exact** expected answer for every band
falls out of the design rules, which is what `expected/<id>.yaml` records.

## The independent verifier

The generator does not grade its own homework. `tests/test_corpus_generation.py`
**re-derives every expectation from the materialized corpus bytes** and checks it
against `expected/<id>.yaml`. If the generator and the independent verifier disagree
about what the corpus contains, the test fails — so a scenario's golden answer is
confirmed by two independent paths before it is ever used to score an engine.

## What golden validation does not cover

- **Conformance (`CONF###`)** — wire-level HTTP checks only; there is no CQL and no
  expected answer, just status-code classification. See
  [Test Cases](/cqf-bench/concepts/test-cases/#conformance-conf).
- **Cross-engine JSON shape differences** — the comparison targets common `$evaluate`
  `Parameters` patterns; engine adapters may normalize responses.
- **Certification** — golden validation is a reproducible measurement harness, not
  an official CQF conformance certificate.

## Related

- [Test Cases](/cqf-bench/concepts/test-cases/) — scenario kinds and where they're defined
- [Scenario Catalog](/cqf-bench/reference/scenario-catalog/) — per-scenario golden expectations
- [Results](/cqf-bench/concepts/results/) — incorrect-result failures in reports
