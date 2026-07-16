# Synthea corpus, tiling expander, and the composable answer key

> Status: Phase A shipped (foundation + proof). This document describes how CQF Bench's
> data layer works after the pivot from a bespoke parametric corpus to a **Synthea-derived
> corpus that scales by deterministic tiling**. See the design/roadmap in the plan file
> (`.claude/plans/…`) and the credibility write-up in
> [`paper/CREDIBILITY_AND_COMPOSABILITY.md`](paper/CREDIBILITY_AND_COMPOSABILITY.md).

## Why this design

A benchmark is only useful if people trust it. Two things buy that trust:

1. **Realistic data.** CQL/FHIR engines behave very differently on realistic clinical data
   (correlated observations, disease trajectories, skewed code frequencies) than on tidy
   synthetic data. So the corpus is **Synthea** — the community-standard, guideline-driven
   synthetic patient generator, and the same generator Blaze benchmarks on (so numbers are
   directly comparable). Nothing bespoke to defend.
2. **A ground-truth answer key.** Realistic data usually means you *lose* an analytic oracle
   and end up trusting the engine's own output (Blaze, for example, discovers hit counts by
   running the query and reports them — there is no independent check). CQF Bench keeps the
   oracle.

The tension is that Synthea is slow and huge — measured at **~3.7 MB/patient (~3.6 TB for
1M patients)** — so we cannot generate millions of patients natively per run. The resolution
is the core idea below.

## The core idea: a small pool + a deterministic tiling expander

We ship a small, seeded **reference pool** of real Synthea patients, and **tile** it up to
any scale at load time:

```
answer(k · pool) == k · answer(pool)
```

Because tiling is deterministic and **predicate-preserving**, and CQL measure queries are
per-patient, a golden answer key computed **once** over the small pool holds at **any**
scale. This is exactly TPC-H's trick — validate the answer set at scale factor 1, trust the
generator's determinism for larger — except the patients are *real Synthea patients*, not
synthetic rows.

Proven on the committed `tiny` pool (277 patients), for K = 1, 2, 3, 10, across six query
shapes (simple code, value-threshold, value-set count, reference semi-join):

| K | patients | Q02 pop (=K·217) | Q04 pop (=K·23) | id-unique | dangling refs |
|--:|--:|--:|--:|:-:|:-:|
| 1 | 277 | 217 | 23 | ✓ | 0 |
| 2 | 554 | 434 | 46 | ✓ | 0 |
| 3 | 831 | 651 | 69 | ✓ | 0 |
| 10 | 2 770 | 2 170 | 230 | ✓ | 0 |

Resource-type mix scales exactly K×; per-patient predicate values are invariant across tiles.

## Pipeline

```
Synthea (maintainer, once)  ──►  build_pool  ──►  reference pool (+ fingerprint + answer key)
                                                        │
     user, every run:                                   ▼
                             load --pool <dir> --scale N ──►  tiling expander (stream) ──► engine(s)
                                                        │
                                                   execute ──► report
```

The **only** step a normal user runs is `load --pool … --scale N` (then execute/report).
Synthea itself is a *maintainer* step that produces the shipped pool — users never run it.

## The reference pool

`cqf_bench/synthea.py` turns a Synthea FHIR output directory (one transaction Bundle per
patient) into a compact pool:

- **Reference normalization.** Synthea emits intra-bundle references as `urn:uuid:<uuid>`.
  We resolve every one to a literal `ResourceType/id`, so resources load through the existing
  idempotent PUT-by-id path and produce resolvable literal references. (External *conditional*
  references like `Practitioner?identifier=…` and contained `#…` references are left alone —
  they are not query-relevant and not part of the intra-patient graph the expander re-ids.)
- **Patient-grouped, compact.** Resources are written one-per-line, each patient's resources
  contiguous with the `Patient` resource first, as **NDJSON + zstd**. This is the format the
  measurements picked: NDJSON+zstd is ~68× at zstd-19 and full-fidelity; Parquet-blob was
  *worse*, and a lossy columnar re-inflate saved only ~2.5× while dropping query-relevant
  fields (e.g. `Observation.component` blood-pressure values), so Parquet is kept only as a
  small **stats sidecar**.
