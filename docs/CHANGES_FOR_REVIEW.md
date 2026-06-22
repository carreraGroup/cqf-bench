# CQF Bench — change summary for code review

This document outlines a large redesign of CQF Bench's data/benchmark pipeline
plus a set of fixes to the **Mercury** engine. It is written for a reviewer (human
or AI) with no prior context. Two repositories are involved:

- **`cqf-bench`** — the benchmark harness (this repo).
- **`mercury-r`** — the Mercury FHIR/CQL engine (separate repo; one of the
  benchmarked engines). Changes there are engine fixes surfaced by the benchmark.

---

## 1. Motivation

The previous harness (`scripts/run_benchmark.py`, ~5k lines) generated **per-scenario**
FHIR test data via a runtime FHIR toolkit, with a `--selectivity` knob that
*reshaped data per scenario*. This was slow and huge (≈100k patients → ~120 GB,
6–7 hours), and generation/load/execution were entangled.

The redesign adopts a **TPC-H-style model**: one shared, deterministic corpus used
by *all* scenarios; selectivity is a **property of the data design and each
scenario's predicate**, not a generation parameter. Generation, load, and execution
are three separate, idempotent steps.

---

## 2. New architecture (cqf-bench)

A new package `cqf_bench/` holds the shared library; four standalone scripts are
the CLI. The old `run_benchmark.py --run-phase {generate,load,execute}` harness
and its entire legacy surface have been **deleted** (see §5) — the four scripts
below are the whole pipeline.

```
generate.py → load.py → execute.py → report.py
```

| Module | Responsibility |
|---|---|
| `cqf_bench/corpus.py` | Deterministic substrate: K patient **archetypes**, two-axis selectivity, streaming per-patient **stamp**, sharded zstd/gzip NDJSON, manifest. |
| `cqf_bench/catalog.py` | 33 CAP scenarios + 11 CQL libraries + 3 nested ValueSets; **exact per-archetype expected answers**. |
| `cqf_bench/loading.py` | Engine config; load adapters `BulkNdjsonStreamAdapter` (Mercury) + `BundleRestAdapter` (CQF Ruler); bounded in-flight; concurrent multi-engine. |
| `cqf_bench/executing.py` | Sequential-per-engine runner; `--select`; CAP correctness+latency; CONF conformance probes; cross-engine result extraction. |
| `cqf_bench/reporting.py` | Branded HTML + Markdown report (scorecard, latency chart, CAP/CONF matrix). |
| `cqf_bench/progress.py` | Dependency-free concurrent multi-bar progress with non-TTY fallback. |

### 2.1 The data model (review `corpus.py` + `docs/DESIGN_CORPUS_AND_TESTS.md`)

- **One substrate per patient**: `D` Conditions (default 100) + `D` Observations,
  every attribute a deterministic function of a per-resource **rank** so counts are
  exact and scale-invariant.
- **Two selectivity axes, both banded 20/50/80**:
  - *Resource-level* — within a patient, which fraction of resources match.
  - *Population-level* — which fraction of patients qualify (heterogeneous
    population built from 4 archetypes `pL/pM/pH/pOUT`; ~20% qualify nothing).
- **Generation = a spec + a streaming stamp**: build K archetype templates once,
  stamp `{patient_id}` per patient, write compressed NDJSON. 100k patients →
  ~seconds and ~tens of MB (zstd), vs hours/GBs before. Optional
  **selectivity-invariant variation** (bytes differ per patient, counts identical)
  defeats engine-side caching.
- **No `--selectivity`** — removed entirely.

### 2.2 Scenario catalog (review `catalog.py`)

- 11 CAP families (count, terminology retrieve, where-predicate, projection, tuple,
  with/without join, sort, compound predicate, exists, let), with L/M/H bands on the
  result-shaping families → **33 scenarios** (`-P` resident + `-I` inline).
- Each scenario's **expected answer is computed exactly per archetype** from the
  corpus rules and written to `expected/<id>.yaml`. The join expecteds
  (CAP06/07) are derived from the effective code distribution per archetype (they
  interact with the archetype code-downgrade — see the inline comments).
- `generate.py` emits `libraries/` (base64 CQL), `valuesets/`, `expected/`, and
  per-archetype `inline-data/` templates.

### 2.3 Load (review `loading.py`)

- **No Docker logic** — engines are `base_url`s (local or remote).
- Two adapters selected by engine config / adapter type:
  - `bulk-ndjson` → Mercury `/api/ingest-stream` (regroup by resourceType, gzip,
    poll the async job). **Bounded in-flight jobs** (`load.max_inflight_jobs`,
    default 6) so the server doesn't hold many parsed chunks at once.
  - `bundle-rest` → transaction `Bundle` POST with PUT-upsert entries (CQF Ruler).
- Loads all enabled engines **concurrently** by default; `--engine` to target.

