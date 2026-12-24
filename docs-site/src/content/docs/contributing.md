---
title: Contributing
description: How to add scenarios, onboard engines, and run the validation checks.
---

CQF Bench is community-driven and Apache-2.0 licensed. New scenarios, new engine
adapters, scoring improvements, and documentation fixes are all welcome.

## Development setup

1. Use **Python 3.10+** (CI runs on 3.11).
2. Copy the engine config template:
   ```bash
   cp bench/config/engines.example.yaml bench/config/local.engines.yaml
   ```
3. This local file is gitignored and is where your real values live:
   - `bench/config/local.engines.yaml`
4. Install and run the same checks as CI (the **`python`** job):
   ```bash
   python -m pip install -e ".[test]"
   python -m compileall cqf_bench scripts
   python -m pytest -q
   ```
5. If you change the docs site (the **`docs`** job): `cd docs-site && npm ci && npm run build`

CI runs on every push and pull request (`python` and `docs` jobs). Merges to
`master` should require those checks — see
[BRANCH_PROTECTION.md](https://github.com/carreraGroup/cqf-bench/blob/master/.github/BRANCH_PROTECTION.md)
in the repository.

## Adding a scenario

There are two check families, authored in different places. The engine-neutral
definition of each is the
[CQL Benchmark Specification](/cqf-bench/reference/specification/) — read it before
adding a test.

**Pool-backed queries (`Q01`–`Q09`)** are defined in code. A query is a pair: a **tally predicate**
in [`cqf_bench/answerkey.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/answerkey.py)
(the Python oracle, computed from the pool) and its **CQL twin** in
[`cqf_bench/querycatalog.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/querycatalog.py)
(a `define` in the `BenchSynthea` library). The two must mirror each other exactly,
and the predicate must be **tally-able** (membership, value thresholds, simple
intra-patient reference joins) so the answer key stays trustworthy and composes at
scale. To add one:

1. Add the tally predicate (`Query(...)`) in `cqf_bench/answerkey.py` and its
   matching CQL `define` in `cqf_bench/querycatalog.py`.
2. Regenerate the pool's `answer-key.json` with `scripts/build_pool.py`.
3. Verify cross-engine with `execute_synthea.py` — at least **two** engines must
   agree with the tally on every patient.

**Fixture-backed queries (`Q10`–`Q19`)** are imported, not hand-authored. They were
originally derived from the [Blaze](https://github.com/samply/blaze) project's
`$evaluate-measure` integration-test fixtures — with thanks to the Blaze maintainers
for making them available — and keep their upstream provenance. Run
`scripts/import_blaze_fixtures.py` to pull an upstream `$evaluate-measure` fixture
into `bench/scenarios/blaze-derived/<Q_ID>/` (pinning its provenance and license and
its published expected population count), then run `execute_fixtures.py` to confirm
engines reproduce the published number. Because that number comes from an
independent, separately maintained engine, agreement is external evidence rather
than self-consistency.

**Conformance scenarios (`CONF###`)** are folder-based. Create a directory under
`bench/scenarios/tpcqf/<CONF_ID>/` containing a `scenario.yaml` with the request
(`id`, `name`, `method`, `path`, optional `query`/`payload`) and an `expected_http`
map bucketing status codes into `success` / `unsupported` / `warning` / `fail`, then
list the id in `bench/scenarios/tpcqf/suite.yaml` and run `execute_conf.py`.

See [Test Cases](/cqf-bench/concepts/test-cases/) and the
[Configuration Reference](/cqf-bench/reference/configuration/) for the full
schemas.

## Adding an engine adapter

To register an endpoint in config (no code changes), see
[Add an engine](/cqf-bench/guides/add-an-engine/) and
[Engine guides](/cqf-bench/engines/).

To onboard an engine with non-standard API behavior:

1. Add an adapter class implementing the hooks (`adapt_query`, `adapt_payload`,
   `adapt_path`, `adapt_method`, `payload_from_query`), registered under a unique
   `name`. Start from `generic-cqf` and override only what you need.
2. Reference that `name` in the engine's `adapter` field in your engines config.

Adapters translate requests; they don't gate which checks run. See
[Engine Adapters](/cqf-bench/concepts/engine-adapters/).

## Style expectations

- Keep check IDs (`Q##`, `CONF###`) **stable and deterministic**.
- Prefer explicit `expected_http` (CONF) and tally-able predicates (`Q01`–`Q09`) over
  implicit behavior.
- Keep query predicates tally-able so the answer key stays trustworthy and composes
  at scale.
- Author each query as a matched pair — a tally predicate in
  `cqf_bench/answerkey.py` and its CQL twin in `cqf_bench/querycatalog.py`.
- Python is formatted with Black (line length 100).

## Submitting changes

- Open a **pull request** against `master` (direct pushes to `master` should be
  disabled via branch protection).
- Open an issue to discuss substantial additions (new operation families, new
  adapters) before large PRs.
- Keep PRs focused; one scenario set or one adapter per PR is easiest to review.
- Ensure CI passes: **`python`** and **`docs`** workflows.
- Follow the repository's
  [Code of Conduct](https://github.com/carreraGroup/cqf-bench/blob/master/CODE_OF_CONDUCT.md)
  and [SECURITY.md](https://github.com/carreraGroup/cqf-bench/blob/master/SECURITY.md)
  (email the maintainer for vulnerabilities).

## Editing these docs

This documentation site lives in
[`docs-site/`](https://github.com/carreraGroup/cqf-bench/tree/master/docs-site). To work on it:

```bash
cd docs-site
npm install
npm run dev
```

Add a page under `docs-site/src/content/docs/`, register it in the `sidebar` array in
`docs-site/astro.config.mjs`, and open a PR. Pushes to `master` deploy automatically to
GitHub Pages via [`.github/workflows/deploy-docs-site.yml`](https://github.com/carreraGroup/cqf-bench/blob/master/.github/workflows/deploy-docs-site.yml).

Code-level notes for maintainers stay in the repository root and [`docs/`](../docs/)
when present — not in this Astro project.
