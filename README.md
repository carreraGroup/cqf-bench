<p align="center">
  <img src="logo.png" alt="CQF Bench logo" width="220">
</p>

# cqf-bench

Open benchmark harness for comparing CQF / Clinical Reasoning endpoint behavior and performance across engines.

- **Docs site:** [carreraGroup.github.io/cqf-bench](https://carreraGroup.github.io/cqf-bench/)

> **Status: Early preview.** CQF Bench is a transparent benchmark harness, not a
> certification program. The scenario catalog, adapter contract, and report format
> are usable but still evolving. Results should be interpreted as reproducible
> benchmark evidence, not certification, regulatory validation, or vendor endorsement.

All included benchmark data is synthetic/generated for test use and is **not**
derived from real patient, customer, or production data.

## Choose Your Path

| I want to... | Start here |
|---|---|
| Run CQF Bench locally with HAPI CQF Ruler | [GETTING_STARTED.md](GETTING_STARTED.md) |
| Understand the data model (Synthea pool + tiling) | [docs/SYNTHEA_CORPUS.md](docs/SYNTHEA_CORPUS.md) |
| Adopt or reproduce the benchmark as an open standard | [docs/CQL_BENCHMARK_SPEC.md](docs/CQL_BENCHMARK_SPEC.md) |
| Add my own CQF / Clinical Reasoning engine | [Add an Engine](docs-site/src/content/docs/guides/add-an-engine.md) |
| Compare multiple engines | [Compare Engines](docs-site/src/content/docs/guides/compare-engines.md) |
| Interpret reports | [Output Format](docs-site/src/content/docs/reference/output-format.md) |
| See an example report | [examples/reports/](examples/reports/) |
| Contribute a scenario | [CONTRIBUTING.md](CONTRIBUTING.md) |

## Start Here

Use [GETTING_STARTED.md](GETTING_STARTED.md) for a minimal setup and run flow:

1. Stand up CQF Ruler (OSS)
2. Bootstrap Python environment
3. Run load -> execute -> report over the shipped Synthea pool

## What This Repository Contains

The corpus is a **Synthea reference pool** tiled to any scale at load time, with a frozen
**tally answer key** — see [docs/SYNTHEA_CORPUS.md](docs/SYNTHEA_CORPUS.md).

- `Q01–Q09` (pool-backed): Synthea-native CQL over real codes at measured selectivity, checked
  per patient (`Library/$evaluate`) and whole-cohort (`Measure/$evaluate-measure`) against the
  answer key (`scripts/execute_synthea.py`).
- `Q10–Q19` (fixture-backed): self-contained bundles + CQL, run in isolation against a published
  expected `Measure/$evaluate-measure` population count (`scripts/execute_fixtures.py`). Originally
  derived from the [Blaze](https://github.com/samply/blaze) project's evaluate-measure test suite
  — with thanks to the Blaze maintainers for making them available. The counts come from an
  independent, separately-maintained engine, so agreement is strong external evidence rather than
  self-consistency.

Core library and scripts (the load → execute → report flow):

- `cqf_bench/` — shared library: `synthea` (pool + compaction), `expander` (deterministic
  tiling), `querycatalog` (query set), `answerkey` (tally oracle), `profiling`, load adapters,
  reporting, progress bars.
- `scripts/load.py` — `--pool <dir> --scale N`: tile the pool to N patients and stream into
  engine(s) (local or remote); or `--corpus <dir>` for a materialized corpus.
- `scripts/execute_synthea.py` — run the query set (`--mode per-patient|measure`) and record
  results JSON.
- `scripts/execute_fixtures.py` — run `Q10–Q19` against their expected counts cross-engine
  (correctness anchors; needs a dedicated, empty engine).
- `scripts/report.py` — render results into a branded HTML + Markdown report.
- `scripts/build_pool.py`, `scripts/profile.py`, `scripts/expand.py` — maintainer tools
  (build a pool from Synthea, fingerprint it, materialize an expanded corpus).
- `bench/pools/tiny/` — the in-git reference pool; `bench/config/engines.example.yaml` —
  engine config template; `bench/scenarios/blaze-derived/` — the `Q10–Q19` fixtures (Apache-2.0,
  provenance-pinned).

> The parametric TPC-H-style corpus (and its `generate.py`/`execute.py`, `--selectivity`/
> `--scale` generation knobs) has been retired: the corpus is now realistic Synthea data,
> scaled by deterministic tiling, with nothing bespoke to defend.

## Local Configuration Policy

- Use the tracked example file as a template:
  - `bench/config/engines.example.yaml` -> `bench/config/local.engines.yaml`
- Keep local values in local files only.
- `bench/config/local.engines.yaml` is gitignored.
- Localhost endpoints in example files are intentional and supported for local development.

## Config Files

| File | Tracked | Purpose |
|---|---|---|
| `bench/config/engines.example.yaml` | Yes | Template engine config with localhost-friendly defaults. |
| `bench/config/local.engines.yaml` | No (gitignored) | Local engine config used for actual runs. |

## Reporting

For each engine, report tables show three columns per scenario:

- `Result` — one of:
  - `PASS` — executed and returned the expected result
  - `FAIL` — executed but incorrect, errored, timed out, or returned a warning status
  - `UNSUPPORTED` — the engine does not support the capability the scenario requires
  - `NOT_RUN` — scenario was not executed for this engine (filtered or skipped); **not** a correctness failure
- `Time` (blank unless `PASS`)
- `Note` (includes correctness-failure reason, endpoint used, and HTTP status)

Timing is only counted for correctness-valid (`PASS`) responses, so performance
is never compared across incorrect or unsupported responses.

`scripts/execute_synthea.py` checks each query against the frozen tally answer key
(correctness) and records p50/p95/max latency for correct answers; `scripts/report.py`
renders a branded HTML + Markdown report from the per-engine results JSON (scorecard,
scenario matrix, latency).

## Current Scope and Limitations

CQF Bench is ready to use as an **open benchmark harness and scenario suite**,
but it should be released with a clear understanding of current scope:

- The harness is designed for **transparent, reproducible comparative testing**,
  not certification.
- Included example workflows are strongest today for **correctness,
  conformance behavior, and controlled small-scale performance runs**.
- Large-scale benchmark campaigns (for example `1k+`, `10k+`, hardware matrix
  studies, and crash-threshold characterization) are valid next steps, but are
  **not claimed as completed by this repository alone**.
- Results should always be described with context such as workload scale,
  engine version, hardware profile, Docker limits, and run methodology.

This framing helps readers distinguish between:

- the **benchmark tool** being public and usable now, and
- broader **scalability claims** that require additional benchmark campaigns.

## Documented engine targets

CQF Bench ships a template engines file with **HAPI CQF Ruler** (public Docker
image; default runnable path) and **Mercury** (local benchmark image; disabled
until you build it). Inclusion does **not** imply vendor endorsement, official
support, certification, or published benchmark results.

For any other CQF-capable server, add an entry to `local.engines.yaml` (see
`bench/config/engines.example.yaml`); walkthrough: [Add an engine](https://carreraGroup.github.io/cqf-bench/guides/add-an-engine/) on the documentation site.

## Maintainers

- **Angelo Kastroulis** ([@angelok1](https://github.com/angelok1)) —
  [akastroulis@carrera.io](mailto:akastroulis@carrera.io)

For security issues, see [SECURITY.md](SECURITY.md) (email the maintainer).

## Additional Documentation

- **[Documentation site](https://carreraGroup.github.io/cqf-bench/)** — guides, concepts, and reference (source in [`docs-site/`](docs-site/))
- [GETTING_STARTED.md](GETTING_STARTED.md)
- [docs/SYNTHEA_CORPUS.md](docs/SYNTHEA_CORPUS.md) — data model: pool, tiling expander, answer key
- [docs/paper/CREDIBILITY_AND_COMPOSABILITY.md](docs/paper/CREDIBILITY_AND_COMPOSABILITY.md)
- [CONTRIBUTING.md](CONTRIBUTING.md)
- [Branch protection setup](.github/BRANCH_PROTECTION.md) (maintainers: enforce PR + CI)
- [SECURITY.md](SECURITY.md)
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
