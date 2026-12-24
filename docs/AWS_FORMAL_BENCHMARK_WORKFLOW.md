# AWS Formal Benchmark Workflow

This guide is the low-touch path for running **formal CQF Bench benchmarks on EC2**
with:

- **Mercury**
- **CQF Ruler**
- **a Synthea reference pool tiled at load time** (no per-scale corpus generation)
- **one engine per instance**
- **one command to launch each benchmark run**

It is designed for paper-quality runs where you want reproducibility without
manually SSH-ing through every step.

## The Data Model: Pool + Tile-at-Load

There is **no per-scale corpus generation**. A single Synthea reference **pool** is tiled
**deterministically** to `N` patients at load time. A scale is produced by tiling, not by
generating a bespoke dataset:

- The in-repo **tiny** pool (`bench/pools/tiny`) ships inside the harness tarball, so most
  runs need no pool download at all.
- Larger pools are either hash-pinned **registry tiers** fetched on the instance with
  `scripts/fetch_pool.py --tier <name>` (downloads + sha256-verifies + caches under
  `~/.cache/cqf-bench/pools`), or a maintainer-built pool staged to S3 via
  `upload_benchmark_assets.sh --pool` and downloaded with `--pool-s3`.

Because tiling is deterministic and predicate-preserving, a scale-`N` run reuses the pool's
**frozen answer key**: `answer(N) = k · answer(pool)` where `N = k · |pool|`. No per-scale
oracle regeneration is needed — the same `answer-key.json` validates every scale.

The per-run body on the instance is:

```bash
load.py            --pool <pool_dir> --scale N   # tiles to N patients, streams into engine
execute_synthea.py --pool <pool_dir> --scale N   # same scale/seed; runs the full Q## set
report.py          --dir <results>               # HTML + Markdown
```

## What This Adds

The workflow uses three scripts:

- `scripts/aws/upload_benchmark_assets.sh`
  - Packages this checkout's tracked files (harness), which carries `bench/pools/tiny`
  - Optionally tars + sha256s + uploads a maintainer-built pool (`--pool`)
  - Uploads to S3
- `scripts/aws/launch_ec2_benchmark.sh`
  - Launches one EC2 instance per requested instance type
  - Supplies boot-time user-data
  - Self-terminates instances when the run succeeds, fails, or reaches
    `--max-runtime-hours` (default 12)
- `scripts/aws/ec2_benchmark_runner.sh`
  - Runs on the EC2 instance
  - Installs Docker + Python
  - Resolves the pool once (in-harness tiny / `--pool-tier` / `--pool-s3`)
  - Starts the requested engine
  - Runs `load.py --pool/--scale`, `execute_synthea.py`, `report.py`
  - Uploads logs, JSON, HTML, Markdown, and a tarball back to S3

## Recommended Paper Workflow

### 1. Pre-stage benchmark inputs once

Upload the harness once. The harness already carries the in-repo tiny pool, so for tiny-pool
runs this is all you need:

```bash
cd /Users/angelo/cqf-bench
scripts/aws/upload_benchmark_assets.sh \
  --region us-east-1 \
  --bucket YOUR_BUCKET \
  --prefix formal-paper/2026-07-09
```

This uploads:

- `artifacts/cqf-bench-src.tar.gz` (carries `bench/pools/tiny`)

**Optional — stage a larger pool.** If you want to run above the tiny pool and the tier is not
published in the registry, build a pool from a Synthea FHIR output directory and stage it:

```bash
# Maintainer machine: Synthea FHIR dir -> pool + answer-key.json
scripts/build_pool.py \
  --fhir-dir /path/to/synthea/output/fhir \
  --out /path/to/pools/standard \
  --synthea-version 3.2.0 --seed 0 --region Massachusetts

# Tar + sha256 + upload the pool alongside the harness
scripts/aws/upload_benchmark_assets.sh \
  --region us-east-1 \
  --bucket YOUR_BUCKET \
  --prefix formal-paper/2026-07-09 \
  --pool /path/to/pools/standard
```

That adds:

- `pools/standard.tar.gz`

which instances download with `--pool-s3 pools/standard.tar.gz`. Alternatively, use a published
registry tier directly with `--pool-tier standard` (no upload needed).

> **Pool availability today.** Only the in-git `tiny` pool (~277 patients) is published;
> `standard` and `blaze` are declared in `bench/pools/registry.yaml` with `published: false`,
> so `--pool-tier standard` will fail until a maintainer uploads them. Until then, build a
> pool locally with `build_pool.py` and stage it with `--pool-s3` (above). For paper-quality
> numbers prefer a real 10k/100k pool: tiling `tiny` to a large scale is mostly repetition,
> which flatters caches and is not a defensible headline figure.

