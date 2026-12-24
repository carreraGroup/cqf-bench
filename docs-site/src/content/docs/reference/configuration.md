---
title: Configuration Reference
description: YAML schemas for the engines config, the conformance suite file, and CONF scenario folders.
---

CQF Bench has two YAML inputs you edit by hand: the **engines config** (the
servers under test) and the **CONF conformance suite** (folder-based probes).
The benchmark data is not hand-written: it comes from a shipped **Synthea
reference pool** that `load.py` tiles to the scale you ask for (see
[Synthea Corpus & Composability](/cqf-bench/concepts/synthea-corpus/)).

:::note[Where the query set lives]
The **pool-backed queries (`Q01`–`Q09`)** are defined in code — the tally oracle in
[`cqf_bench/answerkey.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/answerkey.py)
and its executable CQL twin in
[`cqf_bench/querycatalog.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/querycatalog.py).
There is no per-query YAML, data file, or `--selectivity` knob. **Conformance
(`CONF###`) scenarios** and the **fixture-backed queries (`Q10`–`Q19`)** are the
folder-based scenarios (CONF schema below). See
[Contributing → Adding a scenario](/cqf-bench/contributing/#adding-a-scenario).
:::

## Engines config

The engines config (template: `bench/config/engines.example.yaml`; local:
`bench/config/local.engines.yaml`) lists the servers under test. Engines are
plain `base_url`s — the pipeline scripts do **no** Docker or container
management. Start each engine however you like (`docker run`, your own
orchestration, or a remote endpoint) and point an entry at it.

```yaml
engines:
  - name: hapi-cqf-ruler-local      # unique engine name (used in --engine and reports)
    adapter: hapi-cqf-ruler         # hapi-cqf-ruler | mercury-cqf | generic-cqf (see Engine Adapters)
    base_url: http://localhost:8081 # scheme + host + port (no trailing path); may be remote
    cqf_base_path: /fhir            # base path for CQF operations ($evaluate)
    fhir_base_path: /fhir           # base path for FHIR resource writes (libraries, valuesets)
    data_base_path: /fhir           # base path for data loading
    headers: {}                     # request headers; values support ${ENV_VAR} expansion
  - name: mercury-local
    adapter: mercury-cqf
    base_url: http://localhost:8080
    cqf_base_path: /cqf
    data_base_path: /api
    fhir_base_path: /fhir
    headers: {}
    disabled: true                  # skipped unless named explicitly with --engine
    disabled_reason: Requires a local Mercury benchmark image.
```

### Engine fields

| Field | Type | Notes |
| --- | --- | --- |
| `name` | string | Unique; referenced by `--engine` and shown in reports. |
| `adapter` | string | `hapi-cqf-ruler`, `mercury-cqf`, or `generic-cqf` (the fallback). Selects load + execute behavior. |
| `base_url` | string | Scheme, host, and port — no trailing path. Local or remote. |
| `cqf_base_path` | string | Path prefix for CQF operations (`$evaluate`). |
| `fhir_base_path` | string | Path prefix for FHIR resource writes (libraries, valuesets). |
| `data_base_path` | string | Path prefix for data loading. Defaults to `fhir_base_path`. |
| `headers` | map | Request headers; `${VAR}` is expanded from the environment. An unset variable is an error for a selected engine. |
| `load` | map | Optional load tuning (see below). |
| `disabled` | bool | If `true`, the engine is skipped unless named explicitly with `--engine`. |
| `disabled_reason` | string | Human-readable reason, shown in config. |

There is **no** `docker:` block and **no** `capabilities:` list — the harness does
not manage containers, and every check is attempted against every engine (an
unsupported operation lands in the `unsupported` bucket) rather than being gated by
config.

### Load tuning (`load`)

Optional, per engine. Inferred from the adapter when omitted.

| Field | Type | Notes |
| --- | --- | --- |
| `mode` | string | `bulk-ndjson` (Mercury `/api/ingest-stream`) or `bundle-rest` (transaction bundles). Inferred from `adapter` if unset. |
| `max_inflight_jobs` | int | For `bulk-ndjson`: bound on concurrent in-flight ingest jobs (default 6) so the server doesn't hold many parsed chunks at once. |
| `job_timeout_seconds` | number | For `bulk-ndjson`: fail the load if one ingest job runs longer than this (default 3600). |

### Engine snapshots (`snapshot`)

Optional, for `load.py --snapshot`. Only for engines run locally in Docker whose state
lives entirely in one named volume. **That volume is erased before a load or restore.**

| Field | Type | Notes |
| --- | --- | --- |
| `container` | string | Container name. Required. |
| `volume` | string | Named data volume the container mounts. Required. |
| `ready_path` | string | Polled for a 2xx after a restart (default `<fhir_base_path>/metadata`). |
| `ready_timeout_seconds` | number | Default 300. |
| `stop_timeout_seconds` | int | Grace period for a clean shutdown (default 120). |
| `helper_image` | string | Image used to copy volumes (default `busybox:1.37`). |

Unless `validation` is set, the load is checked by resource counts and the content of the
first three patients.

### Starting the documented engines

The pipeline never starts engines. The tracked `compose.yaml` is the convenient
way to stand the documented engines up locally:

```bash
docker compose up -d hapi-cqf-ruler        # CQF Ruler (public image)
docker compose --profile mercury up -d      # also start Mercury (local image)
docker compose down                         # stop everything
# health: curl http://localhost:8081/fhir/metadata  (Ruler)
#         curl http://localhost:8080/cqf/metadata    (Mercury)
```

Mercury sits behind the `mercury` profile because its image is local-only — build
`mercury-cqf-bench:latest` yourself (or set a build context in
`compose.override.yaml`, see `compose.override.yaml.example`). The Compose file
bakes in the **required** Mercury env (`MERCURY_PACKS=interoperability`,
`MALLOC_ARENA_MAX=2`, `MERCURY_ROCKS_DISABLE_WAL=true`); without it ingest returns
403 or the container OOMs.

Or start engines any other way and just point `base_url` at them — e.g. directly:

```bash
docker run -d --name hapi-cqf-ruler -p 8081:8080 \
  --user root -v cqf-bench-hapi-data:/data \
  -e spring.datasource.url=jdbc:h2:file:/data/h2/cqf-ruler \
  -e hapi.fhir.cql_enabled=true alphora/cqf-ruler:latest
```

## Secrets via environment variables

Header values support `${VAR}` expansion, so credentials stay out of config:

```yaml
headers:
  Authorization: Bearer ${ENGINE_BEARER_TOKEN}
```

Copy `.env.example` to `.env` and export the variables before running. Never
commit real tokens; `local.engines.yaml` is gitignored for this reason.

## Suite file (`bench/scenarios/tpcqf/suite.yaml`)

The suite file lists the **CONF** conformance probes to run. The Synthea query set
is not listed here — it is defined in code (`cqf_bench/querycatalog.py`) and run by
`execute_synthea.py`, independent of this suite file.

```yaml
suite_id: TPCQF
description: CQF conformance-probe suite (CONF###).
scenario_ids:
  - CONF001
  - CONF010
  # ... one entry per CONF folder
```

| Field | Notes |
| --- | --- |
| `suite_id` | Identifier shown in reports. |
| `description` | Free text. |
| `scenario_ids` | Ordered list of `CONF###` folder names. `execute_conf.py` runs the probes in this order. |

## CONF scenario file (`scenario.yaml`)

Each `CONF###` folder holds a single `scenario.yaml`. A probe issues one request
and is classified by HTTP status into `success` / `unsupported` / `warning` /
`fail`.

```yaml
id: CONF010
name: GET /Library/$evaluate conformance
method: GET                       # GET | POST | PUT | PATCH | DELETE | HEAD | OPTIONS
path: /Library/$evaluate          # appended to the engine's cqf_base_path; must start with '/'
query:                            # optional query params; {patient_id} is templated
  library: Library/BenchCONF010|1.0.0
  subject: Patient/{patient_id}
  expression: ConformanceTrue
payload:                          # optional request body (object); sent as application/fhir+json
expected_http:
  success: [200, 201, 202, 204]
  unsupported: [422]
  warning: [400, 401, 403, 404, 405, 406, 409, 410, 412, 415, 429]
  fail: [500, 501, 502, 503, 504]
```

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string | Must equal the folder name. |
| `name` | string | Human-readable intent (shown in reports). |
| `method` | string | HTTP method. |
| `path` | string | Path under the engine's `cqf_base_path`; must start with `/`. |
| `query` | map | Optional query params; `{patient_id}` is templated at run time. |
| `payload` | map | Optional request body object. |
| `expected_http` | map | Status buckets: `success` (non-empty), `unsupported`, `warning`, `fail`. A probe `passed` when its status falls in `success` or `unsupported`. |

## Reference pool layout (read-only)

A pool directory (e.g. `bench/pools/tiny`) is built by `build_pool.py` — you don't
edit it, but its contents are useful to know when debugging. Only the *data* is a
single file; the manifest, answer key, and fingerprint sit unpacked beside it, so
you can read them without extracting anything:

| Path | Contents |
| --- | --- |
| `manifest.json` | `layout` (`synthea-pool-v2`), `scale` (patients), `total_resources`, `pool_sha256`, a `data` object (`file`, `patients`, `resources`, `stored_bytes`) describing the single data file, format, and a `source` block with provenance (`synthea_version`, `seed`, `region`). |
| `data/pool.ndjson.zst` | The pool's patient-grouped, compressed NDJSON — **one** file, never split. `pool_sha256` is the sha256 of exactly this file. (An expanded corpus from `expand.py` is `data/patients.ndjson.zst`.) |
| `answer-key.json` | The frozen tally oracle — per query, `per_patient` values and a `population_count`. |
| `fingerprint.json` / `fingerprint.md` | The statistical fingerprint (resource mix, selectivity spectrum, value distributions) from `profile.py`. |
| `stats.parquet` | Compact stats sidecar. |

The FHIR `Library` + `ValueSet` for the query set are not stored in the pool — they
are emitted on demand from `cqf_bench/querycatalog.py` (into `results/querycatalog/`)
and preloaded by `execute_synthea.py`.
