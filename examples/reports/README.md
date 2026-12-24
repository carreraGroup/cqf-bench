# Example Reports

These files illustrate what CQF Bench output looks like **without having to run the
harness**. They are **synthetic, illustrative samples** — not the result of a real
benchmark run, and not official results for any engine. Numbers were hand-authored
to demonstrate the report format and status semantics.

Every real run produces, in `results/`:

- `results/<engine-name>.json` — one machine-readable results file per engine,
  written by `execute.py`.
- `results/report.html` and `results/report.md` — the branded report pair,
  rendered from those per-engine JSONs by `report.py`.

## Files here

- [`mercury-local.json`](mercury-local.json), [`hapi-cqf-ruler-local.json`](hapi-cqf-ruler-local.json)
  — illustrative per-engine results files (the shape `execute.py` writes).
- [`sample-summary.md`](sample-summary.md) — the Markdown report `report.py`
  renders from them (scorecard + scenario matrix).
- [`sample-report.html`](sample-report.html) — the branded, self-contained HTML
  report (open in a browser). Reproduce with:
  `python scripts/report.py examples/reports/*.json --out examples/reports/sample-report`

## How to read a report

The scenario matrix has two kinds of rows. **CAP** rows show correctness with
latency; **CONF** rows show the conformance bucket:

| Cell | Meaning |
|---|---|
| ✅ + p50 | CAP scenario returned the exact expected result; p50 latency shown. |
| ❌ | CAP scenario was incorrect, errored, timed out, or returned non-2xx. |
| 🟢 ok | CONF probe classified `success`. |
| ⚪ n/s | CONF probe classified `unsupported` (a clean "not implemented" — still passes). |
| 🟡 warn | CONF probe classified `warning` (server/config attention). |
| 🔴 fail | CONF probe classified `fail` (5xx / unexpected). |

Key rule: **for CAP, latency is meaningful only where the result is correct.**
Read correctness first, speed second — a fast ❌ is still a failure.

See also:

- [Output Format reference](../../docs-site/src/content/docs/reference/output-format.md)
- [GETTING_STARTED.md](../../GETTING_STARTED.md) for how to produce your own report
