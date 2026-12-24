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

Two more execute scripts run the rest of the checks: `execute_fixtures.py` for the
fixture-backed queries `Q10`–`Q19` (which bring their own data and need a fresh,
empty engine — not a pool-loaded one) and `execute_conf.py` for the `CONF###` REST
conformance probes, which run against an already-loaded engine. All three write
results JSON that `report.py` renders. See the
[Scenario Catalog](/cqf-bench/reference/scenario-catalog/) for what each family
tests.

## `load.py`

Load data into engine(s) over HTTP. Prefer `--pool … --scale N`: it tiles a
shipped Synthea reference pool to N patients at load time and streams it straight
in — no Synthea run, no intermediate files. (The `--corpus <dir>` form loads an
already-materialized corpus directory produced by `expand.py`.) `--pool` and
`--corpus` are mutually exclusive. `--pool` also accepts a registry tier name
(`tiny` / `standard` / `blaze`) instead of a directory. Engines are addressed by
their `base_url` (local or remote); only `--snapshot` uses Docker. All
**enabled** engines load concurrently by default.

```bash
python scripts/load.py --pool bench/pools/tiny --scale 5000 \
  --engines bench/config/local.engines.yaml
```

| Flag | Default | Description |
| --- | --- | --- |
| `--pool PATH` | _(one of `--pool`/`--corpus`)_ | Reference pool dir **or** registry tier (`tiny`/`standard`/`blaze`), tiled to `--scale` at load time. |
| `--corpus PATH` | _(one of `--pool`/`--corpus`)_ | Already-materialized corpus dir (from `expand.py`). Mutually exclusive with `--pool`. |
| `--scale INT` | **required with `--pool`** | Target patient count to generate by tiling. |
| `--seed INT` | `0` | Tiling seed (reproducible ids); use with `--pool`. |
| `--engines PATH` | `bench/config/local.engines.yaml` | Engines config file. |
| `--engine NAME` | _(all enabled)_ | Load only the named engine(s). Repeatable. |
| `--sequential` | _(off)_ | Load engines one at a time instead of concurrently. |
| `--timeout SECONDS` | `300` | Per-request timeout in seconds. |
| `--dataset-cache PATH` | _(off; `~/.cache/cqf-bench/datasets` with `--snapshot`)_ | Materialize the dataset once and reuse it. |
| `--snapshot` | _(off)_ | Load once, then restore a copy on later runs. See below. |

### Load once with `--snapshot`

```bash
python scripts/load.py --pool bench/pools/tiny --scale 277 \
  --engine hapi-cqf-ruler-local --snapshot
```

The first run **erases the engine's data volume**, loads, validates, and saves a copy of
the volume. Later runs restore that copy instead of loading. Both end with the engine
freshly restarted, holding exactly that dataset, so run it before each benchmark run.

