# AWS Formal Benchmark Workflow

> ⚠️ **Pending pool-flow update.** The EC2 helper scripts (`scripts/aws/*.sh`) still stage and
> `generate.py` a parametric corpus, which has been retired. The formal flow now ships a Synthea
> **pool** (`bench/pools/`) and tiles it at load time — the per-run body becomes
> `load.py --pool <dir> --scale N` + `execute_synthea.py` + `report.py` (see
> [AWS_BENCHMARK_RUNBOOK.md](../AWS_BENCHMARK_RUNBOOK.md), which is updated). This EC2 automation
> is being reworked and AWS-tested separately; the methodology below (one engine per instance,
> fresh state per repetition, disclosed SUT) still stands.

This guide is the low-touch path for running **formal CQF Bench benchmarks on EC2**
with:

- **Mercury**
- **CQF Ruler**
- **S3-staged corpora**
- **one engine per instance**
- **one command to launch each benchmark run**

It is designed for paper-quality runs where you want reproducibility without
manually SSH-ing through every step.

## What This Adds

The new workflow uses three scripts:

- `scripts/aws/upload_benchmark_assets.sh`
  - Packages the current `cqf-bench` workspace
  - Generates corpora locally
  - Uploads both to S3
- `scripts/aws/launch_ec2_benchmark.sh`
  - Launches one EC2 instance per requested instance type
  - Supplies boot-time user-data
  - Self-terminates instances when the run finishes
- `scripts/aws/ec2_benchmark_runner.sh`
  - Runs on the EC2 instance
  - Installs Docker + Python
  - Downloads a corpus from S3
  - Starts the requested engine
  - Runs `load.py`, `execute.py`, `report.py`
  - Uploads logs, JSON, HTML, Markdown, and a tarball back to S3

## Recommended Paper Workflow

### 1. Pre-stage benchmark inputs once

Generate the corpora locally and upload them once:

```bash
cd /Users/angelo/cqf-bench
scripts/aws/upload_benchmark_assets.sh \
  --region us-east-1 \
  --bucket YOUR_BUCKET \
  --prefix formal-paper/2026-07-09 \
  --scale 100 \
  --scale 1000 \
  --scale 10000 \
  --scale 100000
```

This uploads:

- `artifacts/cqf-bench-src.tar.gz`
- `corpora/scale-100.tar.gz`
- `corpora/scale-1000.tar.gz`
- `corpora/scale-10000.tar.gz`
- `corpora/scale-100000.tar.gz`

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

Then launch the storage-optimized run separately if you want the corpus and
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

## Methodology Notes for a Formal Paper

To keep the study defensible:

- Run **one engine per instance**.
- Use a **fresh engine start and fresh data load for every repetition**.
- Keep the **AMI, region, subnet class, and benchmark inputs fixed** across the matrix.
- Record the **Mercury image digest**, the **CQF Ruler image digest**, the
  **instance type**, the **AMI id**, and the **exact corpus scale**.
- Run at least **3 repetitions per cell** for the final tables.
- Treat **load time** and **execute latency** as separate metrics.

## Optional Mercury-Only Extension

If you later want a **Mercury-only price/performance appendix**, add a second
ARM/Graviton matrix after the cross-engine x86_64 comparison. That gives you a
clean paper story:

1. apples-to-apples Mercury vs CQF Ruler on x86_64
2. Mercury-only price/perf exploration on Graviton
