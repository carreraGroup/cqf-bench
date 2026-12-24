---
title: Getting Started
description: Run CQF Bench end to end against the open-source HAPI CQF Ruler engine.
---

This is a minimal quickstart for running CQF Bench against the open-source
**HAPI CQF Ruler** engine. By the end you will have loaded realistic synthetic
data into a running engine, executed the query set, and produced a report.

CQF Bench ships a small **Synthea reference pool** in the repo and tiles it up to
any patient count at load time — so there is no data-generation step for you to run.
See [Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/) for how
that works.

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
  --user root -v cqf-bench-hapi-data:/data \
  -e spring.datasource.url=jdbc:h2:file:/data/h2/cqf-ruler \
  -e hapi.fhir.cql_enabled=true alphora/cqf-ruler:latest
```

## 3. Bootstrap the Python environment

```bash
scripts/bootstrap_python_env.sh --recreate
source .venv/bin/activate
```

The only runtime dependency is PyYAML; the bootstrap script creates a virtual
environment and installs it.

## 4. Run the three-step flow

For a normal run there are three steps — **load → execute → report**. Data
generation is not one of them: `load.py` tiles the shipped reference pool to the
scale you ask for and streams it straight into the engine. (Building the pool from
Synthea is a maintainer-only step — see [below](#maintainer-only-building-a-pool).)

### 4.1 Load a scaled pool into the engine

```bash
python scripts/load.py \
  --pool bench/pools/tiny \
  --scale 500 \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local
```

- `--pool` is the shipped Synthea reference pool (`bench/pools/tiny` is in the
  repo).
- `--scale N` is the patient count to generate by deterministic tiling — no Synthea
  run, no intermediate files. It resolves to the fewest whole tiles that cover N,
  truncated to exactly N patients.
- `--seed S` (default `0`) fixes the tiled patient ids so `execute` addresses the
  same patients.

By default `load.py` loads all enabled engines concurrently; use `--engine NAME`
(repeatable) to target specific engines, `--sequential` to load one at a time, and
`--timeout SECONDS` to adjust the per-request timeout.

### 4.2 Execute the query set

```bash
python scripts/execute_synthea.py \
  --pool bench/pools/tiny \
  --scale 500 \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local
```

`execute_synthea.py` evaluates the **Synthea-native query set** (`Q01`–`Q09`)
per patient via `Library/$evaluate`, checks every answer against the frozen
**tally** answer key, and runs engines **sequentially** so latency never contends.
Pass the **same** `--pool`, `--scale`, and `--seed` you loaded with, so the runner
addresses exactly the patients the loader created.

Correctness is **differential**: an engine passes a query only if it agrees with the
tally on *every* patient (so ≥2 engines agreeing with the tally agree with each
other). An engine without per-patient `Library/$evaluate` surfaces as `UNSUPPORTED`
— a capability finding, not a failure. Other options: `--engine NAME` (repeatable),
`--max-patients N`, `--answer-key PATH`, `--timeout SECONDS`, and `--out results`.

It writes one results JSON per engine: `results/<engine-name>.json`.

### 4.3 Render the report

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

Both load and execute show a progress bar as they run.

See [Output Format](/cqf-bench/reference/output-format/) for the full schema.

## Maintainer-only: building a pool

Users never run Synthea. If you are refreshing or building a reference pool from a
Synthea FHIR output directory (a maintainer task), the steps are:

```bash
python scripts/build_pool.py --fhir-dir <synthea/output/fhir> --out bench/pools/tiny \
    --synthea-version <ver> --seed <s> --region <state>
python scripts/profile.py --pool bench/pools/tiny   # fingerprint + selectivity spectrum
```

See [Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/) for the
full data model.

## Next steps

- [Run Your First Benchmark](/cqf-bench/guides/run-your-first-benchmark/) — a more
  detailed walkthrough.
- [Compare Engines](/cqf-bench/guides/compare-engines/) — run the same suite
  against multiple engines.
- [CLI Reference](/cqf-bench/reference/cli/) — every script and flag.
