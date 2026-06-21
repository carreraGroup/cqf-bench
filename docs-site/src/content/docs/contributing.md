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
3. Optionally copy the Docker override template:
   ```bash
   cp docker-compose.override.yml.example docker-compose.override.yml
   ```
4. These local files are gitignored and where your real values live:
   - `bench/config/local.engines.yaml`
   - `docker-compose.override.yml`
5. Install and run the same checks as CI:
   ```bash
   python -m pip install -e .
   python -m compileall scripts
   python scripts/validate_scenarios.py --suite bench/scenarios/tpcqf/suite.yaml
   python -m unittest discover -s tests -v
   ```
6. If you change the docs site: `cd docs-site && npm ci && npm run build`

CI runs on every push and pull request (`python` and `docs` jobs). Merges to
`master` should require those checks — see
[BRANCH_PROTECTION.md](https://github.com/carreraGroup/cqf-bench/blob/master/.github/BRANCH_PROTECTION.md)
in the repository.

## Adding a scenario

There are two scenario kinds, authored in different places.

**Capability scenarios (`CAP###`)** are defined in code in
[`cqf_bench/catalog.py`](https://github.com/carreraGroup/cqf-bench/blob/master/cqf_bench/catalog.py).
A CAP family pairs a CQL library with the **exact expected answer per archetype**,
computed from the shared-corpus design rules — so a new scenario must declare both
its CQL and the value it should return for each archetype (`pL/pM/pH/pOUT`).
`generate.py` materializes the libraries, ValueSets, `expected/<id>.yaml`, and
inline-data templates from the catalog. Add the family there, extend the expected
derivation, and confirm `tests/test_corpus_generation.py` still re-derives every
expectation independently.

**Conformance scenarios (`CONF###`)** stay folder-based. Create a directory under
`bench/scenarios/tpcqf/<CONF_ID>/` containing a `scenario.yaml` with the request
(`method`, `path`, optional `query`/`payload`) and an `expected_http` map bucketing
status codes into `success` / `unsupported` / `warning` / `fail`.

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
3. Set the engine's `capabilities` to match what it actually supports.

See [Engine Adapters](/cqf-bench/concepts/engine-adapters/).

## Updating the catalog

`catalog.md` is the editable source of truth for scenario intent and audit
status. When you add or change a scenario, update its row (Intent, Audit Status,
Last Audit, Notes) and keep IDs aligned with the suite.

## Style expectations

- Keep scenario IDs **stable and deterministic**.
- Prefer explicit `expected_http` and `expected.yaml` validators over implicit
  behavior.
- Keep setup data deterministic and selectivity-driven where relevant.
- Use `match.fsh` / `variations.fsh` as canonical fixture templates; use
  `mutator.yaml` for the selectivity mix and uniqueness constraints.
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
[`docs-site/`](https://github.com/carreraGroup/cqf-bench/tree/main/docs-site). To work on it:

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
