---
title: Synthea Corpus & Composability
description: How CQF Bench builds realistic data from a small Synthea reference pool, tiles it to any scale deterministically, and keeps an exact, composable answer key.
---

CQF Bench's data layer is a small, seeded **Synthea reference pool** plus a
**deterministic tiling expander** that scales it to any patient count at load
time. Because tiling is predicate-preserving, an exact answer key computed once
over the pool holds at every scale — so the benchmark is realistic, reproducible,
and independently verifiable at the same time.

This page is the docs-site summary. The maintainer-facing source of truth lives in
the repository at [`docs/SYNTHEA_CORPUS.md`](https://github.com/carreraGroup/cqf-bench/blob/master/docs/SYNTHEA_CORPUS.md),
with the rationale in [`docs/paper/CREDIBILITY_AND_COMPOSABILITY.md`](https://github.com/carreraGroup/cqf-bench/blob/master/docs/paper/CREDIBILITY_AND_COMPOSABILITY.md).

## Why Synthea

A benchmark is only useful if people trust it, and two properties buy that trust:

1. **Realistic data.** CQL/FHIR engines behave very differently on realistic
   clinical data — correlated observations, disease trajectories, skewed code
   frequencies — than on tidy synthetic rows. So the corpus is
   [Synthea](https://synthetichealth.github.io/synthea/): the community-standard,
   guideline-driven synthetic patient generator, and the same generator
   [Blaze](https://github.com/samply/blaze) benchmarks on — so numbers are directly
   comparable. There is nothing bespoke to defend.
2. **A ground-truth answer key.** Realistic data usually means you *lose* an
   analytic oracle and end up trusting the engine's own output. CQF Bench keeps the
   oracle, computed independently from the data (the **tally**).

The tension is that Synthea is slow and huge — measured at **~3.7 MB/patient
(~3.6 TB for 1M patients)** — so millions of patients cannot be generated natively
per run. The core idea resolves this.

## The core idea: a small pool + a deterministic tiling expander

Ship a small, seeded reference pool of real Synthea patients and **tile** it up to
any scale at load time:

```
answer(k · pool) == k · answer(pool)
```

Because tiling is deterministic and **predicate-preserving**, and CQL measure
queries evaluate per patient, a golden answer key computed **once** over the small
pool holds at **any** scale. This is exactly TPC-H's "validate at scale factor 1,
trust the generator" trick — except the base rows are *real Synthea patients*, not
synthetic tuples.

Proven on the committed `tiny` pool (277 patients) for K = 1, 2, 3, 10, across the
nine query shapes (simple code, value threshold, value-set count, reference
semi-join, anti-join, compound predicate, and per-patient aggregate):

| K | patients | Q02 pop (= K·217) | Q04 pop (= K·23) | id-unique | dangling refs |
|--:|--:|--:|--:|:-:|:-:|
| 1 | 277 | 217 | 23 | ✓ | 0 |
| 2 | 554 | 434 | 46 | ✓ | 0 |
| 3 | 831 | 651 | 69 | ✓ | 0 |
| 10 | 2 770 | 2 170 | 230 | ✓ | 0 |

Resource-type mix scales exactly K×; per-patient predicate values are invariant
across tiles.

## The pipeline

```
Synthea (maintainer, once) ──► build_pool ──► reference pool (+ fingerprint + answer key)
                                                   │
   user, every run:                                ▼
                        load --pool <dir> --scale N ──► tiling expander (stream) ──► engine(s)
                                                   │
                                              execute ──► report
```

The **only** data step a normal user runs is `load --pool … --scale N` (then
execute and report). Running Synthea itself is a *maintainer* step
(`scripts/build_pool.py`) that produces the shipped pool — users never run it.

## The reference pool

`cqf_bench/synthea.py` turns a Synthea FHIR output directory (one transaction
`Bundle` per patient) into a compact pool:

- **Reference normalization.** Synthea emits intra-bundle references as
  `urn:uuid:<uuid>`. Every one is resolved to a literal `ResourceType/id`, so
  resources load through the idempotent PUT-by-id path and produce resolvable
  literal references. External *conditional* references (e.g.
  `Practitioner?identifier=…`) and contained `#…` references are left alone — they
  are not query-relevant.
- **Patient-grouped, compact.** Resources are written one per line, each patient's
  resources contiguous with its `Patient` resource first, as **NDJSON + zstd**.
  Measurements picked this format: NDJSON+zstd is ~68× at zstd-19 and full-fidelity.
  Parquet-blob was *worse*, and a lossy columnar re-inflate saved only ~2.5× while
  dropping query-relevant fields (e.g. `Observation.component` blood-pressure
  values) — so Parquet is kept only as a small **stats sidecar**.
- **One data file, never split.** A pool's resources live in exactly one compact
  file, `data/pool.ndjson.zst`, at every scale and every tier. (A materialized
  expanded corpus is likewise a single `data/patients.ndjson.zst`.)
- **Distribution manifest.** `manifest.json` records `pool_sha256`, `scale`
  (patients), `total_resources`, a `data` object describing the single data file
  (`{file, patients, resources, stored_bytes}`), and provenance
  (`synthea_version`, `seed`, `region`). The layout version is `synthea-pool-v2`.

The pool itself is a **directory**, not an archive: `manifest.json`,
`answer-key.json`, `fingerprint.json`/`.md`, and `stats.parquet` sit unpacked beside
`data/`, so the manifest and answer key stay readable without extracting anything.
Only the *data* is a single file.

`pool_sha256` is simply the sha256 of that one data file. For the committed `tiny`
pool it is
`b1f2811d7facef0b834a323576aca12a4f424275baf8af828910683860cc7887`
(short `b1f2811d…`).

### Distribution tiers — nothing large in git

The corpus does not live in the repo (GitHub rejects >100 MB and it bloats clones),
the same way TPC-H ships `dbgen` rather than the data:

| Tier | Patients | Size (NDJSON+zstd) | Home | Status |
|---|--:|--:|---|---|
| `tiny` | ~250–500 | ~15–28 MB | **in git** (`bench/pools/tiny/`) — clone + run offline, CI | **available** |
| `standard` | 10k | ~560 MB | GitHub Release, sha256-pinned, fetched on first use | *not yet published* |
| `blaze` | 100k | ~5.5 GB | Zenodo (DOI), matches Blaze's headline dataset | *not yet published* |

:::caution[Only `tiny` ships today]
`standard` and `blaze` are declared in the registry but not yet uploaded — resolving
them raises a clear "not published yet" error. Everything in the repo runs on `tiny`
today; publishing the larger tiers is a release step, not a code change.
:::

The in-git `tiny` pool makes the repo runnable with zero downloads, and it tiles up
locally for a quick performance smoke test. Note that tiling ~277 patients to a large
scale is mostly **repetition**, so headline performance numbers should come from the
`standard` or `blaze` tier rather than a heavily-tiled `tiny`.

## The tiling expander

`cqf_bench/expander.py` is an `Iterator[bytes]` of per-patient NDJSON blocks. Per
tile `k`:

- **Re-id everything, consistently.** Every resource `id` and every intra-patient
  reference is rewritten with a deterministic new id, `blake2b(seed:tile:old_id)`.
  Each tile is a distinct, referentially-consistent patient with zero id collisions
  and zero dangling references.
- **Hold predicate-relevant fields invariant.** Codes, values, and dates are
  unchanged, so each tile is predicate-equivalent to the pool patient it copies —
  the reason the answer key composes.
- **Tile 0 is the identity.** `expand(pool, tiles=1)` reproduces the pool exactly,
  so the pool's own answer key applies unchanged.

Non-predicate jitter (names, exact timestamps) to defeat content-level caching is a
planned enhancement; the current expander keeps tiles predicate-identical to make
the composability proof exact.

## The answer key (the correctness oracle)

`cqf_bench/answerkey.py` computes, in one streaming pass over the pool, for each
query:

- `per_patient`: `{pool patient id → value}` — drives per-patient `Library/$evaluate`.
- `population_count`: number of qualifying patients — drives the population
  workload (`Measure/$evaluate-measure`, `execute_synthea.py --mode measure`) and
  composes K× at scale.

The values are computed in Python (the **tally** oracle). Query predicates are
deliberately kept *tally-able* (membership, value thresholds, simple intra-patient
reference joins) so the oracle stays trustworthy. During execution, the tally is
cross-checked against ≥2 real engines evaluating the equivalent CQL (the
**differential** check) — an independent-oracle discipline no single-engine
benchmark can offer. See [Golden Validation](/cqf-bench/concepts/golden-validation/).

## The single load interface

One command generates data at the scale you ask for and streams it into every
enabled engine — no Synthea run, no intermediate files:

```bash
# tile the shipped pool to 50,000 patients and stream straight into every enabled engine
python scripts/load.py --pool bench/pools/tiny --scale 50000
```

- `--scale N` resolves to the fewest whole tiles that cover N, truncated to exactly
  N patients. The expander streams `(resourceType, line)` records directly into the
  load adapters, so nothing is written to disk.
- `--seed S` makes the tiled patient ids reproducible, so `execute` addresses the
  same patients the loader created.
- A materialized path (`--corpus <dir>`) is also available for when you want the
  expanded corpus on disk (`scripts/expand.py`).

See [Getting Started](/cqf-bench/getting-started/) for the end-to-end run.

## Reproducibility & provenance

Every pool records `pool_sha256` and `{synthea_version, seed, region}` in its
manifest. A given `(pool, scale, seed)` deterministically reproduces the same
expanded patient set — ids and all — so a frozen answer key and a benchmark run are
exactly repeatable, and independently rebuildable from the recorded Synthea recipe.

## Module map

| File | Role |
|---|---|
| `cqf_bench/synthea.py` | Synthea → normalized, compact, patient-grouped pool + manifest |
| `cqf_bench/expander.py` | deterministic tiling; stream or materialize |
| `cqf_bench/answerkey.py` | tally oracle (queries `Q01`–`Q09`); `per_patient` + `population_count` |
| `cqf_bench/profiling.py` | fingerprint + selectivity spectrum + Parquet stats sidecar |
| `scripts/build_pool.py` | Synthea dir → pool (maintainer) |
| `scripts/profile.py` | pool → fingerprint (maintainer) |
| `scripts/expand.py` | pool → materialized k× corpus on disk |
| `scripts/load.py` | `--pool … --scale N` (stream) **or** `--corpus …` (materialized) |

## Related

- [Getting Started](/cqf-bench/getting-started/) — run the Synthea flow end to end
- [Scenario Catalog](/cqf-bench/reference/scenario-catalog/) — the Synthea-native query set
- [Golden Validation](/cqf-bench/concepts/golden-validation/) — tally + differential correctness
- [CLI Reference](/cqf-bench/reference/cli/) — every script and flag
