# CQF Bench 2.0 M0 audit and profiling

Date: 2026-12-23
Repository: `cqf-bench`
Commit audited: `b9270e98169341b9d1315283e2d976661dcb660a`
Branch: `codex/scale5-release-readiness`

This is the M0 evidence record for the CQF Bench 2.0 implementation brief. The
working tree was already dirty before this audit:

```text
 M docs-site/package-lock.json
 M docs-site/package.json
 M docs-site/src/styles/landing.css
```

Those unrelated docs-site changes were preserved.

## Reproduction environment

Commands below were run from the repository root with `.venv/bin/python`:

```sh
./.venv/bin/pytest -q
./.venv/bin/python scripts/profile.py --pool bench/pools/tiny --out /tmp/cqf-bench-m0-profile
./.venv/bin/python scripts/expand.py --pool bench/pools/tiny --tiles 1 --out /tmp/cqf-bench-m0-expand1 --format ndjson-zst
./.venv/bin/python scripts/expand.py --pool bench/pools/tiny --tiles 2 --out /tmp/cqf-bench-m0-expand2 --format ndjson-zst
```

The machine is an Apple Silicon macOS host. Python is 3.12.3 in the repository
virtual environment; installed benchmark dependencies include zstandard 0.25.0,
PyYAML 6.0.3 and pytest 9.1.1. These are local measurements, not portable
performance claims.

## Existing behavior and source map

| Concern | Existing implementation | M0 finding |
|---|---|---|
| Canonical pool | `cqf_bench/synthea.py`, `bench/pools/tiny` | Patient-grouped NDJSON+zstd, one file, hash in manifest. The tiny source records `master-branch-latest`, which is not an immutable generator revision. |
| Scale expansion | `cqf_bench/expander.py`, `scripts/expand.py` | Deterministic re-ID and reference rewriting are tested; expansion can stream directly into an adapter or materialize a corpus. |
| Answer key | `cqf_bench/answerkey.py` | Independent Python tally with per-patient values and population counts; composability is tested for the current pool-backed queries. |
| Pool resolution | `cqf_bench/pools.py`, `scripts/fetch_pool.py` | Registry hash checks exist. Hosted extraction is not atomic and a failed extraction can leave a destination that is not represented by a completeness marker. |
| Load adapters | `cqf_bench/loading.py`, `scripts/load.py` | Bundle REST and bulk NDJSON paths share the line source, but every invocation expands/decompresses and serializes patient data again. |
| Query execution | `cqf_bench/execsynthea.py`, `scripts/execute_synthea.py` | Artifacts are preloaded per run; no content-addressed clinical-artifact store or prepared target identity exists. |
| Fixtures | `cqf_bench/execfixtures.py`, `scripts/execute_fixtures.py` | Q10–Q19 reuse IDs and use a best-effort clear-cache/delete reset. Isolation is documented but not enforced by a target identity. |
| Reporting | `cqf_bench/reporting.py`, `scripts/report.py` | Correctness-gated latency is retained, but the result schema predates the brief's canonical `ERROR`, `TIMEOUT`, `INVALID`, `DISPUTED` and evidence model. |
| CLI | individual scripts | There is no packaged single `cqf-bench` command or plan/status/prepare lifecycle yet. |
| Cloud automation | `scripts/aws/*`, `AWS_BENCHMARK_RUNBOOK.md` | Fresh load and execute are automated; prepared target reuse is not represented as a separately verifiable state. No cloud run was launched for M0. These scripts were removed before the merge to `master`. |

## Measurements

The committed pool manifest reports 277 patients, 357,900 resources, 716,689,488
uncompressed bytes and 18,950,550 compressed bytes. The profiler measured 4.78s
for decompression, JSON parsing and fingerprint construction. A raw streaming
enumeration of all resources took 0.50s.

| Stage / workload | Scale | Wall time | Output / note |
|---|---:|---:|---|
| Existing unit suite | — | 26.92s | 31 tests and 30 subtests passed |
| Fingerprint profile | 277 patients | 4.78s | 357,900 resources, 20 resource types |
| Answer-key tally | 277 patients | 6.66s | 9 pool-backed queries |
| Materialize expanded corpus | 277 patients, 1 tile | 14.63s | 357,900 resources, 19.0 MB zstd |
| Materialize expanded corpus | 554 patients, 2 tiles | 33.00s | 715,800 resources, 43.5 MB zstd |
| Bundle REST adapter, fake transport | 277 patients | 20.78s | 1,790 simulated bundle requests; 357,900 resources |
| Bulk NDJSON adapter, fake transport | 277 patients | 17.36s | 60 simulated ingest requests; 357,900 resources |

The fake transport measurements isolate client-side expansion, JSON parsing and
request-body serialization. They do not claim anything about server ingest or
index completion.

## Architecture decision from the evidence

The existing canonical pool, expander, answer key and adapter abstractions are
valuable and will be retained. A wholesale rewrite is not justified. M1 should
first add:

1. a content-addressed dataset identity and manifest around the existing pool /
   expander;
2. atomic, hash-verified materialization cache entries, including an explicit
   patient sidecar/index;
3. a prepared-target manifest that records engine/build/config/data identity and
   validation evidence;
4. explicit cache-hit/miss/invalidation diagnostics; and
5. tests that instrument build/load calls and prove that a valid repeat path does
   not rebuild, re-expand or reingest patient data.

The current direct streaming mode remains useful for first builds and engines
that cannot attach to a local corpus. It should become an explicit uncached or
fresh path once the M1 lifecycle is integrated.

## Open issues carried into M1

- The tiny Synthea source must eventually be rebuilt or republished with an
  immutable generator revision and complete provenance.
- A sidecar must enumerate stable tiled patient IDs without decompressing the
  full corpus during query planning.
- Remote targets need an ownership and verification policy before claiming a
  prepared-state cache hit.
- Fixture reset must be isolated from performance targets, not merely documented
  as requiring a dedicated endpoint.
- Real engine ingest/index completion and target identity remain unmeasured in
  this local-only M0. No cloud spend or external engine mutation was authorized.

## M1 handoff

M0 is complete when this document, the green test run, the exact commit and the
reproducible local measurements are retained. The next implementation slice is
the local dataset/target lifecycle MVP. The first dataset-cache slice is now
available through `scripts/load.py --dataset-cache <dir>`; it removes repeated
expansion and serialization while keeping engine ingestion explicit. Engine
target preparation/validation and the unified scenario runner remain subsequent
slices.
