---
title: Benchmark Suites
description: How suites group scenarios, set defaults, and define HTTP outcome policy.
---

A **suite** groups a set of folder-based scenarios, sets shared defaults, and
declares an outcome policy. Two suites ship:

- **TPCQF** (`bench/scenarios/tpcqf/suite.yaml`) — the conformance probes; lists
  **only `CONF###` ids** and is run by `execute_conf.py`.
- **Q** (`bench/scenarios/blaze-derived/suite.yaml`) — the ten fixture-backed
  queries `Q10`–`Q19`; run by `execute_fixtures.py`.

The pool-backed queries (`Q01`–`Q09`) are not a folder suite: they are defined in
code (`cqf_bench/querycatalog.py`) and run by `execute_synthea.py`. This page
describes the TPCQF conformance suite in detail; the `Q` fixture suite follows the
same folder shape, with each fixture carrying upstream provenance and a published
expected population count (see
[Test Cases](/cqf-bench/concepts/test-cases/#fixture-backed-queries-q10q19)).

## Anatomy of a suite

```yaml
suite_id: TPCQF
description: CQF conformance probes (CONF###).
defaults:
  timeout_seconds: 30
  concurrency: 16
  warmup_requests: 10
  requests_per_patient: 1
expected_http:
  success: [200, 201]
  unsupported: [400, 404, 405, 409, 410, 415, 422, 501]
  fail: []
scenario_ids:
  - CONF001
  - CONF002
  # ...
```

| Field | Meaning |
| --- | --- |
| `suite_id` | Identifier used in the `run_id` and reports. |
| `description` | Free-text summary of the suite. |
| `defaults` | Run defaults applied unless overridden per scenario or by CLI flags. |
| `expected_http` | Default HTTP outcome policy inherited by scenarios that don't define their own. |
| `scenario_ids` | Ordered list of `CONF###` ids to include. |

## Folder layout

The suite file lists conformance ids; each id maps to a directory under the suite's
base directory:

```
bench/scenarios/tpcqf/
  suite.yaml
  CONF010/
    scenario.yaml
  CONF030/
    scenario.yaml
  ...
```

Each conformance scenario is a single `scenario.yaml` — one request, classified by
HTTP status. There is no CQL file, no expected-answer file, and no data fixtures.
The pool-backed queries live in code (`cqf_bench/querycatalog.py`), not in this suite
folder. See [Test Cases](/cqf-bench/concepts/test-cases/) for the per-check detail.

## Defaults

`defaults` provides run-wide knobs:

- `timeout_seconds` — per-request timeout.
- `concurrency` — number of concurrent requests when executing a scenario across
  patients.
- `warmup_requests` — warmup requests issued before timing.
- `requests_per_patient` — requests issued per synthetic patient.

The `--timeout` flag on `execute_conf.py` overrides the suite's `timeout_seconds` at
run time; a scenario's own fields override the suite for that scenario. Selectivity
is not a suite default — it applies to the pool-backed queries, where it is *measured*
per code and targeted by each query (see
[Test Cases](/cqf-bench/concepts/test-cases/#selectivity)).

## HTTP outcome policy

`expected_http` classifies status codes into outcome buckets:

| Bucket | Meaning |
| --- | --- |
| `success` | Statuses considered valid (PASS) for the scenario. |
| `unsupported` | Statuses treated as "engine does not support this" (gray). |
| `warning` | Other statuses that signal server/config attention (yellow). |
| `fail` | Explicit failure statuses (red); anything unclassified also fails. |

A scenario may define its own `expected_http`; otherwise it inherits the suite's.

## Validating a suite

Suite well-formedness is covered by the test suite:

```bash
pytest tests/
```

The tests confirm that every listed scenario folder exists and is structurally
valid, that the HTTP policy is well-formed, and that no scenario folder exists on
disk without being listed in `scenario_ids` (no silently ignored orphans).

## Authoring your own

To add conformance coverage, create a `CONF###` folder with a `scenario.yaml`
and list its id in `suite.yaml`. To add capability coverage, add a pool-backed query
(`Q01`–`Q09`) — a tally predicate in `cqf_bench/answerkey.py` plus its CQL twin in
`cqf_bench/querycatalog.py`. See [Contributing](/cqf-bench/contributing/).
