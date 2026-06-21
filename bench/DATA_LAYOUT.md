# Corpus layout (`--out` / `--corpus`)

`generate.py` materializes a single reusable **shared corpus** (`corpus-v1`): one
deterministic synthetic patient substrate plus the execute-ready scenario catalog
(value sets, libraries, expected answers, inline-data templates) for the built-in
benchmark suite (`bench/scenarios/tpcqf`). `load.py` streams the substrate into an
engine; `execute.py` runs the scenarios against it; `report.py` renders results.

Selectivity is **not** a generation knob. It is baked into the data design — two
axes, both banded 20/50/80 — and sampled by each scenario's predicate. There is
no `--selectivity` flag anywhere in the pipeline.

## Words: suite, scenario, resident, inline

**Suite** — The benchmark definition under `bench/scenarios/tpcqf`: the scenario
families (CAP01, CAP02-L/M/H, …) and their CQL, value sets, and expected answers.
`generate.py` reads this to emit the catalog written into the corpus.

**Scenario** — One benchmark case (one row in the report), addressed by family
(e.g. `CAP02`) or id (e.g. `CAP02-H-P`). `execute.py --select` accepts
`all | conf | cap | preload | inline | <family> | <id>`.

**Resident vs inline** — Two kinds of FHIR payload:

| Kind | Meaning | Typical use |
| --- | --- | --- |
| **Resident** | The patient substrate POSTed/streamed into the server so facts **live in the datastore** before timed `$evaluate`. | `load.py`, preload (`-P`) scenarios. |
| **Inline** | Payloads stamped per patient for the **timed HTTP call** (e.g. `Parameters` with an inline bundle). | inline (`-I`) scenarios. |

## Current layout: `corpus-v1` (generate output)

`generate.py --out corpus/ --scale N` writes:

| Path | Purpose |
| --- | --- |
| `corpus/manifest.json` | Manifest: `layout`, `format`, `rules_hash`, `scale`, `density`, population mix/archetype counts, shard list, `resources_per_patient`, raw/stored byte sizes, and a `catalog` block (scenario list, value sets, libraries, `expected_dir`, `inline_data_dir`). `load.py` / `execute.py` read this. |
| `corpus/data/patients-*.ndjson.zst` | The resident substrate: one NDJSON record per resource, sharded (`patients-0000.ndjson.zst`, …) at `--shard-size` patients each. Compact, deterministic, zstd-compressed by default (`--format ndjson-gz` / `ndjson` change the codec). `load.py` streams these into the engine. |
| `corpus/libraries/` | CQL/FHIR `Library` resources for the suite, preloaded (idempotent PUT-by-id) before timed execution. |
| `corpus/valuesets/` | `ValueSet` resources referenced by the scenarios, preloaded alongside libraries. |
| `corpus/expected/<scenario_id>.yaml` | Per-scenario expected answers (per-archetype), used to validate engine responses during execute. |
| `corpus/inline-data/` | Per-archetype inline-data NDJSON templates (`<name>.ndjson`, plus `<name>-edge.ndjson` edge variants) stamped with the patient id to build each timed inline request body. |

The corpus is self-contained: `execute.py` builds inline request bodies from
`corpus/inline-data/` and does not discover bundle contents from the live server.

## Reuse

- **Generate once** at a given `--scale` (selectivity is fixed by design, not a
  parameter). The same corpus serves every engine and every scenario.
- **Load once** per engine: `load.py --corpus corpus/ --engines …` streams the
  `data/` shards plus the libraries/valuesets into the server.
- **Execute many times**: `execute.py --corpus corpus/ --engines … --select …`
  runs the chosen scenarios sequentially per engine and writes
  `results/<engine>.json`. Use `--select` to run a subset (`conf`, `cap`,
  `preload`, `inline`, a family, or a single id).
- **Report**: `report.py` renders `results/<engine>.json` into
  `results/report.html` + `results/report.md`.

## Generation knobs

`generate.py` accepts: `--scale N` (patient count, the only size axis),
`--density` (resources per patient), `--population-mix L,M,H` (cohort cut points,
default 20,50,80), `--variation` / `--no-variation`, `--seed`, `--shard-size`,
and `--format ndjson-zst|ndjson-gz|ndjson`. The corpus is deterministic for a
given `(scale, density, mix, variation, seed)`; `rules_hash` in the manifest
pins the design.

## Operational note

The substrate is additive and idempotent by id, so a single load pass builds the
whole resident pool for the suite. Avoid scenarios that perform destructive
cleanup before setup, since that can evict data other scenarios depend on when
run against the same server.
