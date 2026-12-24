---
title: Publish Results
description: Share reproducible benchmark results that others can verify and re-run.
---

A benchmark number is only useful if someone else can reproduce it. This guide
covers how to package and publish CQF Bench results so they're trustworthy and
re-runnable.

## What makes a result reproducible

Every per-engine report already captures the provenance you need:

- `pool_sha256` — the exact reference pool the answer key was computed over,
- `scale` and `patients` — the tiled patient count exercised,
- the run parameters that fix the data — the `pool`, `--scale`, and `--seed`
  (tiling is deterministic, so these reproduce the same patient ids),
- `adapter`, `base_url`, and `seconds`.

Two reports against the same `pool_sha256` at the same `(scale, seed)` exercised
byte-identical data, so any difference is attributable to the engine or environment.
Record the harness git commit alongside them.

## Full disclosure (conformance to the spec)

CQF Bench is defined by an engine-neutral open standard, the
[CQL Benchmark Specification](/cqf-bench/reference/specification/). A key rule of the
spec governs how results may be published: a **conforming** published result must
report **every** query's outcome — `PASS`, `FAIL`, and `UNSUPPORTED` alike. Omitting
unfavorable rows (a failed correctness check, or an operation the engine does not
support) puts a published result **out of conformance**. Because the per-engine JSON
already records every attempted query, publishing it whole satisfies the rule by
default; the disclosure obligation is on any hand-curated summary derived from it.

## Recommended publishing bundle

When you publish results, include:

1. **The per-engine JSON report(s)** — `results/<engine-name>.json`. These are the
   source of truth.
2. **The rendered report** — `results/report.html` and `results/report.md`, for
   human readers.
3. **The exact commands** you ran (load / execute / report), including the `--pool`,
   `--scale`, and `--seed`.
4. **The pool identity** — `pool_sha256` and its tier (`tiny` / `standard` /
   `blaze`), so others can fetch the same bytes.
5. **Engine identification** — image tags or versions for each engine
   (e.g. `alphora/cqf-ruler:latest` resolved to a digest), and host resource
   limits if relevant.
6. **The git commit** of CQF Bench.

If your organization maintains a separate results archive or dashboard, link to
it here and describe how it maps to `results/<engine-name>.json` in this repo.

## Generating a clean, comparable run

```bash
# Pin the data with a fixed (pool, scale, seed) so the run is reproducible.
python scripts/load.py \
  --pool bench/pools/tiny --scale 1000 --seed 0 \
  --engines bench/config/local.engines.yaml

python scripts/execute_synthea.py \
  --pool bench/pools/tiny --scale 1000 --seed 0 \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local

python scripts/report.py results/hapi-cqf-ruler-local.json
```

Capture the engine image digests you used, for example:

```bash
docker image inspect alphora/cqf-ruler:latest --format '{{ index .RepoDigests 0 }}'
```

## Note on data and privacy

All CQF Bench fixtures are **synthetic** — Synthea-generated, no real patient data.
The exercised data is reproducible from `(pool, scale, seed)`: publishing the
`pool_sha256` (and the tier so others can fetch the same pool) plus the scale and
seed is enough — you don't need to publish the tiled bytes. If you do attach data,
confirm it contains only generated synthetic resources.

By default the repository gitignores `results/` (and any materialized `corpus/`), so
you publish results deliberately rather than committing them by accident. The `tiny`
pool itself is committed so the repo runs offline.

## Publishing alongside the docs

Because this documentation site is static and lives in
[`docs-site/`](https://github.com/carreraGroup/cqf-bench/tree/main/docs-site), you
can add a results page or a "latest run" table under `src/content/docs/` and
refresh it from CI when you are ready to automate publishing.

## Comparing published results over time

To track regressions across harness or engine versions:

- Keep each published run's per-engine JSON (`results/<engine-name>.json`)
  alongside the `(pool, scale, seed)` it was produced with.
- Diff `latency_ms` percentiles and `PASS`/`FAIL` status per query between runs.
- Only compare runs with matching `pool_sha256`; if the pool changed, the data
  changed and the comparison isn't apples-to-apples.

See [Results](/cqf-bench/concepts/results/) and
[Output Format](/cqf-bench/reference/output-format/) for the fields to diff.
