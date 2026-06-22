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
   python -m pip install -e .
   python -m compileall scripts
   python scripts/validate_scenarios.py --suite bench/scenarios/tpcqf/suite.yaml
   python -m unittest discover -s tests -v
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

## Adding a scenario

There are two scenario kinds, authored in different places.

**Capability scenarios (`CAP###`)** are defined in code in `cqf_bench/catalog.py`.
A CAP family pairs a CQL library with the **exact expected answer per archetype**,
computed from the shared-corpus design rules. Add the family there, extend the
expected-answer derivation, and confirm `tests/test_corpus_generation.py` still
re-derives every expectation independently from the materialized bytes.
`generate.py` materializes the libraries, ValueSets, `expected/<id>.yaml`, and
inline-data templates from the catalog — there is no per-scenario data file,
mutator, or `--selectivity` knob.

**Conformance scenarios (`CONF###`)** are folder-based. Add a folder under
`bench/scenarios/tpcqf/<CONF_ID>/` with a single `scenario.yaml`:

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

Then list the ID in `bench/scenarios/tpcqf/suite.yaml` `scenario_ids` and run
`scripts/validate_scenarios.py --suite bench/scenarios/tpcqf/suite.yaml`.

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