### 2.4 Execute (review `executing.py` + the parallelism note below)

- **Sequential per engine** (one engine finishes its whole suite before the next).
  Rationale: execute measures latency; co-located engines would contend and remote
  engines would split the client. There is deliberately **no `--parallel` flag** —
  for parallelism, run separate `--engine` invocations and merge with `report.py`.
- `--select`: `all | conf | cap | preload | inline | <family> | <id>` (one flag,
  friendly keywords).
- **CAP** scenarios: per-patient `$evaluate` (resident) or inline `Parameters`
  body; a scenario passes only if the engine returns the **exact** expected answer
  AND responds 2xx; p50/p95/max latency recorded.
- **CONF** scenarios: folder-based conformance probes (single request), classified
  into `success / unsupported / warning / fail` by HTTP status.
- **Cross-engine result extraction** handles three `Parameters` shapes (Mercury
  nested `part[]`, HAPI repeated same-named params, HAPI list-of-`resource`).

### 2.5 Report (review `reporting.py`)

- Reads one or many per-engine results JSON; renders self-contained **HTML** and
  **Markdown** with Carrera branding (`#1a5fb4` / `#62a0ea`): scorecard, latency
  bar chart, scenario matrix (CAP ✓/✗ + p50 vs CONF buckets).

---

## 3. Mercury engine fixes (mercury-r — review separately)

All surfaced by benchmarking; commit `9ceebe7`.

| Area | Bug | Fix |
|---|---|---|
| **Bulk body limit** | actix-web `web::Bytes` default 256 KiB cap → 413 on real uploads | env-configurable `MERCURY_MAX_INGEST_BYTES` (default 64 MiB) via `PayloadConfig` |
| **Gzip ingest** | actix decodes `Content-Encoding` before the handler, but the handler named the stored file `.gz` from the header → "invalid gzip header" | detect gzip from the actual bytes (magic number) |
| **Ingest memory** | RocksDB opened with `Options::default()` everywhere; RAM grew with data, OOM at ~1.3M resources | tuned options (shared block cache, capped total memtable, bounded open files), all env-tunable; `MALLOC_ARENA_MAX=2` in the image. Now flat (~5 GB to 10M resources). |
| **Ingest speed** | single-threaded (the `access_rw` mutex serialized all per-resource work) | split into lock-free `prepare_resource_rows` (pure CPU) + serialized `commit_prepared_rows`; provider `save_resources` runs prepare outside the lock → ~4× on multi-core (15k→63k resources/s) |
| **CQL `~` equivalence** | `value_equivalent` delegated to structural `value_equal`, so Codes differing only in `display` compared unequal | implement proper CQL Code/Coding/CodeableConcept equivalence (system+code only) |
| **Readiness** | job "completed" wasn't a durability/visibility guarantee; no readiness signal | `flush()` at job completion + `GET /api/ready` returning `{ready, pendingJobs}` |

**Review focus (mercury-r):** the parallelism split (race-safety: `prepare` is a
pure function, `commit` stays fully serialized under the `rw` mutex) and the `~`
equivalence semantics. All 40 `mercury_eval` tests still pass.

---

## 4. Validation performed

- **Generation correctness** — `tests/test_corpus_generation.py` independently
  parses the materialized bytes, re-derives every expectation from the design
  rules, and classifies each patient's archetype from its data (not its index).
  7 configs + reproducibility + variation-invariance + a zstd round-trip + the
  catalog. In CI.
- **End-to-end on two engines (small corpus):**
  - Mercury: **CAP 33/33** correct (resident + inline) via `$evaluate`.
  - HAPI/CQF Ruler: **CAP resident 16/16**; CONF classified (3 success / 33
    warning / 4 fail). Inline reported as the engine's non-normative merge.
- **Mercury memory** — 10M resources loaded into an 8 GB container, peak ~5 GB, no
  OOM (was OOM at ~1.3M before the fix).
- 36 unit tests pass; `compileall scripts cqf_bench` clean.

---

## 5. Legacy purge in this change

The old pipeline and its data model were **fully removed** — there is no longer
any `run_benchmark.py`-era code, config, scenario format, or doc in the tree.

- **Scripts deleted:** `run_benchmark.py`, `generate_scenario_data.py`,
  `load_test_data.py`, `execute_tests.py`, `compare_reports.py`,
  `render_html_report.py`, `generate_synthetic_data.py`, `summarize_report.py`,
  `run_scale_matrix.sh`, `prototype_corpus_gen.py`, `manage_engines.py` (the
  Docker-lifecycle helper) and `config_io.py` (its loader).
- **Tests deleted:** `test_unified_corpus.py`, `test_golden_validation.py`,
  `test_report_bundle.py`, `test_compare_reports.py` (+ the `tests/fixtures/`
  golden hashes). `tests/test_corpus_generation.py` is the remaining suite.
