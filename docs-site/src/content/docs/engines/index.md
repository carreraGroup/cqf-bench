---
title: Engine guides
description: Configure CQF Bench to benchmark your engine — bring your own endpoint or follow a product-specific guide.
slug: engines
---

CQF Bench compares **engines**: FHIR servers (or gateways) that expose Clinical
Reasoning / CQF operations. Each engine is an entry in your engines config file,
optionally backed by a **product-specific guide** below.

## How engines fit in a run

1. You declare engines in `bench/config/local.engines.yaml` (from
   `engines.example.yaml`).
2. Each engine names an **adapter** that translates engine-neutral scenarios into
   that server's HTTP shape.
3. You tile the Synthea pool into the engines with `load.py --pool … --scale N`,
   then run the query set against each engine with `--engine`. See
   [Compare Engines](/cqf-bench/guides/compare-engines/).

For the full adapter model, see [Engine Adapters](/cqf-bench/concepts/engine-adapters/).

## Product guides

Step-by-step setup for engines we document explicitly:

| Engine | Guide | Adapter | Notes |
| --- | --- | --- | --- |
| **HAPI CQF Ruler** | [HAPI CQF Ruler](/cqf-bench/engines/hapi-cqf-ruler/) | `hapi-cqf-ruler` | Open-source Docker image; includes an engine-specific observed-behavior section for known local benchmark caveats. |
| **Mercury** | [Mercury](/cqf-bench/engines/mercury/) | `mercury-cqf` | Local image workflow with adapter-specific request shaping and engine-specific observed behavior notes. |
| **Other CQF servers** | [Add an engine](/cqf-bench/guides/add-an-engine/) | `generic-cqf` or a product adapter | Add your own YAML block pointing at the server's `base_url`. |

## Bring your own engine

Any CQF-capable endpoint can be benchmarked if you:

1. Add a YAML block with the correct `base_url` and base paths.
2. Pick an adapter (`generic-cqf` when the server already matches scenario
   shapes, or implement a new adapter when it does not).

Walkthrough: **[Add an engine](/cqf-bench/guides/add-an-engine/)**.

## Quick reference

```bash
# Copy template config
cp bench/config/engines.example.yaml bench/config/local.engines.yaml

# Start a documented engine yourself (example: HAPI CQF Ruler) via the tracked
# compose.yaml, then point the engine config at it
docker compose up -d hapi-cqf-ruler
# (alternatively: docker run -d --name hapi-cqf-ruler -p 8081:8080 \
#   --user root -v cqf-bench-hapi-data:/data \
#   -e spring.datasource.url=jdbc:h2:file:/data/h2/cqf-ruler \
#   -e hapi.fhir.cql_enabled=true alphora/cqf-ruler:latest)

# Tile the shipped Synthea pool into one engine, run the query set, report
python scripts/load.py \
  --pool bench/pools/tiny --scale 500 \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local

python scripts/execute_synthea.py \
  --pool bench/pools/tiny --scale 500 \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local

python scripts/report.py results/hapi-cqf-ruler-local.json
```

Field-level schema: [Configuration Reference](/cqf-bench/reference/configuration/).
