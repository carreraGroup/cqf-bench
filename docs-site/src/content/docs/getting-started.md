---
title: Getting Started
description: Run CQF Bench end to end against the open-source HAPI CQF Ruler engine.
---

This is a minimal quickstart for running CQF Bench against the open-source
**HAPI CQF Ruler** engine. By the end you will have generated synthetic data,
loaded it into a running engine, executed the suite, and produced a report.

If you have not set up prerequisites yet, see [Installation](/cqf-bench/installation/)
first. This quickstart uses [HAPI CQF Ruler](/cqf-bench/engines/hapi-cqf-ruler/);
to benchmark another server, see [Engine guides](/cqf-bench/engines/).

## 1. Create your local config

CQF Bench keeps machine-specific values out of version control. Copy the tracked
templates into local, gitignored files:

```bash
cp bench/config/engines.example.yaml bench/config/local.engines.yaml
```

`bench/config/local.engines.yaml` is gitignored and is where your real values
live. The localhost endpoints in the example file are valid defaults for local
runs.

## 2. Stand up HAPI CQF Ruler

The pipeline scripts do no Docker management — you start the engine yourself and
point the engine config at the running endpoint. The repo ships a tracked
`compose.yaml`, which is the recommended way to start the documented engines.
From the repo root:

```bash
docker compose up -d hapi-cqf-ruler          # start CQF Ruler
```

Then health-check it (JVM startup takes ~1-2 min):

```bash
curl http://localhost:8081/fhir/metadata
```

A healthy engine returns HTTP `200` from `http://localhost:8081/fhir/metadata`.
To stop and remove the engines later: `docker compose down`.

Alternatively, with `docker run`:

```bash
docker run -d --name hapi-cqf-ruler -p 8081:8080 \
  -e hapi.fhir.cql_enabled=true alphora/cqf-ruler:latest
```

## 3. Bootstrap the Python environment

```bash
scripts/bootstrap_python_env.sh --recreate
source .venv/bin/activate
```

The only runtime dependency is PyYAML; the bootstrap script creates a virtual
environment and installs it.

## 4. Run the four-step flow

CQF Bench separates **generate → load → execute → report** so you build one
shared corpus once, load it once, and execute the suite many times without
regenerating or reloading.

### 4.1 Generate the shared corpus (scale 100)

```bash
python scripts/generate.py \
  --out corpus/ \
  --scale 100
```

- `--out` is the corpus directory that all later steps read.
- `--scale` is the number of synthetic patients — the only size axis.
- The corpus is **one shared dataset** (TPC-H style) used by every scenario, not
  per-scenario data. Selectivity is baked into the data design — two axes
  (resource-level within a patient and population-level across patients, banded
  20/50/80) that each scenario's predicate samples — so there is no selectivity
  knob to set here.

Optional flags: `--density 100` (conditions per patient), `--population-mix
20,50,80`, `--variation` / `--no-variation`, `--seed 0`, `--format
ndjson-zst|ndjson-gz|ndjson`, `--shard-size 50000`.

### 4.2 Load the corpus into the engine

```bash
python scripts/load.py \
  --corpus corpus/ \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local
```

This streams the corpus into the engine over HTTP. By default `load.py` loads
all enabled engines concurrently; use `--engine NAME` (repeatable) to target
specific engines, `--sequential` to load one at a time, and `--timeout SECONDS`
to adjust the per-request timeout.

### 4.3 Execute the suite

```bash
python scripts/execute.py \
  --corpus corpus/ \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local \
  --select all
```

`execute.py` runs scenarios against engines **sequentially** — one engine
finishes before the next so latency measurements never contend. Pick what runs
with `--select` (comma-separated): `all`, `conf`, `cap`, `preload`, `inline`, a
family such as `CAP02`, or a single scenario id such as `CAP02-H-P`. Other
options: `--engine NAME` (repeatable), `--max-patients N`, `--suite
bench/scenarios/tpcqf`, `--timeout SECONDS`, and `--out results`.

It writes one results JSON per engine: `results/<engine-name>.json`.

### 4.4 Render the report

```bash
python scripts/report.py
```

With no arguments, `report.py` renders every `results/*.json` into a branded,
self-contained `results/report.html` plus `results/report.md`. Pass specific
files to combine them in one report:

```bash
python scripts/report.py \
  results/mercury-local.json \
  results/hapi-cqf-ruler-local.json
```

Options: `--dir results` (where to look when no files are given) and `--out
results/report` (output path stem).

All three of generate, load, and execute show a progress bar as they run.

See [Output Format](/cqf-bench/reference/output-format/) for the full schema.

## Next steps

- [Run Your First Benchmark](/cqf-bench/guides/run-your-first-benchmark/) — a more
  detailed walkthrough.
- [Compare Engines](/cqf-bench/guides/compare-engines/) — run the same suite
  against multiple engines.
- [CLI Reference](/cqf-bench/reference/cli/) — every script and flag.
