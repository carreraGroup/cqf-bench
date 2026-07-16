---
title: Benchmark Suites
description: How suites group scenarios, set defaults, and define HTTP outcome policy.
---

A **suite** groups the reference **conformance** probes, sets shared defaults, and
declares a default HTTP outcome policy. The reference suite is **TPCQF**, defined in
`bench/scenarios/tpcqf/suite.yaml`. The suite lists **only `CONF###` ids** — the
Synthea query set is defined in code (`cqf_bench/querycatalog.py`) and run by
`execute_synthea.py`, not listed here.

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
The Synthea query set lives in code (`cqf_bench/querycatalog.py`), not in this suite
folder. See [Test Cases](/cqf-bench/concepts/test-cases/) for the per-check detail.

## Defaults

`defaults` provides run-wide knobs:

- `timeout_seconds` — per-request timeout.
- `concurrency` — number of concurrent requests when executing a scenario across
  patients.
- `warmup_requests` — warmup requests issued before timing.
- `requests_per_patient` — requests issued per synthetic patient.

The `--timeout` flag on `load.py` / `execute_synthea.py` overrides the suite's
`timeout_seconds` at run time; a scenario's own fields override the suite for that
scenario. Selectivity is not a suite default — with the Synthea corpus it is
*measured* per code and targeted by each query (see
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

Before running, confirm the suite is well-formed:

```bash
python scripts/validate_scenarios.py --suite bench/scenarios/tpcqf/suite.yaml
```

The validator checks that every listed conformance folder exists and is
structurally valid, that the HTTP policy is well-formed, and — importantly — that no
scenario folder exists on disk without being listed in `scenario_ids` (no silently
ignored orphans).

## Authoring your own

To add conformance coverage, create a `CONF###` folder with a `scenario.yaml`
and list its id in `suite.yaml`. To add capability coverage, add a query to the
Synthea set — a tally predicate in `cqf_bench/answerkey.py` plus its CQL twin in
`cqf_bench/querycatalog.py`. See [Contributing](/cqf-bench/contributing/).
