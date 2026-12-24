# Getting Started

A minimal quickstart for running `cqf-bench` against the open-source CQF Ruler engine, using
the **load → execute → report** flow over a shipped Synthea reference pool. See
[docs/SYNTHEA_CORPUS.md](docs/SYNTHEA_CORPUS.md) for how the data layer works.

## Fast Smoke Test

Verify the harness, engine startup, data load, and reporting end to end against the public
reference engine (HAPI CQF Ruler). No Synthea run is needed — the ~300-patient `tiny` pool
ships in the repo and is tiled to the scale you ask for at load time.

**Expected time:** ~10–15 minutes (most of it the first Docker image pull and engine startup).
**Requirements:** Docker running, Python 3.10+, port `8081` free.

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

# 3) load -> execute -> report (10 patients tiled from the in-git tiny pool)
python scripts/load.py            --pool bench/pools/tiny --scale 10 --engine hapi-cqf-ruler-local
python scripts/execute_synthea.py --pool bench/pools/tiny --scale 10 --engine hapi-cqf-ruler-local --out results
python scripts/report.py --dir results
```

Expected: `report.py` writes a branded report pair:

```
results/report.html   # self-contained, shareable
results/report.md     # for GitHub / PRs
```

`execute_synthea.py` prints a differential table (each query's engine population count vs the
frozen tally answer key). Add `--mode measure` for whole-cohort `$evaluate-measure` (patients/s).
To run the fixture-backed `Q10–Q19` against their published expected counts, run
`python scripts/execute_fixtures.py --engine <fresh-empty-engine>`. Open `results/report.html` —
the scorecard shows per-engine correctness and latency.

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
>   --user root -v cqf-bench-hapi-data:/data \
>   -e spring.datasource.url=jdbc:h2:file:/data/h2/cqf-ruler \
>   -e hapi.fhir.cql_enabled=true alphora/cqf-ruler:latest
> ```

## 2) Bootstrap Python environment

```bash
scripts/bootstrap_python_env.sh --recreate
source .venv/bin/activate
```

## 3) The load → execute → report flow

### 3.1 Load a Synthea corpus at the scale you want

```bash
python scripts/load.py --pool bench/pools/tiny --scale 100 \
  --engines bench/config/local.engines.yaml --engine hapi-cqf-ruler-local
```

`--scale N` tiles the shipped reference pool to N patients and streams them straight into the
engine — **no Synthea run, no intermediate files**. Loads all *enabled* engines concurrently
by default; `--engine` narrows to one. `--seed S` makes the tiled patient ids reproducible
(so `execute` addresses the same patients). (Synthea itself is a maintainer step —
`scripts/build_pool.py` — used only to build or refresh the shipped pool.)

### 3.2 Execute the query set

```bash
python scripts/execute_synthea.py --pool bench/pools/tiny --scale 100 \
  --engines bench/config/local.engines.yaml --engine hapi-cqf-ruler-local --out results
```

Engines run **sequentially** (execute measures latency; engines must not contend). Each query
is checked per patient against the frozen tally answer key (correctness-gated latency). Add
`--mode measure` for whole-cohort `$evaluate-measure` (patients/s throughput), or `--reset-cache`
to clear an engine's compiled-CQL caches first. Writes `results/<engine-name>.json`.

Run the fixture-backed `Q10–Q19` against their published expected `$evaluate-measure` counts
(correctness anchors) with `python scripts/execute_fixtures.py --engine <dedicated-empty-engine>`.
They reuse resource ids, so they need a dedicated, empty engine — not one loaded with a pool.

### 3.3 Render the report

```bash
python scripts/report.py --dir results
```

Writes `results/report.html` and `results/report.md` from every `results/*.json`. To compare
engines run separately (e.g. on different machines), pass their result files explicitly:

```bash
python scripts/report.py results/mercury-local.json results/hapi-cqf-ruler-local.json
```
