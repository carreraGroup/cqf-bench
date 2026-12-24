# AWS Mercury Benchmark Playbook (ARM / Amazon Linux 2023)

This playbook is the recommended path for running `cqf-bench` against **Mercury** on **AWS EC2**.

It is intentionally explicit and command-by-command.

## Recommendation

- **Architecture:** `arm64` / **AWS Graviton**
- **OS:** **Amazon Linux 2023**
- **Primary storage test:** **EBS-backed instances**
- **Optional storage sensitivity test:** instance-local **NVMe**

### Why ARM / Graviton

This is the default recommendation for Mercury because:

- Mercury is built from source and does not require x86-only binaries.
- Rust builds cleanly on Linux ARM in normal cases.
- AWS documents that Graviton instances can provide **up to 40% better price performance** than comparable x86 instances for many workloads.
- Using one architecture consistently keeps the benchmark fleet simpler.

References:

- AWS Graviton getting started: [https://aws.amazon.com/ec2/graviton/getting-started/](https://aws.amazon.com/ec2/graviton/getting-started/)
- Amazon Linux 2023 package management (`dnf`): [https://docs.aws.amazon.com/linux/al2023/ug/package-management.html](https://docs.aws.amazon.com/linux/al2023/ug/package-management.html)
- Amazon Linux 2023 Python: [https://docs.aws.amazon.com/linux/al2023/ug/python.html](https://docs.aws.amazon.com/linux/al2023/ug/python.html)

## Test strategy

### Main comparison

Run Mercury on:

- **general purpose + EBS**
- **compute optimized + EBS**
- **memory optimized + EBS**

Suggested ARM families:

- General: `m7g`
- Compute: `c7g`
- Memory: `r7g`

### Optional storage experiment

After picking the best EBS-backed family, repeat on an instance type with **local NVMe** and restore the prepared benchmark data onto NVMe before starting Mercury.

Use NVMe as a **performance sensitivity experiment**, not the default benchmark path.

## Two operating modes

### Mode A — first-time bootstrap

Use this when you are bringing up the process from scratch.

### Mode B — fast repeatable run (< 5 minutes to benchmark start)

Use this after you have created:

- a reusable AMI with toolchain installed, or
- a reusable S3 tarball containing the Mercury source tree and prepared benchmark artifacts

If your goal is **“launch instance, start test in under 5 minutes”**, you should eventually standardize on **Mode B**.

---

## Variables used below

Set these on **your local machine** first.

```bash
export AWS_REGION="us-east-1"
export AWS_BUCKET="your-benchmark-bucket"
export AWS_PREFIX="cqf-bench"
export EC2_KEY_NAME="your-keypair-name"
export EC2_SUBNET_ID="subnet-xxxxxxxx"
export EC2_SECURITY_GROUP_ID="sg-xxxxxxxx"
export EC2_INSTANCE_TYPE="m7g.xlarge"
export EC2_AMI_ID="ami-xxxxxxxx"
export SSH_KEY_PATH="$HOME/.ssh/your-keypair.pem"
```

Benchmark data is described by a **reference pool** plus a **scale**, not by a
pre-generated corpus. Set these on the **EC2 instance** (the pool path is
repo-relative, so it resolves the same way locally and on the instance):

```bash
# In-repo reference pool — ships inside the cqf-bench tarball, nothing to stage.
export POOL_DIR="$HOME/src/cqf-bench/bench/pools/tiny"

# Target patient count for a run. Loading and executing must use the same value.
export SCALE=1000
```

You will also need:

- Mercury source at `/Users/angelo/mercury-r`
- `cqf-bench` repo available locally
- AWS CLI authenticated locally

---

# Part 1 — Prepare artifacts on your local machine

## 1.1 Package Mercury source for upload

Run on your **local machine**:

```bash
cd /Users/angelo
tar -czf mercury-r.tar.gz mercury-r
aws s3 cp mercury-r.tar.gz "s3://${AWS_BUCKET}/${AWS_PREFIX}/artifacts/mercury-r.tar.gz" --region "${AWS_REGION}"
```

## 1.2 Package `cqf-bench` source for upload

Run on your **local machine**:

```bash
cd /Users/angelo
tar -czf cqf-bench.tar.gz cqf-bench
aws s3 cp cqf-bench.tar.gz "s3://${AWS_BUCKET}/${AWS_PREFIX}/artifacts/cqf-bench.tar.gz" --region "${AWS_REGION}"
```

## 1.3 Benchmark data — nothing to pre-generate

There is **no per-scale data generation step**. Benchmark data comes from a single
Synthea **reference pool** that is tiled deterministically to `N` patients **at load
time**. Scale is a runtime argument, not a build artifact.

The in-repo pool `bench/pools/tiny` (~300 patients) ships inside the `cqf-bench`
source tarball you uploaded in step 1.2, so for most runs **there is nothing extra to
stage** — the pool is already on the instance once you unpack `cqf-bench`.

Because tiling is deterministic and predicate-preserving, a scale-`N` run reuses the
pool's frozen answer key: `answer(N) = k · answer(pool)`, where `k` is the tiling
factor. No per-scale oracle has to be regenerated, and the same `--scale`/`--seed`
pair always reproduces the same dataset.

If you need a larger pool than `tiny`, there are two options:

**Option A — fetch a hash-pinned tier on the instance.** Requires outbound network
access from the instance to the pool host:

```bash
python3 scripts/fetch_pool.py --list            # show available tiers
python3 scripts/fetch_pool.py --tier standard   # downloads + sha256-verifies + caches
```

Pools are cached under `~/.cache/cqf-bench/pools`, and `--pool standard` resolves the
tier by name from then on.

**Option B — build a pool and stage it to S3.** Maintainer path, useful when the
instance has no outbound access to the pool host. Build locally from Synthea output:

```bash
python3 scripts/build_pool.py \
  --fhir-dir /path/to/synthea/output/fhir \
  --out /tmp/pool-standard \
  --synthea-version 3.2.0 \
  --seed 1 \
  --region Massachusetts
```

Then package and upload it alongside the other artifacts:

```bash
cd /tmp
tar -czf pool-standard.tar.gz pool-standard
aws s3 cp pool-standard.tar.gz "s3://${AWS_BUCKET}/${AWS_PREFIX}/pools/pool-standard.tar.gz" --region "${AWS_REGION}"
```

On the instance, download and unpack it like any other tarball, then point `POOL_DIR`
at the extracted directory.

---

# Part 2 — Launch the EC2 instance

## 2.1 Launch the instance

Run on your **local machine**:

```bash
aws ec2 run-instances \
  --region "${AWS_REGION}" \
  --image-id "${EC2_AMI_ID}" \
  --instance-type "${EC2_INSTANCE_TYPE}" \
  --key-name "${EC2_KEY_NAME}" \
  --subnet-id "${EC2_SUBNET_ID}" \
  --security-group-ids "${EC2_SECURITY_GROUP_ID}" \
  --instance-initiated-shutdown-behavior terminate \
  --user-data $'#!/usr/bin/env bash\nshutdown -h +720' \
  --block-device-mappings '[
    {
      "DeviceName": "/dev/xvda",
      "Ebs": {
        "VolumeSize": 100,
        "VolumeType": "gp3",
        "DeleteOnTermination": true
      }
    }
  ]' \
  --tag-specifications '[
    {
      "ResourceType": "instance",
      "Tags": [
        {"Key": "Name", "Value": "cqf-bench-mercury-arm"},
        {"Key": "Project", "Value": "cqf-bench"}
      ]
    }
  ]'
```

The `--user-data` line terminates the instance after 12 hours, so a forgotten one cannot
keep billing. Raise the 720 minutes if you need longer. A reboot clears the limit.

Copy the returned `InstanceId`.

```bash
export INSTANCE_ID="i-xxxxxxxxxxxxxxxxx"
```

## 2.2 Wait for the instance to be running

Run on your **local machine**:

```bash
aws ec2 wait instance-running --region "${AWS_REGION}" --instance-ids "${INSTANCE_ID}"
```

## 2.3 Get the public IP

Run on your **local machine**:

```bash
export INSTANCE_IP="$(aws ec2 describe-instances \
  --region "${AWS_REGION}" \
  --instance-ids "${INSTANCE_ID}" \
  --query 'Reservations[0].Instances[0].PublicIpAddress' \
  --output text)"

echo "${INSTANCE_IP}"
```

## 2.4 SSH into the instance

Run on your **local machine**:

```bash
ssh -i "${SSH_KEY_PATH}" ec2-user@"${INSTANCE_IP}"
```

Everything below in Parts 3 through 8 runs on the **EC2 instance** unless noted otherwise.

---

# Part 3 — Full first-time bootstrap on Amazon Linux 2023

## 3.1 Update the OS

```bash
sudo dnf update -y
```

## 3.2 Install system packages

```bash
sudo dnf install -y \
  git \
  curl \
  wget \
  tar \
  gzip \
  unzip \
  which \
  jq \
  awscli \
  gcc \
  gcc-c++ \
  clang \
  cmake \
  make \
  pkgconfig \
  perl-core \
  openssl-devel \
  zlib-devel \
  bzip2 \
  bzip2-devel \
  xz \
  xz-devel \
  lz4-devel \
  snappy-devel \
  zstd-devel \
  python3 \
  python3-pip \
  python3-devel
```

## 3.3 Verify Python

```bash
python3 --version
pip3 --version
```

## 3.4 Install Rust and Cargo with `rustup`

```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs -o /tmp/rustup.sh
sh /tmp/rustup.sh -y
```

Load Cargo into the current shell:

```bash
source "$HOME/.cargo/env"
```

Verify:

```bash
rustc --version
cargo --version
rustup show
```

## 3.5 Create working directories

```bash
mkdir -p "$HOME/src"
mkdir -p "$HOME/run"
mkdir -p "$HOME/results"
mkdir -p "$HOME/artifacts"
mkdir -p "$HOME/logs"
```

---

# Part 4 — Download Mercury and `cqf-bench` sources

## 4.1 Download and unpack Mercury source

```bash
cd "$HOME/src"
aws s3 cp "s3://${AWS_BUCKET}/${AWS_PREFIX}/artifacts/mercury-r.tar.gz" .
tar -xzf mercury-r.tar.gz
```

## 4.2 Download and unpack `cqf-bench`

```bash
cd "$HOME/src"
aws s3 cp "s3://${AWS_BUCKET}/${AWS_PREFIX}/artifacts/cqf-bench.tar.gz" .
tar -xzf cqf-bench.tar.gz
```

## 4.3 Create Python virtual environment for `cqf-bench`

```bash
cd "$HOME/src/cqf-bench"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

If your repo has a `requirements.txt`, install it:

```bash
if [ -f requirements.txt ]; then
  pip install -r requirements.txt
fi
```

If your repo relies only on the Python standard library, this step will be a no-op.

---

# Part 5 — Build Mercury natively on the EC2 instance

## 5.1 Build Mercury

```bash
cd "$HOME/src/mercury-r"
source "$HOME/.cargo/env"
cargo build --release --locked -p mercury
```

## 5.2 Verify the binary exists

```bash
ls -lh "$HOME/src/mercury-r/target/release/mercury"
```

## 5.3 Optional: save the built binary to S3 for reuse on the same architecture

```bash
aws s3 cp \
  "$HOME/src/mercury-r/target/release/mercury" \
  "s3://${AWS_BUCKET}/${AWS_PREFIX}/bin/linux-arm64/mercury" \
  --region "${AWS_REGION}"
```

---

# Part 6 — Prepare benchmark configuration on the EC2 instance

## 6.1 Create an AWS-local Mercury engine config

```bash
cat > "$HOME/src/cqf-bench/bench/config/aws.mercury.local.yaml" <<'EOF'
engines:
- name: mercury-local
  adapter: mercury-cqf
  base_url: http://127.0.0.1:8080
  cqf_base_path: /cqf
  data_base_path: /api
  fhir_base_path: /fhir
  headers: {}
EOF
```

## 6.2 Create a Mercury start script

```bash
cat > "$HOME/run/start-mercury.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

BIN="${HOME}/src/mercury-r/target/release/mercury"
DATA_DIR="${1:-${HOME}/run/mercury-data}"
LOG_FILE="${2:-${HOME}/logs/mercury.log}"
PID_FILE="${HOME}/run/mercury.pid"

mkdir -p "$(dirname "$LOG_FILE")"
mkdir -p "$DATA_DIR"
mkdir -p "$(dirname "$PID_FILE")"

# Mercury env knobs for large-scale benchmarks (the engine config's docker.env
# sets these for the Docker path; the native binary needs them exported here).
export MERCURY_PACKS=interoperability
export MALLOC_ARENA_MAX=2

nohup "$BIN" \
  --data-dir "$DATA_DIR" \
  --host 127.0.0.1 \
  --port 8080 \
  > "$LOG_FILE" 2>&1 &

echo $! > "$PID_FILE"
echo "Mercury started with PID $(cat "$PID_FILE")"
EOF
chmod +x "$HOME/run/start-mercury.sh"
```

## 6.3 Create a Mercury stop script

```bash
cat > "$HOME/run/stop-mercury.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

PID_FILE="${HOME}/run/mercury.pid"

if [ -f "$PID_FILE" ]; then
  kill "$(cat "$PID_FILE")" || true
  rm -f "$PID_FILE"
fi
EOF
chmod +x "$HOME/run/stop-mercury.sh"
```

## 6.4 Create a health-wait script

```bash
cat > "$HOME/run/wait-for-mercury.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

for _ in $(seq 1 120); do
  if curl -fsS http://127.0.0.1:8080/cqf/metadata >/dev/null; then
    echo "Mercury is healthy"
    exit 0
  fi
  sleep 1
done

echo "Mercury did not become healthy in time" >&2
exit 1
EOF
chmod +x "$HOME/run/wait-for-mercury.sh"
```

---

# Part 7 — One-time creation of a Mercury RocksDB snapshot for a scale

You need **one snapshot per scale factor** that you want to benchmark quickly later.

Examples:

- one snapshot for `scale=100`
- one snapshot for `scale=1000`
- one snapshot for `scale=10000`
- one snapshot for `scale=100000`

This section shows how to create the **first** Mercury data snapshot for a scale.

## 7.1 Confirm the reference pool is present

The pool ships inside the `cqf-bench` tarball, so nothing needs downloading:

```bash
export POOL_DIR="$HOME/src/cqf-bench/bench/pools/tiny"
export SCALE=1000
ls -lah "$POOL_DIR"
```

You should see `manifest.json` and `answer-key.json`. To snapshot a scale larger than
the `tiny` pool comfortably supports, fetch or stage a bigger pool first (see 1.3) and
point `POOL_DIR` at it.

## 7.2 Start Mercury with an empty data directory

```bash
rm -rf "$HOME/run/mercury-data-scale1000"
"$HOME/run/start-mercury.sh" "$HOME/run/mercury-data-scale1000" "$HOME/logs/mercury-scale1000.log"
```

## 7.3 Wait for health

```bash
"$HOME/run/wait-for-mercury.sh"
```

## 7.4 Activate `cqf-bench` Python environment

```bash
cd "$HOME/src/cqf-bench"
source .venv/bin/activate
```

## 7.5 Load the scale data into Mercury

`--pool` tiles the reference pool to `--scale` patients and streams the result straight
into the engine — no intermediate corpus is materialized on disk.

```bash
python3 scripts/load.py \
  --pool "$POOL_DIR" \
  --scale "$SCALE" \
  --engines bench/config/aws.mercury.local.yaml \
  --engine mercury-local
```

At this point Mercury has built the on-disk RocksDB state for `scale=1000`.

Record the `--scale` and `--seed` used (seed defaults to `0`). Any later run against
this snapshot must pass the same values.

## 7.6 Stop Mercury cleanly before snapshotting

```bash
"$HOME/run/stop-mercury.sh"
```

Wait a moment:

```bash
sleep 3
```

## 7.7 Package the Mercury data directory

```bash
cd "$HOME/run"
tar -czf mercury-rocksdb-scale1000.tar.gz mercury-data-scale1000
```

## 7.8 Upload the Mercury RocksDB snapshot to S3

```bash
aws s3 cp \
  "$HOME/run/mercury-rocksdb-scale1000.tar.gz" \
  "s3://${AWS_BUCKET}/${AWS_PREFIX}/rocksdb/mercury-rocksdb-scale1000.tar.gz" \
  --region "${AWS_REGION}"
```

## 7.9 Record the pool identity beside the snapshot

Execute-only runs read scenario metadata and the answer key from the **pool**, which
already ships with `cqf-bench` — there is no corpus tree to archive. What matters is
that a snapshot is only valid for the exact pool, scale, and seed that built it, so
note them next to the artifact:

```bash
cat > "$HOME/run/mercury-rocksdb-scale1000.meta.json" <<EOF
{"pool": "bench/pools/tiny", "scale": ${SCALE}, "seed": 0}
EOF

aws s3 cp \
  "$HOME/run/mercury-rocksdb-scale1000.meta.json" \
  "s3://${AWS_BUCKET}/${AWS_PREFIX}/rocksdb/mercury-rocksdb-scale1000.meta.json" \
  --region "${AWS_REGION}"
```

## 7.10 Repeat for every scale you care about

Repeat the same sequence for:

- `100`
- `1000`
- `10000`
- `100000`

using matching names like:

- `mercury-rocksdb-scale100.tar.gz`
- `mercury-rocksdb-scale1000.tar.gz`
- `mercury-rocksdb-scale10000.tar.gz`
- `mercury-rocksdb-scale100000.tar.gz`

---

# Part 8 — Run a benchmark from a saved Mercury RocksDB snapshot

This is the recommended **fast** path for repeat runs.

## 8.1 Set the pool and scale

Use the same pool, scale, and seed that produced the snapshot (see 7.9):

```bash
export POOL_DIR="$HOME/src/cqf-bench/bench/pools/tiny"
export SCALE=1000
```

## 8.2 Download the Mercury RocksDB snapshot

```bash
cd "$HOME/run"
aws s3 cp "s3://${AWS_BUCKET}/${AWS_PREFIX}/rocksdb/mercury-rocksdb-scale1000.tar.gz" .
```

## 8.3 Restore the Mercury RocksDB snapshot

```bash
rm -rf "$HOME/run/mercury-data-scale1000"
tar -xzf "$HOME/run/mercury-rocksdb-scale1000.tar.gz" -C "$HOME/run"
```

Verify:

```bash
ls -lah "$HOME/run/mercury-data-scale1000"
```

## 8.4 Start Mercury against the restored data

```bash
"$HOME/run/start-mercury.sh" "$HOME/run/mercury-data-scale1000" "$HOME/logs/mercury-scale1000.log"
"$HOME/run/wait-for-mercury.sh"
```

## 8.5 Activate `cqf-bench`

```bash
cd "$HOME/src/cqf-bench"
source .venv/bin/activate
```

## 8.6 Run execute only

Because Mercury is already preloaded from the restored RocksDB state, you can skip
`load.py` and go straight to execution. The `--scale`/`--seed` must match the load that
built the snapshot, so the frozen answer key lines up with the data in RocksDB.

```bash
export OUTDIR="$HOME/results/scale1000"

python3 scripts/execute_synthea.py \
  --pool "$POOL_DIR" \
  --scale "$SCALE" \
  --engines bench/config/aws.mercury.local.yaml \
  --engine mercury-local \
  --out "$OUTDIR"

python3 scripts/report.py --dir "$OUTDIR" --out "$OUTDIR/report"
```

This runs the full `Q01`–`Q09` set. Raw results land in `$OUTDIR`; `report.py` renders
`report.html` and `report.md` under `$OUTDIR/report`.

## 8.7 Upload results

```bash
aws s3 cp \
  "$HOME/results/scale1000" \
  "s3://${AWS_BUCKET}/${AWS_PREFIX}/results/scale1000/" \
  --recursive \
  --region "${AWS_REGION}"
```

---

# Part 9 — Run a benchmark from the reference pool with live load

This is slower than restoring a RocksDB snapshot, but it is still useful when creating the first snapshot.

## 9.1 Set the pool and scale

The pool ships with `cqf-bench`, so there is nothing to download:

```bash
export POOL_DIR="$HOME/src/cqf-bench/bench/pools/tiny"
export SCALE=1000
export OUTDIR="$HOME/results/scale1000"
ls -lah "$POOL_DIR"
```

## 9.2 Start Mercury

```bash
"$HOME/run/start-mercury.sh" "$HOME/run/mercury-data" "$HOME/logs/mercury.log"
```

## 9.3 Wait for health

```bash
"$HOME/run/wait-for-mercury.sh"
```

## 9.4 Activate `cqf-bench` Python environment

```bash
cd "$HOME/src/cqf-bench"
source .venv/bin/activate
```

## 9.5 Load data into Mercury

```bash
python3 scripts/load.py \
  --pool "$POOL_DIR" \
  --scale "$SCALE" \
  --engines bench/config/aws.mercury.local.yaml \
  --engine mercury-local
```

## 9.6 Execute the benchmark

`--scale` and `--seed` must match the load above.

```bash
python3 scripts/execute_synthea.py \
  --pool "$POOL_DIR" \
  --scale "$SCALE" \
  --engines bench/config/aws.mercury.local.yaml \
  --engine mercury-local \
  --out "$OUTDIR"

python3 scripts/report.py --dir "$OUTDIR" --out "$OUTDIR/report"
```

## 9.7 Inspect the results

```bash
find "$OUTDIR" -maxdepth 2 -type f | sort
```

You should see artifacts like:

- report HTML
- summary JSON
- summary Markdown
- SVG charts

---

# Part 10 — Move results off the instance

## 10.1 Upload raw results directory to S3

```bash
aws s3 cp \
  "$HOME/results/scale1000" \
  "s3://${AWS_BUCKET}/${AWS_PREFIX}/results/scale1000/" \
  --recursive \
  --region "${AWS_REGION}"
```

## 10.2 Optional: archive the result bundle first

```bash
cd "$HOME/results"
tar -czf scale1000-results.tar.gz scale1000
aws s3 cp \
  scale1000-results.tar.gz \
  "s3://${AWS_BUCKET}/${AWS_PREFIX}/results/scale1000-results.tar.gz" \
  --region "${AWS_REGION}"
```

---

# Part 11 — Stop Mercury and terminate the instance

## 11.1 Stop Mercury

```bash
"$HOME/run/stop-mercury.sh"
```

## 11.2 Exit the SSH session

```bash
exit
```

## 11.3 Terminate the EC2 instance

Run on your **local machine**:

```bash
aws ec2 terminate-instances \
  --region "${AWS_REGION}" \
  --instance-ids "${INSTANCE_ID}"
```

Optionally wait for termination:

```bash
aws ec2 wait instance-terminated \
  --region "${AWS_REGION}" \
  --instance-ids "${INSTANCE_ID}"
```

---

# Part 12 — Fast repeatable run (< 5 minutes to benchmark start)

This is the mode you should standardize on after the first working pass.

## Preconditions

You already have:

- a reusable AMI with:
  - system packages installed
  - Rust installed
  - Python virtualenv created
  - Mercury source already present, or Mercury binary already built
  - the `cqf-bench` repo (and therefore the in-repo reference pool) already present
- Mercury RocksDB snapshots already uploaded to S3, one per scale

## Fast-run sequence

### 10.1 Launch from the prepared AMI

Use the same `aws ec2 run-instances` command as above.

### 10.2 SSH in

```bash
ssh -i "${SSH_KEY_PATH}" ec2-user@"${INSTANCE_IP}"
```

### 12.3 Set the pool and scale

The pool is already on the AMI inside the `cqf-bench` tree — nothing to download:

```bash
export POOL_DIR="$HOME/src/cqf-bench/bench/pools/tiny"
export SCALE=1000
export OUTDIR="$HOME/results/scale1000"
```

### 12.4 Download and restore the prepared Mercury RocksDB snapshot

```bash
cd "$HOME/run"
aws s3 cp "s3://${AWS_BUCKET}/${AWS_PREFIX}/rocksdb/mercury-rocksdb-scale1000.tar.gz" .
rm -rf "$HOME/run/mercury-data-scale1000"
tar -xzf "$HOME/run/mercury-rocksdb-scale1000.tar.gz" -C "$HOME/run"
```

### 12.5 Start Mercury

```bash
"$HOME/run/start-mercury.sh" "$HOME/run/mercury-data-scale1000" "$HOME/logs/mercury.log"
"$HOME/run/wait-for-mercury.sh"
```

### 12.6 Run execute only

```bash
cd "$HOME/src/cqf-bench"
source .venv/bin/activate

python3 scripts/execute_synthea.py \
  --pool "$POOL_DIR" \
  --scale "$SCALE" \
  --engines bench/config/aws.mercury.local.yaml \
  --engine mercury-local \
  --out "$OUTDIR"

python3 scripts/report.py --dir "$OUTDIR" --out "$OUTDIR/report"
```

### 12.7 Push results and terminate

```bash
aws s3 cp \
  "$HOME/results/scale1000" \
  "s3://${AWS_BUCKET}/${AWS_PREFIX}/results/scale1000/" \
  --recursive \
  --region "${AWS_REGION}"
```

Then terminate from your local machine as shown above.

---

# Part 13 — Optional NVMe experiment

Use this only after the EBS-backed path is working.

## 13.1 Confirm local NVMe exists

```bash
lsblk
```

Look for an NVMe device such as `/dev/nvme1n1`.

## 13.2 Format it

```bash
sudo mkfs -t xfs /dev/nvme1n1
```

## 13.3 Mount it

```bash
sudo mkdir -p /mnt/nvme
sudo mount /dev/nvme1n1 /mnt/nvme
sudo chown ec2-user:ec2-user /mnt/nvme
```

## 13.4 Benchmark data needs no NVMe staging

What this experiment moves onto NVMe is **Mercury's data directory**, not the input
data. The reference pool is read once and streamed in at load time, so it stays where
it is in the `cqf-bench` tree:

```bash
export POOL_DIR="$HOME/src/cqf-bench/bench/pools/tiny"
export SCALE=1000
export OUTDIR="$HOME/results/scale1000-nvme"
```

## 13.5 Restore the Mercury RocksDB snapshot onto NVMe

```bash
cd /mnt/nvme
aws s3 cp "s3://${AWS_BUCKET}/${AWS_PREFIX}/rocksdb/mercury-rocksdb-scale1000.tar.gz" .
rm -rf /mnt/nvme/mercury-data-scale1000
tar -xzf mercury-rocksdb-scale1000.tar.gz
```

## 13.6 Start Mercury with NVMe-backed data dir

```bash
"$HOME/run/start-mercury.sh" "/mnt/nvme/mercury-data-scale1000" "$HOME/logs/mercury.log"
"$HOME/run/wait-for-mercury.sh"
```

## 13.7 Run execute against the NVMe-backed Mercury

Use exactly the same execute command as the EBS run — same pool, same scale, same
seed. The only variable under test is where Mercury's data directory lives:

```bash
cd "$HOME/src/cqf-bench"
source .venv/bin/activate

python3 scripts/execute_synthea.py \
  --pool "$POOL_DIR" \
  --scale "$SCALE" \
  --engines bench/config/aws.mercury.local.yaml \
  --engine mercury-local \
  --out "$OUTDIR"

python3 scripts/report.py --dir "$OUTDIR" --out "$OUTDIR/report"
```

---

# Part 14 — Suggested benchmark matrix

## EBS matrix

- `m7g.xlarge` — general
- `c7g.xlarge` — compute
- `r7g.xlarge` — memory

Use identical:

- Mercury source revision
- `cqf-bench` source revision
- reference pool, `--scale`, and `--seed`
- benchmark command

## Optional NVMe follow-up

Take the best EBS-backed family and compare:

- EBS-backed run
- NVMe-backed run

This tells you how much of Mercury’s behavior is storage-bound versus CPU/memory-bound.

---

# Part 15 — Notes

- A **macOS ARM** Mercury binary should **not** be reused directly on AWS Linux ARM.
- Build Mercury **on the EC2 instance** or on a **Linux ARM** builder.
- For reproducibility, pin:
  - Mercury source revision
  - `cqf-bench` source revision
  - EC2 instance family
  - Amazon Linux version
  - reference pool (`pool_sha256` from its `manifest.json`), plus `--scale` and `--seed`
