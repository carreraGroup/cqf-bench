---
title: HAPI CQF Ruler
description: Run CQF Bench against the open-source HAPI CQF Ruler Docker image — the recommended local engine for first benchmarks and release comparisons.
---

**HAPI CQF Ruler** is an open-source CQF server packaged as Docker
(`alphora/cqf-ruler`). CQF Bench ships a ready-made config entry and a dedicated
**`hapi-cqf-ruler`** adapter so the TPCQF suite runs without hand-editing
scenario paths for HAPI's GET/POST and instance-level operation conventions.

This is the engine used in [Getting Started](/cqf-bench/getting-started/) and the
recommended target for a first **release benchmark**, since its image is public.
See [Mercury](/cqf-bench/engines/mercury/) for the other documented engine.

## Template entry

In `bench/config/engines.example.yaml` the engine is named
**`hapi-cqf-ruler-local`**:

| Setting | Value |
| --- | --- |
| `adapter` | `hapi-cqf-ruler` |
| `base_url` | `http://localhost:8081` |
| `cqf_base_path` / `fhir_base_path` / `data_base_path` | `/fhir` |
| Docker image | `alphora/cqf-ruler:latest` |
| Host port | `8081` → container `8080` |
| Health check | `GET http://localhost:8081/fhir/metadata` |

Copy the template to your local config:

```bash
cp bench/config/engines.example.yaml bench/config/local.engines.yaml
```

## Start the server

Requires Docker. The pipeline scripts do no Docker management — start the
engine yourself, then point the engine config at it. The recommended way is the
tracked `compose.yaml`, which bakes in the CQL-enabled env and fairness caps.
From the repo root:

```bash
docker compose up -d hapi-cqf-ruler
```

Verify (JVM startup takes ~1-2 min):

```bash
curl http://localhost:8081/fhir/metadata
```

Expect HTTP `200` from `http://localhost:8081/fhir/metadata`.

To stop and remove the engines:

```bash
docker compose down
```

Alternatively, with `docker run`:

```bash
docker run -d --name hapi-cqf-ruler -p 8081:8080 \
  --user root -v cqf-bench-hapi-data:/data \
  -e spring.datasource.url=jdbc:h2:file:/data/h2/cqf-ruler \
  -e hapi.fhir.cql_enabled=true alphora/cqf-ruler:latest
```

## Capability scenarios

CQF Bench evaluates the pool-backed queries (`Q01`–`Q09`) per patient via
`Library/$evaluate` against resident data, plus the fixture-backed correctness
anchors (`Q10`–`Q19`, which need a fresh, empty engine) and the `CONF###`
conformance operations. Queries the engine
can't evaluate per patient surface as `UNSUPPORTED`; conformance operations an image
doesn't implement are `UNSUPPORTED` / `WARNING` rather than failed.

## What the `hapi-cqf-ruler` adapter does

Scenarios are written in an engine-neutral shape. The adapter applies HAPI-specific
rewrites at run time:

- **GET → POST** for `/Library/$evaluate` and `/Measure/$evaluate-measure` when
  the scenario specifies GET — query parameters become a `Parameters` body.
- **Type-level → instance-level paths** — e.g. `/Library/$evaluate` becomes
  `/Library/{id}/$evaluate` when a library id is known, and measure operations
  similarly use `/Measure/{id}/$…`.
- **Parameter cleanup** — drops redundant `library` / `measure` parameters from
  the body after paths are rewritten to avoid canonical mismatches.
- **Setup data POST** — for `path_role: data` setup calls, posts to `/` on the
  data base path as Ruler expects.

