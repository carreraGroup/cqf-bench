# Return Day Note

This note is meant to let you come back later and quickly recover:

- what we finished
- what we learned
- where the repo is now
- what the next task should be
- which documents and files to open first

---

## Where we left things

We completed the shared corpus / inline assembly implementation work and pushed it to:

- branch: `codex/scale5-release-readiness`
- commit: `8eb7ed4`
- commit message: `Implement shared corpus generation and inline assembly`

The branch is pushed to:

- `github/codex/scale5-release-readiness`

Two local-only files were intentionally **not** included:

- `AWS_BENCHMARK_RUNBOOK.md`
- `bench/config/local.mercury.yaml`

---

## What was implemented

### Shared corpus / inline assembly

The repo now supports:

- unified resident corpus under `corpus/setup/<patient>.json`
- explicit starter bundle under `corpus/starter/p1.json`
- scenario-specific preload bundles under `corpus/preload/<scenario>/setup/<patient>.json`
- compiled inline payloads under `corpus/inline/<scenario>/<patient>.json`
- `dataset.json` metadata for the unified layout
- `corpus_coverage.json` coverage metadata

Inline scenarios now use `assembly.yaml` and compile from paired preload setup bundles.

### Mercury adapter fix

We found and fixed the Mercury adapter issue where instance-level `Library/{id}/$evaluate` requests were still carrying the `library` parameter.

That fix is in:

- `scripts/run_benchmark.py`

### Validation coverage

We added:

- unified corpus tests
- Mercury adapter regression coverage
- scenario validation updates
- doc/help updates

Key test files:

- `tests/test_unified_corpus.py`
- `tests/test_golden_validation.py`

---

## What we validated

### Local validation

These were run and passed during the work:

- `python3 scripts/validate_scenarios.py --suite bench/scenarios/tpcqf/suite.yaml`
- `python3 -m unittest discover -s tests -v`

### Mercury validation

Mercury is now in a good place.

We verified clean runs at:

- `scale=2`
- `scale=100`
- `scale=1000`

Key point:

- Mercury CAP results were confirmed clean from the report JSON
- the previous CAP breakage was traced to Mercury behavior and adapter issues, not the final state of the harness

### CQF Ruler validation

CQF Ruler is **not** a good scaling benchmark target.

The CAP-only conclusion:

- this does **not** look like a broad new regression introduced by the shared corpus work
- most CQF Ruler CAP failures are consistent with historical baseline behavior
- inline assembly does **not** appear to be the problem
- preload bundles also looked structurally correct

Practical takeaway:

- Mercury is the scalable benchmark engine
- CQF Ruler should be treated as a low-scale compatibility/reference engine only

---

## Important conclusions from the discussion

### Mercury

- reliable and predictable
- can be benchmarked at serious scale
- good candidate for AWS instance-family and storage experiments

### CQF Ruler

- not worth forcing up the scale ladder for benchmark comparison
- should be used only for low-scale CAP compatibility checks
- failures are a mix of:
  - longstanding semantic/feature-support issues
  - load-sensitive degradation on some heavier CAPs

### Selectivity / odd percentages

We checked the harness logic.

Conclusion:

- odd-numbered selectivity values do **not** create a harness correctness bug
- generation and validation use the same rounding behavior
- the real effect is quantization/discretization, not scoring drift

---

## AWS direction we settled on

We decided the AWS work should focus on **Mercury**, not CQF Ruler.

### Architecture decision

Recommended default:

- **ARM / Graviton**
- **Amazon Linux 2023**

Reasoning:

- clean Rust-native build path
- good AWS price/performance
- simpler if standardized across the fleet

### Instance strategy

Primary comparison:

- general purpose + EBS
- compute optimized + EBS
- memory optimized + EBS

Optional secondary experiment:

- NVMe-backed local instance storage

Important framing:

- NVMe is a storage sensitivity experiment
- EBS-backed families are the main benchmark/deployment comparison

### Snapshot strategy

We decided Mercury should use:

- one **generated corpus tarball per scale**
- one **Mercury RocksDB snapshot tarball per scale**

Future fast runs should:

- restore generated corpus from S3
- restore Mercury RocksDB snapshot from S3
- start Mercury
- run `execute` only
- upload results
- terminate the instance

This is the path toward:

- “launch instance”
- “start benchmark in under 5 minutes”
- “ship results off”
- “kill the host shortly after”

---

## The document to use next

The main runbook we wrote for the next phase is:

- `docs/AWS_MERCURY_ARM_PLAYBOOK.md`

That file now includes:

- architecture recommendation
- full Amazon Linux 2023 setup
- package installs
- Rust / Cargo install
- Python setup
- Mercury source upload and native EC2 build
- `cqf-bench` upload and setup
- AWS-local Mercury engine config
- one-time Mercury RocksDB snapshot creation
- upload of RocksDB snapshots to S3
- restore-from-S3 fast path
- execute-only benchmark path
- EBS and optional NVMe guidance

If resuming cold, open this first.

---

## Files to reopen first next time

Open these in this order:

1. `docs/RETURN_DAY_NOTE.md`
2. `docs/AWS_MERCURY_ARM_PLAYBOOK.md`
3. `docs/DESIGN_SHARED_CORPUS_AND_INLINE_ASSEMBLY.md`
4. `bench/DATA_LAYOUT.md`
5. `scripts/run_benchmark.py`

If you need to review the CAP/CQF Ruler reasoning, also inspect:

- `/tmp/codex-cqfruler-s100-results/TPCQF_100_o1wpc9.json`
- `results/manual_s5_sel20_hapi/TPCQF_5_ii0xxh.json`
- `results/sanity_s5_sel20_hapi/TPCQF_5_wfxtlw.json`

If you need the Mercury clean-run evidence, inspect:

- `/tmp/codex-mercury-clean-s100-results/TPCQF_100_8l2kao.json`
- `/tmp/codex-mercury-s1000-results/TPCQF_1000_5h7qrw.json`

---

## The next task

### Immediate next task

Use `docs/AWS_MERCURY_ARM_PLAYBOOK.md` to turn the AWS Mercury workflow into a practical repeatable benchmark path.

That likely means:

1. pick one ARM instance family to bootstrap first
2. do the first full Amazon Linux 2023 Mercury build on EC2
3. create one first Mercury RocksDB snapshot for a chosen scale
4. prove the fast restore-and-execute path from S3
5. then scale out to the instance-family comparison

### Recommended first concrete checkpoint

Do this first on AWS:

- one ARM EC2 host
- Amazon Linux 2023
- Mercury built natively on-host
- one generated corpus scale, probably `1000`
- one Mercury RocksDB snapshot created and uploaded
- one fresh EC2 restore-from-S3 execute-only run

If that works cleanly, the rest of the AWS benchmark matrix becomes operational rather than speculative.

---

## Suggested next matrix after the first checkpoint

### Main EBS comparison

Run Mercury on:

- `m7g`
- `c7g`
- `r7g`

using identical:

- Mercury source revision
- `cqf-bench` source revision
- scale
- selectivity
- generated corpus artifact
- RocksDB snapshot artifact

### Optional NVMe follow-up

Once the best EBS-backed family is clear:

- repeat on a local-NVMe variant
- restore RocksDB onto NVMe
- run the same execute-only benchmark

Goal:

- determine whether Mercury is materially storage-bound

---

## One sentence memory jog

We finished and pushed the shared-corpus / inline-assembly implementation, proved Mercury is in good shape, determined CQF Ruler is not the scaling target, and the next real job is to operationalize Mercury-on-AWS using the ARM Amazon Linux runbook plus per-scale RocksDB snapshots in S3.