- **Scenario model modernized:** the legacy folder-based CAP scenarios
  (`bench/scenarios/tpcqf/CAP*-P|I/` with `data.yaml`/`mutator.yaml`/`*.fsh`/
  `expected.yaml`) are gone — CAP scenarios live in `cqf_bench/catalog.py`. The
  `CONF###` folders were slimmed to a minimal `scenario.yaml`
  (`id/name/method/path/[query]/[payload]/expected_http`); their unused
  `scenario.cql`/`expected.yaml` were removed. `suite.yaml` now lists CONF only.
  `validate_scenarios.py` was rewritten to validate that minimal CONF schema with
  no `config_io` dependency.
- **Config:** the `docker:` block and `capabilities:` list were removed from the
  engine config and from `EngineConfig` (`cqf_bench/loading.py`); `capabilities`
  was dead (never read for gating). The pipeline scripts do no container
  management. A modern, slimmed `compose.yaml` (replacing the old
  `docker-compose.cqf-bench.yml`) is the recommended way to start the two
  documented engines locally — `hapi-cqf-ruler` by default and `mercury-cqf-bench`
  behind a `mercury` profile (local-only image), with Mercury's required env
  (interoperability pack, `MALLOC_ARENA_MAX`, WAL-disable) baked in. `docker run`
  remains a documented alternative; engines can equally be remote endpoints.
- **Docs:** README, GETTING_STARTED, CONTRIBUTING, `BENCHMARK_TESTS.md`,
  `catalog.md` (now keyed to the `catalog.py` CAP families, not deleted folders),
  the docs-site (concepts, guides, engines, reference incl. a full
  `configuration.md` rewrite, diagrams), the AWS runbooks, and the design docs
  were all updated to the four-script pipeline with **no** `manage_engines.py` /
  `--selectivity` / mutator / FSH references. Deleted the legacy
  `docs/TPCQF_GOLDEN_VALIDATION.md` and `docs/RETURN_DAY_NOTE.md`.
- **Examples:** `examples/reports/` regenerated to the new per-engine results
  schema (illustrative `mercury-local.json` / `hapi-cqf-ruler-local.json` rendered
  through `cqf_bench.reporting` into `sample-report.html` / `sample-summary.md`);
  removed the legacy-schema `sample-results.json`.
- CI (`.github/workflows/ci.yml`) is unchanged and still green: `compileall`,
  `validate_scenarios.py` (40 CONF), and `unittest discover` all pass.

> Measure `$evaluate-measure`, `$care-gaps`, `$collect-data`, `$submit-data`, and
> `$data-requirements` (across Library / Measure / PlanDefinition) remain covered
> as **CONF conformance probes** (14 Measure + the data-requirements families).
> They are intentionally *not* CAP scenarios — CAP exercises capability and
> performance against the corpus; these operations only need wire-level
> conformance, which CONF provides.

---

## 6. Known limitations / recommended follow-ups

1. **Measure / data-requirements** — covered as CONF conformance probes (not a
   gap). Deliberately not CAP: these operations are exercised for wire-level
   conformance, not corpus-backed capability/performance.
2. **Population / measure CAP family (optional)** — if a future need arises to
   *performance*-test `$evaluate-measure` against the corpus (not just conform to
   it), the design supports a patient-level family; not authored (deferred in
   `docs/DESIGN_CORPUS_AND_TESTS.md` §5).
3. **HAPI library cache** — CQF Ruler caches compiled ELM in memory; changing CQL
   at the same version requires a *fresh* engine (re-PUT/DELETE don't invalidate).
   Benchmark runs should use a fresh engine; this is documented, not worked around.
4. **Report scorecard** mixes CAP correctness with CONF successes in the "correct"
   count — a future polish is separate CAP/CONF sections.
5. **Image rebuild** — the Mercury fixes are in source + a locally-rebuilt
   `mercury-cqf-bench:latest`; the change is not pushed to any registry.

---

## 7. Where to look first (reviewer guidance)

1. `cqf_bench/corpus.py` + `docs/DESIGN_CORPUS_AND_TESTS.md` — the data model and
   the two-axis selectivity (the conceptual core).
2. `cqf_bench/catalog.py` — the expected-answer derivation, especially the join
   expecteds (archetype-dependent).
3. `cqf_bench/executing.py` — the sequential-execute rationale, the correctness
   gate, and cross-engine result extraction.
4. mercury-r commit `9ceebe7` — the parallel-ingest split (race-safety) and the
   `~` equivalence fix.
5. `tests/test_corpus_generation.py` — the independent verifier (confirms the
   generator isn't grading its own homework).

### Relevant commits

- **cqf-bench:** `6a43e85` (pipeline), `3a92792` (cross-engine/HAPI), `d46cb45`
  (report + CONF + progress), plus the docs commit accompanying this file.
- **mercury-r:** `9ceebe7` (all engine fixes).

Neither repo has been pushed.
