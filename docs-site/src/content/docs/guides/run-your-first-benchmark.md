---
title: Run Your First Benchmark
description: A detailed walkthrough of loading a scaled Synthea pool, executing the query set, and reading the report.
---

This guide walks through a complete benchmark run against a single engine, with
explanations of what each step does and how to verify it. It assumes you have
completed [Installation](/cqf-bench/installation/).

## Goal

Tile the shipped Synthea reference pool to 500 patients, load it into HAPI CQF
Ruler, run the Synthea-native query set (`Q01`–`Q09`) against it, and produce a
report you can read. For the data model behind the pool, see
[Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/).

## Step 0 — Activate your environment

```bash
cd cqf-bench
source .venv/bin/activate
```

If `.venv` doesn't exist yet, run `scripts/bootstrap_python_env.sh --recreate`
first.

## Step 1 — Confirm the engine is healthy

The pipeline scripts do no Docker management — you start the engine yourself and
point the engine config at it. Health-check the running endpoint:

```bash
curl http://localhost:8081/fhir/metadata
```

Expect HTTP `200` from `http://localhost:8081/fhir/metadata`. If it isn't up,
start it with the tracked `compose.yaml` from the repo root (JVM startup takes
~1-2 min):

```bash
docker compose up -d hapi-cqf-ruler
```

Alternatively, with `docker run`:

```bash
docker run -d --name hapi-cqf-ruler -p 8081:8080 \
  --user root -v cqf-bench-hapi-data:/data \
  -e spring.datasource.url=jdbc:h2:file:/data/h2/cqf-ruler \
  -e hapi.fhir.cql_enabled=true alphora/cqf-ruler:latest
```

## Step 2 — Inspect the reference pool

The shipped pool lives in the repo — no generation step. Confirm it is present and
read its manifest:

```bash
cat bench/pools/tiny/manifest.json
```

The manifest records the pool `scale` (patient count), `pool_sha256`, the shard
files, and provenance (`synthea_version`, `seed`, `region`). `load.py` tiles this
pool up to whatever `--scale` you ask for.

## Step 3 — Load a scaled pool into the engine

```bash
python scripts/load.py \
  --pool bench/pools/tiny \
  --scale 500 \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local
```

What this does:

- Tiles the reference pool up to **500 patients** by deterministic tiling and
  streams the resources into the engine over HTTP — no Synthea run, no intermediate
  files.
- `--scale 500` resolves to the fewest whole tiles that cover 500, truncated to
  exactly 500 patients.
- `--seed` (default `0`) fixes the tiled patient ids. Tiling is deterministic, so
  the same `(pool, scale, seed)` reproduces the same patients every time.

By default all enabled engines load concurrently; `--engine` limits the load to a
single engine.

## Step 4 — Execute the query set

```bash
python scripts/execute_synthea.py \
  --pool bench/pools/tiny \
  --scale 500 \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local
```

- Evaluates the Synthea-native query set (`Q01`–`Q09`) per patient via
  `Library/$evaluate`, and checks each answer against the frozen **tally** answer
  key shipped with the pool.
- Pass the **same** `--pool`, `--scale`, and `--seed` you loaded with, so the runner
  addresses exactly the patients the loader created.
- Correctness is **differential**: an engine passes a query only if it agrees with
  the tally on *every* patient. An engine without per-patient `Library/$evaluate`
  surfaces as `UNSUPPORTED`.
- Execution runs engines **sequentially** so latency isn't distorted by contention.
  It writes `results/<engine-name>.json` (here `results/hapi-cqf-ruler-local.json`).

## Step 5 — Read the report

Render the per-engine results JSON into branded HTML + Markdown:

```bash
python scripts/report.py
```

`report.py` with no arguments renders all `results/*.json`; pass specific files
to limit it. It writes `results/report.html` and `results/report.md`. Open the
Markdown file for the results matrix.

Interpreting results:

- Each query row is PASS only when the engine agrees with the tally on every
  patient; timing appears only on PASS.
- A `FAIL` note such as `got 3 want 4` means the engine returned a success status
  but the wrong answer for at least one patient.
- An `UNSUPPORTED` row means the engine does not offer per-patient
  `Library/$evaluate` — a capability finding, not a failure.

See [Results](/cqf-bench/concepts/results/) and
[Output Format](/cqf-bench/reference/output-format/) for details.

## Scaling up

Once a small run is clean, increase `--scale` (e.g. `5000`, `50000`) to observe how
latency grows. There is nothing to regenerate — the same pool tiles up to any scale,
and because the answer key composes (`answer(k·pool) = k·answer(pool)`), the tally
stays exact. The in-git `tiny` pool repeats patients at large scale; for a realistic
large corpus, fetch the `standard` (10k) or `blaze` (100k) tier (see
[Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/#distribution-tiers--nothing-large-in-git)).

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| Load errors during `load.py` | Engine rejected the resources; check the printed HTTP status and body. |
| Query rows all `UNSUPPORTED` | Engine lacks per-patient `Library/$evaluate`. |
| `got … want …` notes | CQL evaluated but returned an unexpected value for some patient — the engine disagrees with the tally. |
| Scale mismatch between load and execute | `--pool`, `--scale`, and `--seed` must match across `load.py` and `execute_synthea.py` so the same patient ids are addressed. |
