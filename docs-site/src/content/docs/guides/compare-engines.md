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
  -e hapi.fhir.cql_enabled=true alphora/cqf-ruler:latest

# docker run -d --name mercury-cqf-bench -p 8080:8080 \
#   -e MERCURY_PACKS=interoperability \
#   -e MERCURY_INTEROPERABILITY_PACK_ENABLED=true \
#   -e MALLOC_ARENA_MAX=2 \
#   -e MERCURY_ROCKS_DISABLE_WAL=true \
#   mercury-cqf-bench:latest
```

## 3. Use identical, fair inputs

For a fair comparison, every engine must see the same data. Generate the shared
corpus once, then load and execute against each engine from that same corpus:

```bash
python scripts/generate.py \
  --out corpus/ \
  --scale 1000
```

Keep `--scale` (and `--seed`) constant across engines. Selectivity is baked into
the corpus, so all engines sample identical data. Differences should come from the
engines, not the inputs.

### Fairness considerations

- **Resource limits** — if you compare local containers, give them equal CPU and
  memory. The `compose.yaml` fairness caps (cpu/memory limits) are set per
  service so numbers are comparable; if you use `docker run` instead, pass
  identical `--cpus`, `--memory`, and `--cpuset-cpus` flags to each container.
- **Warmup** — the suite issues warmup requests before timing; keep
  `warmup_requests` consistent.

## 4. Load and execute each engine

Load the shared corpus into both engines (concurrently by default), then execute
each engine sequentially. `execute.py` measures latency, so engines must not
contend — run it one engine at a time, writing a per-engine results file:

```bash
python scripts/load.py \
  --corpus corpus/ \
  --engines bench/config/local.engines.yaml

python scripts/execute.py \
  --corpus corpus/ \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local \
  --select all

python scripts/execute.py \
  --corpus corpus/ \
  --engines bench/config/local.engines.yaml \
  --engine mercury-local \
  --select all
```

Each `execute.py` run writes `results/<engine-name>.json`. `report.py` then merges
every results file into a single side-by-side report. `mercury-local` is disabled
in the default template; remove `disabled` (and bootstrap the image) before
executing it.

## 5. Read the side-by-side matrices

Render every per-engine results file into one merged report:

```bash
python scripts/report.py \
  results/hapi-cqf-ruler-local.json \
  results/mercury-local.json
```

The Markdown report adds a `Result` / `Time` / `Note` column group per engine, so
you can scan a row across engines:

```markdown
## Capability + Performance Matrix

| Scenario | Intent | hapi Result | hapi Time | hapi Note | mercury Result | mercury Time | mercury Note |
|---|---|---|---|---|---|---|---|
| CAP001-P | Count retrieve all of one resource (preload) | PASS | 47.0ms |  | PASS | 31.2ms |  |
| CAP006-I | Retrieve with with-clause join (inline) | PASS | 88.1ms |  | FAIL |  | incorrect result; HTTP 200 |
```

A few interpretation tips:

- Compare **Result first, Time second.** A faster engine that returns the wrong
  answer is not "winning" — its row will be `FAIL` with no time.
- `not executed` means the scenario was skipped for that engine (missing
  capability) — not a failure, but also not a comparison.
- Conformance differences explain capability differences: if an engine fails
  `CONF011`, expect related `Library/$evaluate` capability rows to suffer.

## 6. Keep the comparison reproducible

Each report records the suite hash and git commit. To re-run a comparison later,
use the same suite revision and regenerate the corpus with the same `--scale` and
`--seed`. Archive the `results/*.json` files alongside the corpus parameters so
others can reproduce your numbers. See
[Publish Results](/cqf-bench/guides/publish-results/).
