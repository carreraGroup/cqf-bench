# Blaze-derived CQL measure fixtures — `Q10`–`Q19`

This directory holds the **fixture-backed** half of the query set: `Q10`–`Q19`.
They are a curated, correctness-focused subset of the Apache-2.0
[Blaze](https://github.com/samply/blaze) `Measure/$evaluate-measure` integration
tests, contributed to the same `Q` namespace as the pool-backed `Q01`–`Q09`. They
are compact edge cases with asserted population results — not a Blaze performance
benchmark.

**With thanks to the Blaze maintainers** for developing and openly publishing these
fixtures. Because each expected count comes from an independent, separately
maintained engine, an engine agreeing with them is strong external evidence rather
than self-consistency.

## Why these run separately

`Q01`–`Q09` are pool-backed: Synthea data, patient-context expressions, checked
against the tally oracle (`scripts/execute_synthea.py`). `Q10`–`Q19` are
fixture-backed: each carries its own data bundle and CQL and evaluates a population
measure (`scripts/execute_fixtures.py`). Keeping the two execution styles distinct
avoids treating `Library/$evaluate` and `Measure/$evaluate-measure` as
interchangeable APIs.

Every scenario must start with fresh engine state. Upstream fixtures reuse ids
such as `Patient/0`, `Library/0`, and `Measure/0`; loading multiple scenarios
into one database would contaminate their results. Setup and teardown must stay
outside any timed interval.

Portable assertions focus on population and stratum counts. Upstream display
text is retained where useful, but is marked non-portable when it reflects a
Blaze-specific rendering rather than a standardized MeasureReport value.

Each scenario contains:

- `library.cql`: byte-for-byte upstream CQL;
- `source-bundle.json`: byte-for-byte upstream transaction Bundle;
- `bundle.json`: a self-contained Bundle with the Library resource normally
  synthesized by Blaze's Clojure test harness;
- `scenario.yaml`: expected results, capability tags, and source provenance.

## Refresh

From a Blaze checkout:

```sh
python3 scripts/import_blaze_fixtures.py --source /path/to/blaze
```

Review the changed fixtures and expected assertions against upstream
`measure_test.clj` before committing an updated revision.

## Attribution and modifications

The source CQL and JSON fixtures were developed by Blaze contributors and are
used under Apache License 2.0. CQF Bench adds metadata and an executable Library
resource; those modifications are identified in every `scenario.yaml`. The
upstream repository and exact imported revision are recorded in `suite.yaml`.