- **One data file, always.** A pool is **never split into shards** — the data is exactly one
  `data/pool.ndjson.zst`, at every scale and every tier, so a pool is identified by exactly one
  content hash (`pool_sha256` is simply the sha256 *of that file*). A materialized expanded
  corpus follows the same rule: one `data/patients.ndjson.zst`.
- **Distribution manifest.** `manifest.json` records `layout` (`synthea-pool-v2`), `pool_sha256`,
  `scale` (patients), `total_resources`, a single `data` entry
  (`{file, patients, resources, stored_bytes}`), and provenance (`synthea_version`, `seed`,
  `region`).

The pool stays an ordinary **directory**, not an archive: `manifest.json`, `answer-key.json`,
`fingerprint.json`/`.md`, and `stats.parquet` sit unpacked beside `data/`, so the manifest and
the answer key are readable — and auditable — without extracting anything. Only the bulk data
is packed, and it is packed into one file:

```text
bench/pools/tiny/
├── manifest.json                 # layout, scale, total_resources, data{}, pool_sha256, source
├── answer-key.json               # the frozen tally (per_patient + population_count)
├── fingerprint.json / .md        # selectivity spectrum
├── stats.parquet                 # small stats sidecar
└── data/
    └── pool.ndjson.zst           # ← the whole corpus, one compact file
```

### Distribution tiers — nothing large in git

The corpus does not live in the repo (GitHub rejects >100 MB and bloats clones). Like TPC-H
ships `dbgen` rather than the data:

| tier | patients | size (NDJSON+zstd) | home | status |
|---|--:|--:|---|---|
| `tiny` | ~250–500 | ~15–28 MB | **in git** (`bench/pools/tiny/`) — clone + run offline, CI | **available** |
| `standard` | 10k | ~560 MB | GitHub Release, sha256-pinned, fetched on first use | *not yet published* |
| `blaze` | 100k | ~5.5 GB | Zenodo (DOI), matches Blaze's headline dataset | *not yet published* |

> **Only `tiny` ships today.** `standard` and `blaze` are declared in the registry with
> `published: false` and empty hashes — resolving them raises a clear "not published yet"
> error until a maintainer uploads the artifact and fills in `url` + `archive_sha256` +
> `pool_sha256`. Everything in the repo runs on `tiny` today; the larger tiers are a
> publishing step, not a code change.

The in-git `tiny` pool makes the repo runnable with zero downloads; it also tiles up locally
for a quick performance smoke test — but note that tiling ~277 patients to a large scale is
mostly *repetition*, so formal/headline numbers should wait for the `standard` or `blaze`
tier rather than a heavily-tiled `tiny`.

### Registry + fetch

Tiers are declared in [`bench/pools/registry.yaml`](../bench/pools/registry.yaml) (patient
count, `pool_sha256`, and — for hosted tiers — a download URL + archive hash).
`cqf_bench.pools.resolve_pool(spec)` turns a **tier name or a pool directory** into a local
path, downloading + sha256-verifying + caching a hosted tier on first use:

```bash
python scripts/fetch_pool.py --list                 # show tiers + status
python scripts/load.py --pool tiny     --scale 10   # tier name (resolves via the registry)
python scripts/load.py --pool standard --scale 10000  # fetches + verifies + caches on first use
```

