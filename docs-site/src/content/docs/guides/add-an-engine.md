---
title: Add an Engine
description: Register a CQF or Clinical Reasoning server in CQF Bench so it runs in the same suite and reports as every other engine.
---

Use this guide when you want CQF Bench to **include your server in a comparison** —
whether it is a local Docker container, a shared dev environment, or a vendor
hosted endpoint.

Product-specific walkthroughs (less YAML guesswork) live under
[Engine guides](/cqf-bench/engines/). Today that includes
[HAPI CQF Ruler](/cqf-bench/engines/hapi-cqf-ruler/); more pages (e.g. Mercury)
will be added over time.

## 1. Decide: config only or new adapter?

| Situation | What to do |
| --- | --- |
| Server already accepts scenario paths/methods as written, or only needs different `base_url` / headers | Add a config entry with `adapter: generic-cqf`. |
| Server needs GET→POST promotion, instance-level operation paths, canonical cleanup, or bundle reshaping | Use an existing adapter if one matches (see [Engine Adapters](/cqf-bench/concepts/engine-adapters/)), or implement a new adapter in the `cqf_bench/` library. |

Most **remote** or **vendor** endpoints start with `generic-cqf`, then add an
adapter only for behavior the harness cannot express in YAML.

## 2. Create your local engines config

```bash
cp bench/config/engines.example.yaml bench/config/local.engines.yaml
```

`local.engines.yaml` is gitignored. Never commit secrets; use `${ENV_VAR}` in
headers (see [Configuration Reference](/cqf-bench/reference/configuration/#secrets-via-environment-variables)).

## 3. Add an engine block

Append (or uncomment) an entry with a **unique** `name` — this is what
`--engine`, the `results/<engine-name>.json` filename, and report column headers
use.

```yaml
engines:
  - name: my-cqf-server
    adapter: generic-cqf
    base_url: https://cqf.example.org
    cqf_base_path: /fhir
    fhir_base_path: /fhir
    data_base_path: /fhir
    headers:
      Authorization: Bearer ${ENGINE_BEARER_TOKEN}
```

### Path fields

| Field | Purpose |
| --- | --- |
| `base_url` | Scheme, host, and port only (no path suffix). |
| `cqf_base_path` | Prefix for CQF operation URLs (`$evaluate`, `$evaluate-measure`, …). |
| `fhir_base_path` | Prefix for loading Libraries, Measures, ValueSets during setup. |
| `data_base_path` | Prefix for resident data loads (often the same as `fhir_base_path`). |

If your server mounts everything under `/fhir`, set all three to `/fhir` (as
HAPI CQF Ruler does). If CQF lives under `/cqf` and FHIR under `/fhir`, split
them accordingly (see the Mercury entry in `engines.example.yaml`).

### Local Docker vs remote endpoint

CQF Bench only issues HTTP requests — you are responsible for the engine's
lifecycle and resource limits, whether it runs locally or remotely.

**Local Docker** — start your own container, then point the engine block's
`base_url` at it. The documented engines (HAPI CQF Ruler, Mercury) start via the
tracked `compose.yaml` (`docker compose up -d hapi-cqf-ruler`,
`docker compose --profile mercury up -d`). For a custom image you run directly:

```bash
docker run -d --name my-cqf-bench -p 8083:8080 your-org/your-cqf-image:tag
```

Set `base_url: http://localhost:8083` in the engine entry. Stop it later with
`docker rm -f my-cqf-bench`.

**Remote / BYO hosting** — set `base_url` to a URL reachable from where you run
CQF Bench. CQF Bench only issues HTTP requests against that endpoint.

To disable an entry without deleting it:

```yaml
disabled: true
disabled_reason: Waiting for QA environment URL
```

## 4. Verify connectivity

GET the server's metadata endpoint at the `base_url` you configured to confirm it
is reachable before running the suite:

```bash
curl https://cqf.example.org/fhir/metadata
```

Expect an HTTP `200` from a stable metadata or health route.

## 5. Run a smoke benchmark

```bash
source .venv/bin/activate   # after bootstrap_python_env.sh

python scripts/load.py \
  --pool bench/pools/tiny --scale 200 \
  --engines bench/config/local.engines.yaml \
  --engine my-cqf-server

python scripts/execute_synthea.py \
  --pool bench/pools/tiny --scale 200 \
  --engines bench/config/local.engines.yaml \
  --engine my-cqf-server

python scripts/report.py results/my-cqf-server.json
```

Inspect `results/report.md`:

- `UNSUPPORTED` query rows → the server does not offer per-patient
  `Library/$evaluate`.
- Query `FAIL` with HTTP 200 → a correctness disagreement with the tally, not a
  config problem.
- If nothing loads, check the `load.py` HTTP status/body — usually a base-path or
  adapter mismatch.

## 6. Add to a multi-engine comparison

Once the smoke run looks right, include your engine alongside others. Load the same
`(pool, scale, seed)` into each, execute each engine sequentially, then merge the
results files with `report.py`. See
[Compare Engines](/cqf-bench/guides/compare-engines/).

```bash
python scripts/execute_synthea.py \
  --pool bench/pools/tiny --scale 200 \
  --engines bench/config/local.engines.yaml \
  --engine hapi-cqf-ruler-local

python scripts/execute_synthea.py \
  --pool bench/pools/tiny --scale 200 \
  --engines bench/config/local.engines.yaml \
  --engine my-cqf-server

python scripts/report.py \
  results/hapi-cqf-ruler-local.json \
  results/my-cqf-server.json
```

## 7. Implement a new adapter (optional)

When `generic-cqf` is not enough:

1. Add an adapter class in the `cqf_bench/` library (see the HAPI CQF Ruler and
   Mercury adapters for patterns).
2. Register it so the runner can select it by name.
3. Set `adapter: your-adapter-name` in the engine entry.
4. Document behavior on a new page under `docs-site/src/content/docs/engines/`
   and add it to the sidebar in `astro.config.mjs`.

Contribution expectations: [Contributing](/cqf-bench/contributing/#adding-an-engine-adapter).

## Related

- [Engine guides](/cqf-bench/engines/) — product-specific setup index
- [HAPI CQF Ruler](/cqf-bench/engines/hapi-cqf-ruler/) — reference Docker engine for release runs
- [Configuration Reference](/cqf-bench/reference/configuration/) — full YAML schema
