---
title: CLI Reference
description: Every CQF Bench script and its flags.
---

CQF Bench is a set of Python scripts under `scripts/`. Run them from the
repository root with your virtual environment activated. There is no installed
console entry point today — invoke scripts with `python scripts/<name>.py`.

:::note
Defaults below reflect the scripts as written. Where a default points at
`bench/config/engines.example.yaml`, prefer passing your local
`bench/config/local.engines.yaml` explicitly.
:::

For a normal run there are three scripts in sequence: **`load.py` →
`execute_synthea.py` → `report.py`**. There is no data-generation step —
`load.py` tiles a shipped Synthea reference pool to the scale you ask for and
streams it into the engine. Building a pool from Synthea is a
[maintainer-only](#maintainer-scripts) step.

:::note[Legacy parametric flow]
The older parametric flow (`generate.py` → `load.py --corpus` → `execute.py`) built
a bespoke TPC-H-style corpus with an in-code `CAP###` catalog. It is being
**retired** (Phase D of the Synthea pivot). Those scripts still exist for now; the
Synthea flow below is the supported path. See
[Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/).
:::

## `load.py`

Load data into engine(s) over HTTP. Prefer `--pool … --scale N`: it tiles a
shipped Synthea reference pool to N patients at load time and streams it straight
in — no Synthea run, no intermediate files. (The `--corpus <dir>` form loads an
already-materialized corpus directory, e.g. from `expand.py` or the legacy
`generate.py`.) Engines are addressed by their `base_url` (local or remote); there
is no Docker logic in this script. All **enabled** engines load concurrently by
default.

```bash
python scripts/load.py --pool bench/pools/tiny --scale 5000 \
  --engines bench/config/local.engines.yaml
```

| Flag | Default | Description |
| --- | --- | --- |
| `--pool PATH` | _(one of `--pool`/`--corpus`)_ | Reference pool dir, tiled to `--scale` at load time. |
| `--corpus PATH` | _(one of `--pool`/`--corpus`)_ | Already-materialized corpus dir (from `expand.py` / legacy `generate.py`). |
| `--scale INT` | **required with `--pool`** | Target patient count to generate by tiling. |
| `--seed INT` | `0` | Tiling seed (reproducible ids); use with `--pool`. |
| `--engines PATH` | `bench/config/local.engines.yaml` | Engines config file. |
| `--engine NAME` | _(all enabled)_ | Load only the named engine(s). Repeatable. |
| `--sequential` | _(off)_ | Load engines one at a time instead of concurrently. |
| `--timeout SECONDS` | `300` | Per-request timeout in seconds. |

## `execute_synthea.py`

Run the Synthea-native query set (`Q01`–`Q06`) per patient via `Library/$evaluate`
and check every answer against the frozen **tally** answer key. Engines run
**sequentially** — one finishes before the next — because execute measures latency
and engines must not contend. Correctness is **differential**: an engine passes a
query only if it agrees with the tally on every patient; an engine without
per-patient `Library/$evaluate` surfaces as `UNSUPPORTED`. Writes one results JSON
per engine: `results/<engine-name>.json`.

Pass the **same** `--pool`, `--scale`, and `--seed` you loaded with, so the runner
addresses exactly the patients the loader created.

```bash
python scripts/execute_synthea.py \
  --pool bench/pools/tiny \
  --scale 5000 \
  --engines bench/config/local.engines.yaml
```

| Flag | Default | Description |
| --- | --- | --- |
| `--pool PATH` | **required** | Reference pool dir (with `manifest.json` + `answer-key.json`). |
| `--scale INT` | **required** | Target patient count — must match the load. |
| `--seed INT` | `0` | Tiling seed — must match the load. |
| `--answer-key PATH` | `<pool>/answer-key.json` | Frozen tally answer key. |
| `--engines PATH` | `bench/config/local.engines.yaml` | Engines config file. |
| `--engine NAME` | _(all enabled)_ | Run only the named engine(s). Repeatable. For parallel runs across machines, run separate `--engine` invocations and merge with `report.py`. |
| `--max-patients INT` | _(all)_ | Cap the number of patients exercised (quick runs). |
| `--timeout SECONDS` | `60` | Per-request timeout in seconds. |
| `--out PATH` | `results` | Output directory for per-engine results JSON. |

## `report.py`

Render results JSON into a branded HTML + Markdown report. With no arguments it
renders every `results/*.json`; pass specific files to combine them into one
report. Writes `results/report.html` (self-contained) and `results/report.md`.

```bash
# Render all results/*.json
python scripts/report.py

# Render and combine specific engine results
python scripts/report.py \
  results/mercury-local.json \
  results/hapi-cqf-ruler-local.json
```

| Flag | Default | Description |
| --- | --- | --- |
| `results...` | _(all under `--dir`)_ | Results JSON files to render. |
| `--dir PATH` | `results` | Directory of results JSON when no files are given. |
| `--out PATH` | `results/report` | Output path stem; writes `.html` and `.md`. |

There is no engine-management script. Start each target engine yourself with a
raw `docker run` (or your own orchestration), then point CQF Bench at it by
setting the engine's `base_url` in your engines config.

## `validate_scenarios.py`

Structurally validate the folder-based CONF conformance suite.

```bash
python scripts/validate_scenarios.py --suite bench/scenarios/tpcqf/suite.yaml
```

| Flag | Default | Description |
| --- | --- | --- |
| `--suite PATH` | `bench/scenarios/tpcqf/suite.yaml` | Suite file (or directory). |

Exit codes: `0` = OK, `1` = validation errors, `2` = suite missing/invalid. Also
flags scenario folders that exist on disk but aren't listed in `scenario_ids`.

## Maintainer scripts

These build and inspect a reference pool. **Normal users never run them** — the
pool ships in the repo (`bench/pools/tiny`) and larger tiers are fetched as
hash-pinned artifacts. See
[Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/).

### `build_pool.py`

Convert a Synthea FHIR output directory into a compact, normalized reference pool
(NDJSON + zstd) plus a `manifest.json`, and tally a frozen `answer-key.json`.

```bash
python scripts/build_pool.py --fhir-dir <synthea/output/fhir> --out bench/pools/tiny \
  --synthea-version 3.3.0 --seed 0 --region Massachusetts
```

| Flag | Default | Description |
| --- | --- | --- |
| `--fhir-dir PATH` | **required** | Synthea FHIR output directory (one Bundle per patient). |
| `--out PATH` | **required** | Output pool directory. |
| `--format {ndjson-zst,ndjson-gz,ndjson}` | `ndjson-zst` | Pool storage format. |
| `--shard-patients INT` | `100000` | Patients per shard. |
| `--synthea-version STR` | `""` | Recorded in the manifest for provenance. |
| `--seed INT` | _(unset)_ | Synthea seed (provenance). |
| `--region STR` | `""` | Synthea region/state (provenance). |
| `--no-answer-key` | _(off)_ | Skip the answer-key tally. |

### `profile.py`

Fingerprint a pool: resource mix, demographics, temporal span, per-type
patient-level prevalence (the measured selectivity spectrum), and numeric value
distributions. Writes `fingerprint.json` / `.md` and a Parquet stats sidecar.

```bash
python scripts/profile.py --pool bench/pools/tiny
```

| Flag | Default | Description |
| --- | --- | --- |
| `--pool PATH` | **required** | Pool directory (with `manifest.json`). |
| `--out PATH` | _(the pool dir)_ | Output directory. |
| `--top INT` | `25` | Codes per type in the fingerprint. |

### `expand.py`

Materialize a tiled corpus **on disk** (when you want the expanded corpus as files
rather than streaming it via `load.py --pool`).

```bash
python scripts/expand.py --pool bench/pools/tiny --patients 10000 --out corpus/
```

| Flag | Default | Description |
| --- | --- | --- |
| `--pool PATH` | **required** | Pool directory (with `manifest.json`). |
| `--out PATH` | **required** | Output corpus directory. |
| `--tiles INT` | _(one of `--tiles`/`--patients`)_ | Number of tiles (each = one pool copy). |
| `--patients INT` | _(one of `--tiles`/`--patients`)_ | Target patient count (rounds up to whole tiles). |
| `--seed INT` | `0` | Tiling seed (reproducible ids). |
| `--format {ndjson-zst,ndjson-gz,ndjson}` | `ndjson-zst` | Output format. |
| `--shard-size INT` | `50000` | Patients per shard. |

## `bootstrap_python_env.sh`

Create the Python virtual environment and install dependencies.

```bash
scripts/bootstrap_python_env.sh --recreate
source .venv/bin/activate
```

| Flag | Description |
| --- | --- |
| `--recreate` | Recreate `.venv` from scratch. |
