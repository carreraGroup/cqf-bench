# CQF Bench — repository documentation

Code-level and design documentation for the benchmark harness (not the public website).

| Document | Purpose |
| --- | --- |
| [CQL_BENCHMARK_SPEC.md](CQL_BENCHMARK_SPEC.md) | **The engine-neutral open standard** — normative corpus/composability rules, query set, answer-key format, run rules, conformance levels, and governance. Start here to adopt or reproduce the benchmark independently |
| [SYNTHEA_CORPUS.md](SYNTHEA_CORPUS.md) | Data model: the Synthea reference pool, deterministic tiling expander, composable answer key, distribution tiers, and the single load interface |
| [TEST_CATALOG.md](TEST_CATALOG.md) | The two test families — `Q##` (the CQL query set: pool-backed `Q01–Q09`, fixture-backed `Q10–Q19`) and `CONF###` (REST conformance) — and every test |
| [paper/CREDIBILITY_AND_COMPOSABILITY.md](paper/CREDIBILITY_AND_COMPOSABILITY.md) | Outline for a paper on benchmark credibility and the composable-corpus approach |
| [AWS_FORMAL_BENCHMARK_WORKFLOW.md](AWS_FORMAL_BENCHMARK_WORKFLOW.md) | Reproducible EC2 benchmark methodology (one engine per instance) |
| [AWS_MERCURY_ARM_PLAYBOOK.md](AWS_MERCURY_ARM_PLAYBOOK.md) | Mercury Graviton/ARM build + run playbook |

See also, at the repo root: [BENCHMARK_TESTS.md](../BENCHMARK_TESTS.md) (scoring rules),
[GETTING_STARTED.md](../GETTING_STARTED.md), and [AWS_BENCHMARK_RUNBOOK.md](../AWS_BENCHMARK_RUNBOOK.md).

The public documentation site lives in [`docs-site/`](../docs-site/) and is published to GitHub Pages.
