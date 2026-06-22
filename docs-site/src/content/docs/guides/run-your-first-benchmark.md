---
title: Run Your First Benchmark
description: A detailed walkthrough of generating data, loading it, executing the suite, and reading the report.
---

This guide walks through a complete benchmark run against a single engine, with
explanations of what each step does and how to verify it. It assumes you have
completed [Installation](/cqf-bench/installation/).

## Goal

Run the `TPCQF` suite at scale 100 against HAPI CQF Ruler, and produce a report
you can read.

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
  -e hapi.fhir.cql_enabled=true alphora/cqf-ruler:latest
```

## Step 2 — Validate the suite

A quick structural check before spending time on a run:

```bash
python scripts/validate_scenarios.py --suite bench/scenarios/tpcqf/suite.yaml
```

You should see `Scenario validation OK: <N> scenarios ...`.

## Step 3 — Generate the shared corpus

```bash
python scripts/generate.py \
  --out corpus/ \
  --scale 100
```

What this does:

- Builds one shared TPC-H-style corpus that **all** scenarios sample, plus a
  scenario catalog, under `corpus/`.
- `--scale 100` generates data for 100 synthetic patients.
- Selectivity is **baked into the data design** — two axes (resource-level within
  a patient and population-level across patients, both banded 20/50/80) that each
  scenario's predicate samples. There is no `--selectivity` knob.

The generator is deterministic: the same `--scale` (and `--seed`) produce the
same corpus every time, so result counts are stable.

## Step 4 — Load the corpus into the engine

```bash
python scripts/load.py \
  --corpus corpus/ \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local
```

This streams the corpus into the engine over HTTP, preloading the libraries,
measures, valuesets, and resident data the scenarios reference. By default all
enabled engines load concurrently; `--engine` limits the load to a single engine.

## Step 5 — Execute the suite

```bash
python scripts/execute.py \
  --corpus corpus/ \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local \
  --select all
```

- `--select all` runs every scenario; narrow it to `conf`, `cap`, `preload`,
  `inline`, a family (`CAP02`), or an id (`CAP02-H-P`).
- Inline scenarios inject their corpus payloads at request time.
- Execution runs scenarios **sequentially** per engine so latency isn't distorted
  by contention. It writes `results/<engine-name>.json` (here
  `results/hapi-cqf-ruler-local.json`).

## Step 6 — Read the report

Render the per-engine results JSON into branded HTML + Markdown:

```bash
python scripts/report.py
```

`report.py` with no arguments renders all `results/*.json`; pass specific files
to limit it. It writes `results/report.html` and `results/report.md`. Open the
Markdown file for the conformance and capability matrices.

Interpreting results:

- **Conformance** rows are PASS/FAIL by HTTP class — they tell you which
  operations the engine exposes correctly.
- **Capability** rows are PASS only when the response is both successful and
  correct; timing appears only on PASS.
- A `FAIL` note such as `incorrect result` means the engine returned a success
  status but the wrong answer.

See [Results](/cqf-bench/concepts/results/) and
[Output Format](/cqf-bench/reference/output-format/) for details.

## Scaling up

Once a small run is clean, increase `--scale` (e.g. `1000`, `10000`) to observe
how latency grows. Generate the corpus once at the target scale, load it once,
then execute as many times as you like.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| Load errors during `load.py` | Engine rejected the corpus; check the printed HTTP status and body. |
| Capability rows all `unsupported` | Engine lacks the operation or the required capability tag is missing. |
| `incorrect result` notes | CQL evaluated but returned an unexpected value — check the scenario's predicate band and validators. |
| `not executed` in the matrix | Scenario was skipped for that engine (missing capability) or filtered out by `--select`. |