### 2. Publish the Mercury benchmark image

From Apple Silicon, do **not** rely on a plain local Docker build for this step.
Use a **multi-arch buildx push** so the published tag includes at least
`linux/amd64` for the EC2 fleet.

The recommended wrapper is:

```bash
cd /Users/angelo/cqf-bench
scripts/aws/build_and_push_mercury_ecr.sh \
  --region us-east-1 \
  --tag paper-20260709
```

That wrapper:

- detects your AWS account id
- creates the ECR repo if needed
- ensures a buildx builder exists
- logs into ECR
- calls Mercury's existing multi-arch build helper from `/Users/angelo/mercury-r`
- pushes a manifest list for `linux/amd64,linux/arm64`

The resulting image ref will look like:

```text
123456789012.dkr.ecr.us-east-1.amazonaws.com/mercury-cqf-bench:paper-20260709
```

For a strict Mercury vs CQF Ruler comparison, prefer a single immutable tag for
the whole run and record the pushed image digest in the paper.

### 3. Smoke-test on one on-demand instance

Run one small job first before launching the full matrix:

```bash
cd /Users/angelo/cqf-bench
scripts/aws/launch_ec2_benchmark.sh \
  --region us-east-1 \
  --bucket YOUR_BUCKET \
  --prefix formal-paper/2026-07-09 \
  --ami-id ami-xxxxxxxx \
  --subnet-id subnet-xxxxxxxx \
  --security-group-id sg-xxxxxxxx \
  --iam-instance-profile-name cqf-bench-runner \
  --instance-type m7i-flex.xlarge \
  --engine mercury \
  --mercury-image 123456789012.dkr.ecr.us-east-1.amazonaws.com/mercury-cqf-bench:paper-20260709 \
  --scales 100 \
  --repetitions 1
```

With no `--pool-tier` / `--pool-s3`, this tiles the in-harness tiny pool to 100 patients.

Wait until results appear in S3, inspect them, and only then launch the full set.

## Suggested Cross-Engine Instance Matrix

For the **main Mercury vs CQF Ruler paper comparison**, use **x86_64** instances
so both engines run on the same architecture with the least surprise.

Suggested first-pass matrix:

- General / cheaper baseline: `m7i-flex.xlarge`
- Compute optimized: `c7i.xlarge`
- Memory optimized: `r7i.xlarge`
- Storage optimized: `i4i.xlarge`

For the first pass, treat the matrix as two launch groups:

- **EBS-backed group:** `m7i-flex.xlarge`, `c7i.xlarge`, `r7i.xlarge`
- **Local-NVMe group:** `i4i.xlarge` launched separately with `--stage-device /dev/nvme1n1`

Suggested launch pattern:

### Mercury

```bash
scripts/aws/launch_ec2_benchmark.sh \
  --region us-east-1 \
  --bucket YOUR_BUCKET \
  --prefix formal-paper/2026-07-09 \
  --ami-id ami-xxxxxxxx \
  --subnet-id subnet-xxxxxxxx \
  --security-group-id sg-xxxxxxxx \
  --iam-instance-profile-name cqf-bench-runner \
  --engine mercury \
  --mercury-image 123456789012.dkr.ecr.us-east-1.amazonaws.com/mercury-cqf-bench:paper-20260709 \
  --scales 100,1000,10000,100000 \
  --repetitions 3 \
  --instance-type m7i-flex.xlarge \
  --instance-type c7i.xlarge \
  --instance-type r7i.xlarge
```

Then launch the storage-optimized run separately if you want the staged pool and
engine state on local NVMe:

```bash
scripts/aws/launch_ec2_benchmark.sh \
  --region us-east-1 \
  --bucket YOUR_BUCKET \
  --prefix formal-paper/2026-07-09 \
  --ami-id ami-xxxxxxxx \
  --subnet-id subnet-xxxxxxxx \
  --security-group-id sg-xxxxxxxx \
  --iam-instance-profile-name cqf-bench-runner \
  --engine mercury \
  --mercury-image 123456789012.dkr.ecr.us-east-1.amazonaws.com/mercury-cqf-bench:paper-20260709 \
  --scales 100,1000,10000,100000 \
  --repetitions 3 \
  --instance-type i4i.xlarge \
  --stage-device /dev/nvme1n1
```

### CQF Ruler baseline

For CQF Ruler, keep the scale list smaller unless you have already validated
stability beyond the smaller tiers:

