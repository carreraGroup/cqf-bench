# Getting Started

A minimal quickstart for running `cqf-bench` against the open-source CQF Ruler
engine, using the four-step **generate → load → execute → report** pipeline.

## Fast Smoke Test

Verify the harness, engine startup, corpus generation, and reporting end to end
against the public reference engine (HAPI CQF Ruler).

**Expected time:** ~10–15 minutes (most of it the first Docker image pull and
engine startup). **Requirements:** Docker running, Python 3.11+, port `8081` free.

```bash
cd cqf-bench

# 0) Local config from tracked templates
cp bench/config/engines.example.yaml bench/config/local.engines.yaml

# 1) Start the reference engine (HAPI CQF Ruler) and wait for health
docker compose up -d hapi-cqf-ruler
#   wait until http://localhost:8081/fhir/metadata returns HTTP 200 (JVM startup)

# 2) Python environment
scripts/bootstrap_python_env.sh --recreate
source .venv/bin/activate

# 3) generate -> load -> execute -> report (small run, resident scenarios)
python scripts/generate.py --out corpus/smoke --scale 100
python scripts/load.py    --corpus corpus/smoke --engines bench/config/local.engines.yaml --engine hapi-cqf-ruler-local
python scripts/execute.py --corpus corpus/smoke --engines bench/config/local.engines.yaml --engine hapi-cqf-ruler-local --select preload
python scripts/report.py
```

Expected: `report.py` writes a branded report pair:

```
results/report.html   # self-contained, shareable
results/report.md     # for GitHub / PRs
```

Open `results/report.html` — the scorecard shows per-engine correctness and
latency; the scenario matrix shows CAP correctness (✓/✗ + p50) and CONF
conformance buckets (success / unsupported / warning / fail). For a preview, see
[examples/reports/](examples/reports/).

If a step fails, the most common causes are: port `8081` in use, Docker not
running, the image still pulling, or the engine not yet healthy — wait for
`http://localhost:8081/fhir/metadata` to return `200` before continuing.

The sections below explain each step in more detail.

## Local config files

```bash
cp bench/config/engines.example.yaml bench/config/local.engines.yaml
```

`bench/config/local.engines.yaml` is local-only and gitignored. Engines are
plain `base_url`s (local or remote) — the pipeline scripts do **no** container
management. The tracked `compose.yaml` is a convenience for standing the
documented engines up locally; you can equally point at a remote endpoint or
start engines any other way (e.g. `docker run`).

## 1) Stand up CQF Ruler (Compose)

```bash
docker compose up -d hapi-cqf-ruler
```

Wait for `http://localhost:8081/fhir/metadata` to return HTTP `200` (HAPI's JVM
startup takes a minute or two). Stop it later with `docker compose down`.

> Prefer not to use Compose? The equivalent direct command is:
> ```bash
> docker run -d --name hapi-cqf-ruler -p 8081:8080 \
>   -e hapi.fhir.cql_enabled=true alphora/cqf-ruler:latest
> ```

## 2) Bootstrap Python environment

```bash
scripts/bootstrap_python_env.sh --recreate
source .venv/bin/activate
```

## 3) The generate → load → execute → report flow

### 3.1 Generate the shared corpus (scale 100)

```bash
python scripts/generate.py --out corpus/smoke --scale 100
```

One shared corpus serves every scenario — there is no `--selectivity` knob;
selectivity is built into the data design (two axes, both banded 20/50/80) and
sampled by each scenario's predicate. `generate.py` also emits the scenario
catalog (CQL libraries, ValueSets, exact expected answers, inline-data templates)
and a `manifest.json`. Useful knobs: `--density`, `--population-mix`,
`--variation/--no-variation`, `--seed`, `--format`.

### 3.2 Load the corpus into the engine

```bash
python scripts/load.py \
  --corpus corpus/smoke \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local
```

Loads all *enabled* engines concurrently by default; `--engine` narrows to one.

### 3.3 Execute scenarios

```bash
python scripts/execute.py \
  --corpus corpus/smoke \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local \
  --select preload
```

Engines run **sequentially** (one finishes before the next) because execute
measures latency and engines must not contend. `--select` chooses scenarios:
`all · conf · cap · preload · inline · <family e.g. CAP02> · <id e.g. CAP02-H-P>`.
Writes `results/<engine-name>.json`.

> Inline (`-I`) scenarios send the data in the request and expect the engine to
> evaluate against only that data. Some engines instead merge it with resident
> data — a non-normative behavior that will show up as a correctness failure for
> that engine. Run `--select inline` against an engine with no resident corpus
> loaded for a clean inline measurement.

### 3.4 Render the report

```bash
python scripts/report.py
```

Writes `results/report.html` and `results/report.md` from every
`results/*.json`. To compare engines run separately (e.g. on different machines),
pass their result files explicitly:

```bash
python scripts/report.py results/mercury-local.json results/hapi-cqf-ruler-local.json
```