Publishing a hosted tier (maintainer): build the pool (`scripts/build_pool.py`), `tar` + `zstd`
the pool directory, upload it (GitHub Release for `standard`, Zenodo for the DOI'd `blaze`),
then fill `url` + `archive_sha256` + `pool_sha256` and set `published: true` in the registry.
`pool_sha256` (from the pool's `manifest.json`) is re-verified after extraction, so a corrupted
or tampered download fails loudly.

## The tiling expander

`cqf_bench/expander.py` replaces the retired parametric `iter_patients` as an
`Iterator[bytes]` of per-patient NDJSON blocks. Per tile `k`:

- **Re-id everything, consistently.** Every resource `id` and every intra-patient reference
  is rewritten with a deterministic new id, `blake2b(seed:tile:old_id)`. This makes each tile
  a distinct, referentially-consistent patient with zero id collisions and zero dangling
  references.
- **Hold predicate-relevant fields invariant.** Codes, values, and dates are unchanged, so
  each tile is predicate-equivalent to the pool patient it copies — the reason the answer key
  composes.
- **Tile 0 is the identity.** `expand(pool, tiles=1)` reproduces the pool exactly, so the
  pool's own answer key applies unchanged.

Non-predicate jitter (names, exact timestamps) to defeat content-level caching is a later
enhancement; Phase A intentionally keeps tiles predicate-identical to make the composability
proof exact.

## The answer key (the correctness oracle)

`cqf_bench/answerkey.py` computes, in one streaming pass over the pool, for each query:

- `per_patient`: `{pool patient id → value}` — drives per-patient `Library/$evaluate`.
- `population_count`: number of qualifying patients — drives `Measure/$evaluate-measure`,
  and composes K× at scale.

The values are computed in Python (the **tally** oracle). Query predicates are deliberately
kept *tally-able* (membership, value thresholds, simple intra-patient reference joins) so the
oracle stays trustworthy. In execution (Phase B) the tally is cross-checked against ≥2 real
engines evaluating the equivalent CQL (the **differential** check) — an independent-oracle
discipline no single-engine benchmark can offer.

## The single load interface (usability)

One command generates data at the scale you ask for and loads it — no Synthea run, no
intermediate files, no extra scripts:

```bash
# tile the shipped pool to 50,000 patients and stream straight into every enabled engine
python scripts/load.py --pool bench/pools/tiny --scale 50000
```

- `--scale N` is resolved to the fewest whole tiles that cover N, truncated to exactly N
  patients (`expander.resolve_tiles`). The expander streams `(resourceType, line)` directly
  into the load adapters (`loading.LoadAdapter._lines`), so nothing is written to disk.
- `--seed S` makes the tiled patient ids reproducible (so `execute` addresses the same
  patients).
- The materialized path (`--corpus <dir>`) still exists for when you want the expanded corpus
  on disk (`scripts/expand.py`).

Maintainer-only (to build or refresh a pool — users don't do this):

```bash
python scripts/build_pool.py --fhir-dir <synthea/output/fhir> --out bench/pools/tiny \
    --synthea-version <ver> --seed <s> --region <state>
python scripts/profile.py --pool bench/pools/tiny   # fingerprint + selectivity spectrum
```

## Profiler / selectivity spectrum

`cqf_bench/profiling.py` fingerprints a pool: resource mix, demographics, temporal span,
per-type **patient-level prevalence** (the "selectivity spectrum" Blaze curates by hand —
here measured), skew, and numeric Observation value distributions (value-predicate
selectivity). Two uses: document the corpus, and validate that an expanded corpus is still
statistically the pool (mix scales K×, prevalence fractions invariant).

## Module map

| file | role |
|---|---|
| `cqf_bench/synthea.py` | Synthea → normalized, compact, patient-grouped pool + manifest + `sha256_file` |
| `cqf_bench/expander.py` | deterministic tiling; stream (`iter_expanded_lines`) or materialize (`write_expanded_corpus`) |
| `cqf_bench/answerkey.py` | tally oracle (seed queries `Q01`–`Q06`); `per_patient` + `population_count` |
| `cqf_bench/profiling.py` | fingerprint + selectivity spectrum + Parquet stats sidecar |
| `scripts/build_pool.py` | Synthea dir → pool (maintainer) |
| `scripts/profile.py` | pool → fingerprint |
| `scripts/expand.py` | pool → materialized k× corpus (when you want it on disk) |
| `scripts/load.py` | `--pool … --scale N` (stream) **or** `--corpus …` (materialized) |
| `tests/test_synthea_pool.py` | normalization, integrity, tally, composability (K=1..5), single-load-interface |

## Reproducibility & provenance

Every pool records `pool_sha256` + `{synthea_version, seed, region}` in its manifest. A given
`(pool, scale, seed)` deterministically reproduces the same expanded patient set (ids and
all), so a frozen answer key and a benchmark run are exactly repeatable — and independently
rebuildable from the recorded Synthea recipe.
