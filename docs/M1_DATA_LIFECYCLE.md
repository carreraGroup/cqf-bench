# M1 data lifecycle

M1 is the verified preparation boundary: patient data is materialized once,
engine preparation is explicit, and query/artifact changes do not trigger a
patient-data rebuild.

## Lifecycle

```text
pool + scale + seed
        │
        ▼
dataset cache (content hash + patient sidecar)
        │
        ├── engine A: prepare → count + content validation → target manifest
        └── engine B: prepare → count + content validation → target manifest
                         │
                         ▼
                  query/artifact execution
```

A prepared target is reusable only when the dataset, engine/version, semantic
configuration, storage identity, and preparation protocol match. Reuse also
revalidates the live target; a local manifest alone is never sufficient.

## Local workflow

Configure each owned engine with a pinned `version`, explicit
`storage_identity`, and `validation.mode: fhir-counts+content` plus one or more
canonical resource hashes. Compute each hash with `cqf_bench.artifacts.resource_sha256`,
which ignores the `meta.versionId`, `meta.lastUpdated` and `meta.source` values a server
assigns, so the hash of a pool resource matches the copy read back. Then:

```sh
python scripts/load.py \
  --pool bench/pools/tiny --scale 277 \
  --dataset-cache ~/.cache/cqf-bench/datasets \
  --target-state ~/.cache/cqf-bench/targets \
  --engine hapi-cqf-ruler-local

python scripts/load.py \
  --pool bench/pools/tiny --scale 277 \
  --dataset-cache ~/.cache/cqf-bench/datasets \
  --target-state ~/.cache/cqf-bench/targets \
  --reuse-prepared \
  --engine hapi-cqf-ruler-local
```

The first command materializes/prepares and records evidence. The second checks
the cache, target identity, and live resource counts/content before skipping
ingestion. Unsupported validation remains an explicit refusal, not a cache hit.

For engines run locally in Docker, `load.py --snapshot` goes further: it saves the engine's
data volume after a verified load and restores a copy on later runs, so each run starts from
the same state. See `cqf_bench/snapshots.py`.

Fixture suites require `isolation: dedicated-fixture`; they are refused when
pointed at a performance target because their IDs intentionally collide.

## M1 acceptance evidence

- Dataset cache reuse and exact patient sidecar: `tests/test_lifecycle.py`.
- Corrupt/incomplete/changed identity refusal: `tests/test_lifecycle.py`.
- Prepared target identity, verification and invalidation: `tests/test_lifecycle.py`.
- Adapter count/content validation: `tests/test_loading_lifecycle.py`.
- Fixture isolation refusal: `tests/test_execfixtures.py`.
- Artifact changes are independent of patient data: `tests/test_artifacts.py` and
  `tests/test_execsynthea.py`.
- Live two-engine verification remains dependent on configured local engines;
  no cloud run or unowned endpoint is part of the default test suite.