You should not fork scenarios for HAPI; keep changes in the adapter. Details:
[Engine Adapters](/cqf-bench/concepts/engine-adapters/#what-adapters-do-in-practice).

## Run the benchmark

With Python env active (`scripts/bootstrap_python_env.sh`):

```bash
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

For the load → execute → report flow with explanations, follow
[Getting Started](/cqf-bench/getting-started/#4-run-the-three-step-flow) or
[Run Your First Benchmark](/cqf-bench/guides/run-your-first-benchmark/).

Reports: `results/hapi-cqf-ruler-local.json`, plus `results/report.html` and
`results/report.md` from `report.py`.

## Compare against other engines

Load the same `(pool, scale, seed)`, run `execute_synthea.py` once per engine with
`--engine`, then merge the per-engine results files with `report.py`. See
[Compare Engines](/cqf-bench/guides/compare-engines/).

## Container environment

The HAPI image needs CQL enabled, which `compose.yaml` sets via
`hapi.fhir.cql_enabled=true` (the same as `-e hapi.fhir.cql_enabled=true` on the
`docker run` alternative). Add further env vars if your image documents
additional variables. Pin the image tag (instead of `:latest`) when publishing
reproducible results, and record the digest in your results bundle
([Publish Results](/cqf-bench/guides/publish-results/)).

The image's default database is in memory, so it loses its data whenever the container
stops. `compose.yaml` stores it in the `cqf-bench-hapi-data` volume instead. Loaded data
now outlives `docker compose down`: use `docker compose down -v`, or
`python scripts/snapshot.py reset --engine hapi-cqf-ruler-local`, to start empty. Do not
compare query times between the in-memory and on-disk setups.

For fair local comparisons, keep HAPI and Mercury on the same CPU and memory
limits. The `compose.yaml` fairness caps (cpu/memory limits) are set per service
so numbers are comparable; if you use `docker run` instead, pass identical
`--cpus`, `--memory`, and `--cpuset-cpus` flags to each container.

## Troubleshooting

| Symptom | Things to check |
| --- | --- |
| Connection refused on `curl .../metadata` | Container not running; port `8081` in use by another process; JVM still starting (~1-2 min). |
| Query rows `UNSUPPORTED` | Image does not offer per-patient `Library/$evaluate`. |
| Conformance `UNSUPPORTED` / `WARNING` | Expected for unimplemented ops — compare across engines, not only HAPI. |
| Query `FAIL` with HTTP 200 | CQL correctness — the engine disagrees with the tally on some patient, not adapter config. |
| Pull errors | Registry access; try `docker pull alphora/cqf-ruler:latest` manually. |

Port conflict with another engine? Default ports in the template: Mercury
`8080`, HAPI CQF Ruler `8081` — only run simultaneous containers if each port is free.

## Observed behavior (May 28, 2026)

These notes are intentionally engine-specific and should be read as
implementation observations, not framework rules.

:::note
These are dated observations from specific local runs, not current guarantees.
Equivalent behavior surfaces today as query-set (`Q##`) disagreements with the
tally. Re-run against your own image and pin your own numbers.
:::

- In full runs, HAPI often returns HTTP `200` but still fails correctness
  validation (wrong result content/shape). This is scored as `FAIL` by design.
- Value-set queries that share the same terminology semantics over the same data
  tend to track together (same pass/fail pattern).
- During some local runs, the container showed startup/restart instability
  (`connection reset by peer`) around benchmark execution windows. Treat those
  runs as transport-invalid and re-run after health stabilizes.

For reproducible comparisons, record:

1. the data parameters — `(pool, scale, seed)` — and the `pool_sha256`,
2. per-request timeout,
3. image tag and digest,
4. report JSON artifacts.

## Remote HAPI / non-Docker

To benchmark a Ruler instance running elsewhere:

1. Copy the `hapi-cqf-ruler-local` block to a new `name`.
2. Set `base_url` to your reachable host.
3. Keep `adapter: hapi-cqf-ruler` so request rewriting still applies.

See also [Add an engine](/cqf-bench/guides/add-an-engine/) for headers and
tokens.

## Related

- [Engine guides](/cqf-bench/engines/) — index of product setup pages
- [Add an engine](/cqf-bench/guides/add-an-engine/) — BYO / custom endpoints
- [Compare Engines](/cqf-bench/guides/compare-engines/) — side-by-side matrices