```bash
scripts/aws/launch_ec2_benchmark.sh \
  --region us-east-1 \
  --bucket YOUR_BUCKET \
  --prefix formal-paper/2026-07-09 \
  --ami-id ami-xxxxxxxx \
  --subnet-id subnet-xxxxxxxx \
  --security-group-id sg-xxxxxxxx \
  --iam-instance-profile-name cqf-bench-runner \
  --engine hapi-cqf-ruler \
  --scales 100,1000 \
  --repetitions 3 \
  --instance-type m7i-flex.xlarge \
  --instance-type c7i.xlarge \
  --instance-type r7i.xlarge
```

If you want the storage-optimized CQF Ruler run to use local NVMe, launch
`i4i.xlarge` separately with `--stage-device /dev/nvme1n1`.

### Selecting a larger pool

Both engines take the same pool options. To run above the tiny pool, add **one** of:

```bash
--pool-tier standard              # resolved on-instance via fetch_pool.py (hash-pinned)
--pool-s3 pools/standard.tar.gz   # staged earlier with upload_benchmark_assets.sh --pool
```

The pool is resolved **once per instance** and tiled for every scale in `--scales`.

## Cost safety

Each instance terminates itself on success, on any error, on a reboot, and at a hard
deadline set as its first boot step. The deadline is 12 hours unless you pass
`--max-runtime-hours N`; a run that needs longer is cut off, so raise it for large scales.

If an instance never runs its boot script, none of this applies. Check for leftovers after a
run, and set an AWS Budgets alert on the account:

```bash
aws ec2 describe-instances --region us-east-1 \
  --filters Name=tag:Project,Values=cqf-bench Name=instance-state-name,Values=pending,running \
  --query 'Reservations[].Instances[].[InstanceId,LaunchTime]' --output table
```

## Spot vs On-Demand

### Recommended split

- Use **On-Demand** for the first smoke test.
- Use **Spot** for repeated mid-scale runs once the workflow is stable.
- For the largest, longest, or paper-critical runs, consider staying on
  **On-Demand** unless interruption risk is acceptable.

Enable Spot by adding:

```bash
--market spot
```

Because uploads happen after every repetition, partial progress is preserved even
if you later decide to split large runs into smaller jobs.

## IAM / Network Requirements

The instance profile should at minimum allow:

- `s3:GetObject`
- `s3:PutObject`
- `s3:ListBucket`
- `ecr:GetAuthorizationToken`
- `ecr:BatchGetImage`
- `ecr:GetDownloadUrlForLayer`
- `ecr:BatchCheckLayerAvailability`

The instance also needs outbound internet access so it can:

- install Amazon Linux packages
- pull container images
- reach S3 and ECR
- reach the pool host, **if** you use `--pool-tier` (the runner calls `fetch_pool.py`, which
  downloads a hash-pinned pool from GitHub Releases / Zenodo). Not needed when you use the
  in-harness `tiny` pool or stage a pool to S3 with `--pool-s3`.

## Result Layout in S3

Every launched instance gets a unique `run_id`, and uploads to:

```text
s3://BUCKET/PREFIX/results/RUN_ID/
```

Within that prefix you will see:

- `run-summary.json`
- `logs/runner.log`
- `scale-N/repetition-M/metadata.json`
- `scale-N/repetition-M/results/*.json`
- `scale-N/repetition-M/report/report.html`
- `scale-N/repetition-M/report/report.md`
- `scale-N/repetition-M/engine.log`
- `scale-N/repetition-M.tar.gz`

`run-summary.json` and each `metadata.json` record the resolved `pool_dir`, the `scale`, the
tiling `seed`, and the execute `mode`, so a run's exact tiling is reconstructible from the
artifacts alone.

## Methodology Notes for a Formal Paper

To keep the study defensible:

- Run **one engine per instance**.
- Use a **fresh engine start and fresh data load for every repetition**.
- Keep the **AMI, region, subnet class, and benchmark inputs fixed** across the matrix.
- Record the **Mercury image digest**, the **CQF Ruler image digest**, the
  **instance type**, the **AMI id**, and the **exact pool + scale + seed**.
- Use the **same pool** for every cell in the matrix. Since tiling is deterministic and
  predicate-preserving, every scale shares the pool's frozen answer key — correctness is
  validated against one oracle rather than a per-scale regenerated one.
- Run at least **3 repetitions per cell** for the final tables.
- Treat **load time** and **execute latency** as separate metrics.

## Optional Mercury-Only Extension

If you later want a **Mercury-only price/performance appendix**, add a second
ARM/Graviton matrix after the cross-engine x86_64 comparison. That gives you a
clean paper story:

1. apples-to-apples Mercury vs CQF Ruler on x86_64
2. Mercury-only price/perf exploration on Graviton
