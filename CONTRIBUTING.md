# Contributing to cqf-bench

Thank you for contributing. This project uses **pull requests** into `master`;
direct pushes to `master` should be disabled via branch protection (see below).

## Before you open a PR

1. Use **Python 3.10+** (CI uses 3.11).
2. Copy engine config if you run benchmarks locally:
   ```bash
   cp bench/config/engines.example.yaml bench/config/local.engines.yaml
   ```
3. Run the same checks as CI:
   ```bash
   python -m pip install -e ".[test]"
   python -m compileall cqf_bench scripts
   python -m pytest -q
   ```
4. If you changed the docs site:
   ```bash
   cd docs-site && npm ci && npm run build
   ```

CI workflow: [`.github/workflows/ci.yml`](.github/workflows/ci.yml) — required
status checks are job names **`python`** and **`docs`**.

## Pull request workflow

1. Fork the repository (or branch within the org if you have write access).
2. Create a feature branch from `master`.
3. Open a PR against `master` using the [PR template](.github/pull_request_template.md).
4. Wait for **CI** (`python` + `docs`) to pass.
5. Get review from a maintainer when branch protection requires it.

Maintainers: configure enforcement in
[`.github/BRANCH_PROTECTION.md`](.github/BRANCH_PROTECTION.md).

## Development setup

Local-only files (gitignored):

- `bench/config/local.engines.yaml`

Environment variables for engine headers: see [`.env.example`](.env.example).

## Adding a test

There are two test families (see [docs/TEST_CATALOG.md](docs/TEST_CATALOG.md)).

**Pool-backed CQL capability (`Q01–Q09`)** — add a novel query to the query set:
1. Add the Python predicate + a `Query(...)` entry in `cqf_bench/answerkey.py` (the independent
   tally oracle — keep the predicate *tally-able*: membership, thresholds, simple joins).
2. Add the matching CQL `define "Q0n"` in `cqf_bench/querycatalog.py`.
3. Regenerate the pool's `answer-key.json` (`scripts/build_pool.py`, or re-run `answerkey.tally`),
   then verify cross-engine (`scripts/execute_synthea.py`) — at least two engines must agree with
   the tally.

**Fixture-backed CQL capability (`Q10–Q19`)** — import an upstream evaluate-measure fixture with
`scripts/import_blaze_fixtures.py` (pins provenance + license), then run it with
`scripts/execute_fixtures.py` against a dedicated, empty engine. It becomes a correctness anchor
checked against a published expected population count.

**REST conformance (`CONF###`)** — folder-based. Add `bench/scenarios/tpcqf/<CONF_ID>/scenario.yaml`:

```yaml
id: CONF0XX
name: <intent>
method: GET
path: /<endpoint>
expected_http:
  success: [200, 201]
  unsupported: [422]
  warning: [400, 404, 405]
  fail: [500, 501]
```

Then list the ID in `bench/scenarios/tpcqf/suite.yaml` and run `scripts/execute_conf.py`.

## Style expectations

- Keep scenario IDs stable and deterministic.
- CAP correctness is a hard gate: a wrong count/boolean/list-length must FAIL,
  never pass with timing credit. Keep the per-archetype expected answers exact.
- Keep CONF `expected_http` buckets explicit (`success` / `unsupported` /
  `warning` / `fail`).

## Documentation

User-facing docs live in [`docs-site/`](docs-site/). Update the matching page when
behavior or CLI flags change.

## Code of conduct

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Report issues to
[akastroulis@carrera.io](mailto:akastroulis@carrera.io).
