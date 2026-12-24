---
title: Compare Engines
description: Run the same suite against multiple engines and read the side-by-side matrices.
---

The point of CQF Bench is comparison: run the same scenarios, the same data, and
the same scoring rules across multiple engines, then read the results side by
side. This guide shows how.

New to engine setup? Start with [Engine guides](/cqf-bench/engines/) or
[Add an engine](/cqf-bench/guides/add-an-engine/). For HAPI CQF Ruler specifically,
see [HAPI CQF Ruler](/cqf-bench/engines/hapi-cqf-ruler/).

## 1. Configure multiple engines

Your engines config (`bench/config/local.engines.yaml`) can declare any number of
engines. Each names its adapter, base URL, and base paths. The shipped template
(`engines.example.yaml`) includes **HAPI CQF Ruler** and **Mercury**; enable
Mercury only after you have a local benchmark image.

```yaml
engines:
  - name: hapi-cqf-ruler-local
    adapter: hapi-cqf-ruler
    base_url: http://localhost:8081
    cqf_base_path: /fhir
    fhir_base_path: /fhir
    data_base_path: /fhir

  # mercury-local ships disabled in the template; set disabled: false after
  # building mercury-cqf-bench:latest (see Engine guides → Mercury).
  - name: mercury-local
    adapter: mercury-cqf
    base_url: http://localhost:8080
    cqf_base_path: /cqf
    fhir_base_path: /fhir
    data_base_path: /api
    disabled: true
```

See the [Configuration Reference](/cqf-bench/reference/configuration/) for every
field, and [Engine Adapters](/cqf-bench/concepts/engine-adapters/) for adapter
selection.

## 2. Bring the engines up

The pipeline scripts do no Docker management — start each engine yourself, then
point its config block at the running endpoint. The recommended way is the
tracked `compose.yaml`. From the repo root:

```bash
docker compose up -d hapi-cqf-ruler           # start CQF Ruler

# Optional second engine — Mercury is behind the `mercury` Compose profile (not
# started by default) and uses a local-only image. Enable mercury-local in YAML
# first, then bring it up (this also starts CQF Ruler):
docker compose --profile mercury up -d        # also start Mercury (local image)
```

The required Mercury env vars are baked into `compose.yaml`; build
`mercury-cqf-bench:latest` yourself, or set a build context in
`compose.override.yaml` (template: `compose.override.yaml.example`). Stop
everything with `docker compose down`.

Health-check each one (expect HTTP `200`):

```bash
curl http://localhost:8081/fhir/metadata
# curl http://localhost:8080/cqf/metadata
```

Alternatively, with `docker run`:

```bash
docker run -d --name hapi-cqf-ruler -p 8081:8080 \
  --user root -v cqf-bench-hapi-data:/data \
  -e spring.datasource.url=jdbc:h2:file:/data/h2/cqf-ruler \
  -e hapi.fhir.cql_enabled=true alphora/cqf-ruler:latest

# docker run -d --name mercury-cqf-bench -p 8080:8080 \
#   -e MERCURY_PACKS=interoperability \
#   -e MERCURY_INTEROPERABILITY_PACK_ENABLED=true \
#   -e MALLOC_ARENA_MAX=2 \
#   -e MERCURY_ROCKS_DISABLE_WAL=true \
#   mercury-cqf-bench:latest
```

## 3. Use identical, fair inputs

For a fair comparison, every engine must see the same data. The shipped Synthea
pool tiles deterministically, so a fixed `(pool, scale, seed)` produces byte-for-byte
identical patients for every engine — keep those three constant across engines:

```bash
# one pool, one scale, one seed → identical data for every engine
POOL=bench/pools/tiny; SCALE=5000; SEED=0
```

Differences should come from the engines, not the inputs.

### Fairness considerations

- **Resource limits** — if you compare local containers, give them equal CPU and
  memory. The `compose.yaml` fairness caps (cpu/memory limits) are set per
  service so numbers are comparable; if you use `docker run` instead, pass
  identical `--cpus`, `--memory`, and `--cpuset-cpus` flags to each container.
- **Warmup** — the suite issues warmup requests before timing; keep
  `warmup_requests` consistent.

## 4. Load and execute each engine

Load the tiled pool into both engines (concurrently by default), then execute each
engine sequentially. `execute_synthea.py` measures latency, so engines must not
contend — run it one engine at a time, writing a per-engine results file. Pass the
same `--pool`/`--scale`/`--seed` throughout:

```bash
python scripts/load.py \
  --pool "$POOL" --scale "$SCALE" --seed "$SEED" \
  --engines bench/config/local.engines.yaml

python scripts/execute_synthea.py \
  --pool "$POOL" --scale "$SCALE" --seed "$SEED" \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local

python scripts/execute_synthea.py \
  --pool "$POOL" --scale "$SCALE" --seed "$SEED" \
  --engines bench/config/local.engines.yaml \
  --engine mercury-local
```

Each `execute_synthea.py` run writes `results/<engine-name>.json`. `report.py` then
merges every results file into a single side-by-side report. `mercury-local` is
disabled in the default template; remove `disabled` (and bootstrap the image) before
executing it.

## 5. Read the side-by-side matrices

Render every per-engine results file into one merged report:

```bash
python scripts/report.py \
  results/hapi-cqf-ruler-local.json \
  results/mercury-local.json
```

The Markdown report adds a result column per engine, so you can scan a query row
across engines:

```markdown
| Scenario | hapi-cqf-ruler-local | mercury-local |
|---|---|---|
| Q02 | ✅ 21.0ms | ✅ 14.6ms |
| Q06 | ❌ — | ✅ 44.1ms |
```

A few interpretation tips:

- Compare **correctness first, time second.** A faster engine that disagrees with
  the tally on any patient is not "winning" — its row will be ❌ with no time.
- An `UNSUPPORTED` cell means that engine does not offer per-patient
  `Library/$evaluate` — informative (a population-only engine surfaces here), not a
  comparison of speed.
- Differential power: when two engines both PASS a query, they agree with the tally
  and therefore with each other; a split (one ✅, one ❌) is a pinned finding worth
  investigating.

## 6. Keep the comparison reproducible

Each per-engine JSON records the `pool_sha256` and scale. To re-run a comparison
later, use the same pool and the same `--scale` / `--seed` — tiling is deterministic,
so the patient set (and thus the expected answers) is identical. Archive the
`results/*.json` files alongside the `(pool, scale, seed)` you used so others can
reproduce your numbers. See [Publish Results](/cqf-bench/guides/publish-results/).