It works for any engine run locally in Docker that keeps all its state in one named
volume. Add a [`snapshot` block](/cqf-bench/reference/configuration/#engine-snapshots-snapshot)
to its config. A different dataset, seed, engine image or container environment
gets its own snapshot. Snapshots are full copies and are never deleted automatically.

## `snapshot.py`

| Command | Description |
| --- | --- |
| `snapshot.py list` | List saved snapshots. |
| `snapshot.py reset --engine NAME` | Unload: erase the engine's data volume and restart it empty. |
| `snapshot.py delete NAME…` | Delete saved snapshots. |

## `execute_synthea.py`

Run the pool-backed query set (`Q01`–`Q09`) and check every answer against the
frozen **tally** answer key. The default `--mode per-patient` evaluates each query
per patient via `Library/$evaluate`; `--mode measure` runs the population form via
`Measure/$evaluate-measure`. Engines run **sequentially** — one finishes before the
next — because execute measures latency and engines must not contend. Correctness is
**differential**: an engine passes a query only if it agrees with the tally on every
patient; an engine without the requested workload surfaces as `UNSUPPORTED`. Writes
one results JSON per engine: `results/<engine-name>.json`.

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
| `--mode {per-patient,measure}` | `per-patient` | Per-patient `Library/$evaluate` or population `Measure/$evaluate-measure`. |
| `--reset-cache` | _(off)_ | Force a fresh preload of valuesets/libraries/measures. |
| `--max-patients INT` | _(all)_ | Cap the number of patients exercised (quick runs). |
| `--timeout SECONDS` | `120` | Per-request timeout in seconds. |
| `--out PATH` | `results` | Output directory for per-engine results JSON. |

## `execute_fixtures.py`

Run the fixture-backed queries `Q10`–`Q19` — self-contained fixtures, each a FHIR
transaction bundle plus its own CQL, carrying upstream provenance and a published
expected population count that a conformant engine must reproduce. Writes one
results JSON per engine (`results/<engine-name>-fixtures.json`).

These fixtures reuse ids (`Patient/0`, `Measure/0`), so point this at a **fresh,
empty engine** — one dedicated to fixtures, not an engine already loaded with a
pool.

```bash
python scripts/execute_fixtures.py --engines bench/config/local.engines.yaml
```

| Flag | Default | Description |
| --- | --- | --- |
| `--suite PATH` | `bench/scenarios/blaze-derived` | Directory of `Q1x` fixtures. |
| `--engines PATH` | `bench/config/local.engines.yaml` | Engines config file. |
| `--engine NAME` | _(all enabled)_ | Run only the named engine(s). Repeatable. |
| `--out PATH` | `results` | Output directory for per-engine results JSON. |
| `--timeout SECONDS` | `120` | Per-request timeout in seconds. |

## `execute_conf.py`

Run the `CONF###` REST conformance probes — folder-based scenarios that issue a
single request and classify the HTTP status. These test whether the engine
implements CQF / Clinical-Reasoning REST operations with conformant status codes;
they are untimed and carry no expected answer.

```bash
python scripts/execute_conf.py --engines bench/config/local.engines.yaml
```

| Flag | Default | Description |
| --- | --- | --- |
| `--suite PATH` | `bench/scenarios/tpcqf` | Suite directory (folders + `suite.yaml`). |
| `--engines PATH` | `bench/config/local.engines.yaml` | Engines config file. |
| `--engine NAME` | _(all enabled)_ | Run only the named engine(s). Repeatable. |
| `--patient-id NAME` | `p1` | Value substituted for `{patient_id}` in probes. |
| `--out PATH` | `results` | Output directory for per-engine results JSON. |
| `--timeout SECONDS` | `30` | Per-request timeout in seconds. |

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

There is no engine-management script. Start each target engine yourself with
`docker compose up` (or your own orchestration), then point CQF Bench at it by
setting the engine's `base_url` in your engines config.

## Maintainer scripts

These build, fetch, and inspect a reference pool. **Normal users rarely run them** —
the `tiny` pool ships in the repo (`bench/pools/tiny`) and larger tiers are fetched
as hash-pinned artifacts with `fetch_pool.py`. See
[Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/).

### `fetch_pool.py`

Resolve and download a hosted pool tier from the registry, sha256-verified, into
the local cache (`~/.cache/cqf-bench/pools`). Both maintainers and users run this
to obtain the `standard` / `blaze` tiers that don't ship in the repo.

```bash
python scripts/fetch_pool.py --list          # show tiers + status
python scripts/fetch_pool.py --tier standard
```

:::caution
Only the in-git `tiny` pool is published today. `standard` and `blaze` are declared in
[`bench/pools/registry.yaml`](https://github.com/carreraGroup/cqf-bench/blob/master/bench/pools/registry.yaml)
with `published: false`, so fetching them fails with a "not published yet" error until a
maintainer uploads the artifact and fills in the URL + hashes. Use `--list` to see current
status.
:::

| Flag | Default | Description |
| --- | --- | --- |
| `--tier NAME` | _(required unless `--list`)_ | Pool tier to resolve (e.g. `tiny` / `standard` / `blaze`). |
| `--registry PATH` | _(built-in default)_ | Registry file listing tiers and hashes. |
| `--cache-dir PATH` | `~/.cache/cqf-bench/pools` | Local cache directory. |
| `--list` | _(off)_ | List registry tiers and exit. |

### `build_pool.py`

Convert a Synthea FHIR output directory into a compact, normalized reference pool
plus a `manifest.json`, and tally a frozen `answer-key.json`. The patient data is
written as a **single** file (`data/pool.ndjson.zst`) — pools are never split — and
`pool_sha256` is the sha256 of that file.

```bash
python scripts/build_pool.py --fhir-dir <synthea/output/fhir> --out bench/pools/tiny \
  --synthea-version 3.3.0 --seed 0 --region Massachusetts
```

| Flag | Default | Description |
| --- | --- | --- |
| `--fhir-dir PATH` | **required** | Synthea FHIR output directory (one Bundle per patient). |
| `--out PATH` | **required** | Output pool directory. |
| `--format {ndjson-zst,ndjson-gz,ndjson}` | `ndjson-zst` | Pool storage format. |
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

The expanded corpus is written as a single data file, `data/patients.ndjson.zst`.

### `import_blaze_fixtures.py`

Import upstream Blaze `$evaluate-measure` fixtures into the `Q10`–`Q19` scenarios,
pinning their provenance and license. Used to grow the fixture-backed anchor set.
Run `execute_fixtures.py` afterward to verify cross-engine.

## `bootstrap_python_env.sh`

Create the Python virtual environment and install dependencies.

```bash
scripts/bootstrap_python_env.sh --recreate
source .venv/bin/activate
```

| Flag | Description |
| --- | --- |
| `--recreate` | Recreate `.venv` from scratch. |
