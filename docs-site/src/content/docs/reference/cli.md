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

The benchmark runs as four standalone scripts in sequence: **`generate.py` →
`load.py` → `execute.py` → `report.py`**. One shared corpus feeds every scenario.

## `generate.py`

Build the shared corpus (TPC-H style) and the scenario catalog. There is **no
`--selectivity`**: selectivity is baked into the data design — two axes
(resource-level within a patient and population-level across patients, both
banded 20/50/80) — and sampled by each scenario's predicate.

```bash
python scripts/generate.py --out corpus/ --scale 1000
```

| Flag | Default | Description |
| --- | --- | --- |
| `--out PATH` | **required** | Output corpus directory (read by load/execute). |
| `--scale INT` | **required** | Patient count — the only size axis. |
| `--density INT` | `100` | Conditions per patient. |
| `--population-mix A,B,C` | `20,50,80` | Population-level selectivity bands. |
| `--variation` / `--no-variation` | `--variation` | Toggle deterministic variation. |
| `--seed INT` | `0` | Variation seed for a reproducible corpus. |
| `--format {ndjson-zst,ndjson-gz,ndjson}` | `ndjson-zst` | Materialized output format (falls back to gz if zstd is missing). |
| `--shard-size INT` | `50000` | Patients per data shard. |

## `load.py`

Stream the corpus into engine(s) over HTTP. Engines are addressed by their
`base_url` (local or remote); there is no Docker logic in this script. All
**enabled** engines load concurrently by default.

```bash
python scripts/load.py --corpus corpus/ --engines bench/config/local.engines.yaml
```

| Flag | Default | Description |
| --- | --- | --- |
| `--corpus PATH` | **required** | Corpus directory produced by `generate.py`. |
| `--engines PATH` | `bench/config/local.engines.yaml` | Engines config file. |
| `--engine NAME` | _(all enabled)_ | Load only the named engine(s). Repeatable. |
| `--sequential` | _(off)_ | Load engines one at a time instead of concurrently. |
| `--timeout SECONDS` | `300` | Per-request timeout in seconds. |

## `execute.py`

Run scenarios against engine(s) and record results. Engines run **sequentially**
— one finishes before the next — because execute measures latency and engines
must not contend. Writes one results JSON per engine: `results/<engine-name>.json`.

```bash
python scripts/execute.py \
  --corpus corpus/ \
  --engines bench/config/local.engines.yaml \
  --select all
```

| Flag | Default | Description |
| --- | --- | --- |
| `--corpus PATH` | **required** | Corpus directory from `generate.py`. |
| `--engines PATH` | `bench/config/local.engines.yaml` | Engines config file. |
| `--engine NAME` | _(all enabled)_ | Run only the named engine(s). Repeatable. For parallel runs across machines, run separate `--engine` invocations and merge with `report.py`. |
| `--select LIST` | `all` | Comma-separated selection: `all`, `conf`, `cap`, `preload`, `inline`, a family (e.g. `CAP02`), or a scenario id (e.g. `CAP02-H-P`). |
| `--max-patients INT` | _(all)_ | Cap the number of patients exercised. |
| `--suite PATH` | `bench/scenarios/tpcqf` | Scenario suite directory. |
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

## `manage_engines.py`

Manage target engines via Docker.

```bash
python scripts/manage_engines.py bootstrap \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local
```

**Positional action** (one of):

| Action | Description |
| --- | --- |
| `pull` | Pull the engine image. |
| `build` | Build the engine image. |
| `up` | Start the engine container. |
| `down` | Stop and remove the engine container. |
| `status` | Show container status. |
| `health` | Probe the engine's `health_path`. |
| `bootstrap` | Pull/build as needed, start, and wait for health. |

| Flag | Default | Description |
| --- | --- | --- |
| `--engines PATH` | `bench/config/engines.example.yaml` | Engines config file. |
| `--engine NAME` | _(all Docker-enabled)_ | Apply only to the named engine(s). Repeatable. |

Actions only apply to engines with `docker.enabled: true`; others are skipped.

## `validate_scenarios.py`

Validate a folder-based suite.

```bash
python scripts/validate_scenarios.py --suite bench/scenarios/tpcqf/suite.yaml
```

| Flag | Default | Description |
| --- | --- | --- |
| `--suite PATH` | `bench/scenarios/tpcqf/suite.yaml` | Suite file (or directory). |

Exit codes: `0` = OK, `1` = validation errors, `2` = suite missing/invalid. Also
flags scenario folders that exist on disk but aren't listed in `scenario_ids`.

## `bootstrap_python_env.sh`

Create the Python virtual environment and install dependencies.

```bash
scripts/bootstrap_python_env.sh --recreate
source .venv/bin/activate
```

| Flag | Description |
| --- | --- |
| `--recreate` | Recreate `.venv` from scratch. |
