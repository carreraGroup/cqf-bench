---
title: Mercury
description: Run CQF Bench against Mercury with the mercury-cqf adapter, including preload and inline capability scenarios.
---

**Mercury** is supported in CQF Bench through the `mercury-cqf` adapter and a
template engine entry in `bench/config/engines.example.yaml`.

Use this guide for local Mercury runs and side-by-side comparison against HAPI
or other engines.

## Template entry

In `bench/config/engines.example.yaml` the engine is named
**`mercury-local`**.

| Setting | Value |
| --- | --- |
| `adapter` | `mercury-cqf` |
| `base_url` | `http://localhost:8080` |
| `cqf_base_path` | `/cqf` |
| `fhir_base_path` | `/fhir` |
| `data_base_path` | `/api` |
| Docker image | `mercury-cqf-bench:latest` (local build) |
| Host port | `8080` → container `8080` |
| Health check | `GET http://localhost:8080/cqf/metadata` |

Copy the template:

```bash
cp bench/config/engines.example.yaml bench/config/local.engines.yaml
```

## Start the server

The pipeline scripts do no Docker management — start the container yourself, then
point the engine config at it. Mercury uses a local image, and the environment
variables below are **required** (without them ingest returns 403 or the
container OOMs):

```bash
docker run -d --name mercury-cqf-bench -p 8080:8080 \
  -e MERCURY_PACKS=interoperability \
  -e MERCURY_INTEROPERABILITY_PACK_ENABLED=true \
  -e MALLOC_ARENA_MAX=2 \
  -e MERCURY_ROCKS_DISABLE_WAL=true \
  mercury-cqf-bench:latest
```

Verify:

```bash
curl http://localhost:8080/cqf/metadata
```

Expect HTTP `200` from `http://localhost:8080/cqf/metadata`. To stop and remove
the container: `docker rm -f mercury-cqf-bench`.

## Capability scenarios

The TPCQF suite exercises both preload (`CAP###-P`) and inline (`CAP###-I`)
capability scenarios against Mercury.

## What the `mercury-cqf` adapter does

- Rewrites setup data loads to Mercury’s data endpoint shape.
- Routes `Library/$evaluate` calls to instance form (`/Library/{id}/$evaluate`)
  when library ids are known.
- Normalizes payload details for Mercury’s canonical/library parameter handling.

Scenario files stay engine-neutral; engine-specific request shaping is done in
the adapter.

## Run the benchmark

```bash
python scripts/generate.py --out corpus/ --scale 100

python scripts/load.py \
  --corpus corpus/ \
  --engines bench/config/local.engines.yaml \
  --engine mercury-local

python scripts/execute.py \
  --corpus corpus/ \
  --engines bench/config/local.engines.yaml \
  --engine mercury-local \
  --select all

python scripts/report.py results/mercury-local.json
```

`execute.py` writes `results/mercury-local.json`; `report.py` renders the HTML +
Markdown artifacts.

## Observed behavior (May 28, 2026)

These notes are engine-specific observations from local benchmark runs.

- Mercury executed full `TPCQF` runs with stable transport in the tested setup.
- In full capability validation at scale 100, Mercury passed CAP scenarios that
  match currently supported operations, including CAP002/CAP003 parity and
  correctness checks for CAP004, CAP006, CAP008, and CAP011.
- Preload-library and preload-data paths behaved consistently after lifecycle
  cleanup fixes in the harness.

For reproducible comparisons, record:

1. the corpus parameters (`--scale`, `--seed`) and the executed `--select` set,
2. scale and timeout,
3. image tag and digest (or local build commit),
4. report JSON artifacts.

## Related

- [Engine guides](/cqf-bench/engines/)
- [Engine Adapters](/cqf-bench/concepts/engine-adapters/)
- [Compare Engines](/cqf-bench/guides/compare-engines/)
