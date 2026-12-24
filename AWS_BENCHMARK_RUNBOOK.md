# AWS Benchmark Runbook

This runbook is for running the `TPCQF` benchmark on AWS with:

- **Mercury first**
- **CQF Ruler second**
- **One engine at a time**
- **One EC2 per hardware shape**

## Test Matrix

### Mercury
- `20`
- `100`
- `500`
- `1000`
- `10000`
- `100000`

### CQF Ruler
- `20`
- `100`
- `500`

## Preflight

Before launching EC2, make sure you have:

- An S3 bucket for benchmark artifacts
- An EC2 IAM role with:
  - `s3:PutObject`
  - `ecr:GetAuthorizationToken`
  - `ecr:BatchGetImage`
  - `ecr:GetDownloadUrlForLayer`
  - `ecr:BatchCheckLayerAvailability`
- A Mercury image in ECR:
  - `YOUR_ACCOUNT_ID.dkr.ecr.us-east-1.amazonaws.com/mercury-cqf-bench:latest`
- A Mercury image built for:
  - `linux/amd64` if the EC2 is x86_64
  - or multi-arch (`linux/amd64,linux/arm64`)

## 1. Launch EC2

For each instance type you want to test:

- Launch **Amazon Linux 2023**
- Use **On-Demand**
- Attach the IAM role
- Allow SSH from your IP
- Set **Shutdown behavior** to **Terminate**
- SSH in as `ec2-user`

Then set a hard limit first, so a forgotten or hung instance cannot keep billing. This
terminates it after 12 hours; change the minutes if you need longer:

```bash
sudo shutdown -h +720
```

A reboot clears this limit, so set it again if the instance restarts.

## 2. Install Host Dependencies

```bash
sudo dnf upgrade -y
sudo dnf install -y git tar gzip which python3.11 python3.11-pip docker

sudo systemctl enable --now docker
sudo usermod -aG docker ec2-user
newgrp docker
```

Verify:

```bash
aws --version
curl --version
git --version
python3.11 --version
docker --version
docker ps
aws sts get-caller-identity
```

If `aws sts get-caller-identity` fails, stop and fix the IAM role before continuing.

## 3. Clone and Bootstrap `cqf-bench`

```bash
cd ~
git clone https://github.com/carreraGroup/cqf-bench.git
cd cqf-bench
./scripts/bootstrap_python_env.sh --recreate
source .venv/bin/activate
cp bench/config/engines.example.yaml bench/config/local.engines.yaml
```

## 4. Configure for Mercury First

Edit:

```bash
bench/config/local.engines.yaml
```

Set:

- `mercury-local` enabled
- `hapi-cqf-ruler-local` disabled
- Mercury `base_url: http://127.0.0.1:8080`
- `docker.enabled: true`

Only one engine should be enabled at a time.

## 5. Start Mercury

Login to ECR:

```bash
aws ecr get-login-password --region us-east-1 \
  | docker login --username AWS --password-stdin YOUR_ACCOUNT_ID.dkr.ecr.us-east-1.amazonaws.com
```

Pull and run:

```bash
docker pull YOUR_ACCOUNT_ID.dkr.ecr.us-east-1.amazonaws.com/mercury-cqf-bench:latest

docker rm -f mercury-cqf-bench 2>/dev/null || true
docker run -d \
  --name mercury-cqf-bench \
  -e MERCURY_PACKS=interoperability \
  -e MERCURY_INTEROPERABILITY_PACK_ENABLED=true \
  -e MALLOC_ARENA_MAX=2 \
  -e MERCURY_ROCKS_DISABLE_WAL=true \
  -p 8080:8080 \
  --cpus 4 \
  --memory 8g \
  --cpuset-cpus 0-3 \
  YOUR_ACCOUNT_ID.dkr.ecr.us-east-1.amazonaws.com/mercury-cqf-bench:latest
```

Wait for health:

```bash
for i in $(seq 1 60); do
  code=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8080/cqf/metadata || true)
  echo "Mercury try $i -> HTTP $code"
  [ "$code" = "200" ] && break
  sleep 2
done
```

If Mercury fails to start, inspect:

```bash
docker ps -a
docker logs mercury-cqf-bench
```

## 6. Run Mercury Scales

Set variables:

```bash
export INSTANCE_TYPE="YOUR_INSTANCE_TYPE"
export BUCKET="YOUR_BUCKET_NAME"
export DATE_UTC="$(date -u +%Y%m%d)"
export PREFIX="s3://$BUCKET/tpcqf/$DATE_UTC/mercury/$INSTANCE_TYPE"
```

Run:

```bash
for SCALE in 20 100 500 1000 10000 100000; do
  CORPUS="corpus/runbook_mercury_s${SCALE}"
  OUTDIR="results/mercury_${SCALE}_$(date -u +%H%M%S)"
  mkdir -p "$OUTDIR"

  # Tile the shipped pool to SCALE patients and stream it in (no generate step).
  # For large scales use a bigger pool: --pool standard (fetched via the registry).
  python scripts/load.py \
    --pool bench/pools/tiny \
    --scale "$SCALE" \
    --engines bench/config/local.engines.yaml \
    --engine mercury-local

  python scripts/execute_synthea.py \
    --pool bench/pools/tiny \
    --scale "$SCALE" \
    --engines bench/config/local.engines.yaml \
    --engine mercury-local \
    --out "$OUTDIR" || true

  python scripts/report.py --dir "$OUTDIR" --out "$OUTDIR/report"

  tar -czf "/tmp/mercury_s${SCALE}.tar.gz" -C "$(dirname "$OUTDIR")" "$(basename "$OUTDIR")"
  aws s3 cp "/tmp/mercury_s${SCALE}.tar.gz" "$PREFIX/mercury_s${SCALE}.tar.gz"
done
```

Save logs:

```bash
docker logs mercury-cqf-bench > /tmp/mercury.log 2>&1 || true
sudo dmesg -T | tail -n 300 > /tmp/mercury-dmesg.txt || true
tar -czf /tmp/mercury-engine-logs.tar.gz /tmp/mercury.log /tmp/mercury-dmesg.txt
aws s3 cp /tmp/mercury-engine-logs.tar.gz "$PREFIX/mercury-engine-logs.tar.gz"
```

Remove Mercury:

```bash
docker rm -f mercury-cqf-bench
```

## 7. Reconfigure for CQF Ruler

Edit `bench/config/local.engines.yaml`:

- `hapi-cqf-ruler-local` enabled
- `mercury-local` disabled
- `base_url: http://127.0.0.1:8081`
- `docker.enabled: true`

## 8. Start CQF Ruler

```bash
docker pull alphora/cqf-ruler:latest

docker rm -f hapi-cqf-ruler 2>/dev/null || true
docker volume rm cqf-bench-hapi-data 2>/dev/null || true   # start empty
docker run -d \
  --name hapi-cqf-ruler \
  -p 8081:8080 \
  --cpus 4 \
  --memory 8g \
  --cpuset-cpus 0-3 \
  --user root \
  -v cqf-bench-hapi-data:/data \
  -e spring.datasource.url=jdbc:h2:file:/data/h2/cqf-ruler \
  -e hapi.fhir.cql_enabled=true \
  alphora/cqf-ruler:latest
```

Wait for health:

```bash
for i in $(seq 1 60); do
  code=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8081/fhir/metadata || true)
  echo "CQF Ruler try $i -> HTTP $code"
  [ "$code" = "200" ] && break
  sleep 2
done
```

## 9. Run CQF Ruler Scales

Set prefix:

```bash
export PREFIX="s3://$BUCKET/tpcqf/$DATE_UTC/cqf-ruler/$INSTANCE_TYPE"
```

Run:

```bash
for SCALE in 20 100 500; do
  CORPUS="corpus/runbook_ruler_s${SCALE}"
  OUTDIR="results/ruler_${SCALE}_$(date -u +%H%M%S)"
  mkdir -p "$OUTDIR"

  python scripts/load.py \
    --pool bench/pools/tiny \
    --scale "$SCALE" \
    --engines bench/config/local.engines.yaml \
    --engine hapi-cqf-ruler-local

  python scripts/execute_synthea.py \
    --pool bench/pools/tiny \
    --scale "$SCALE" \
    --engines bench/config/local.engines.yaml \
    --engine hapi-cqf-ruler-local \
    --out "$OUTDIR" || true

  python scripts/report.py --dir "$OUTDIR" --out "$OUTDIR/report"

  tar -czf "/tmp/ruler_s${SCALE}.tar.gz" -C "$(dirname "$OUTDIR")" "$(basename "$OUTDIR")"
  aws s3 cp "/tmp/ruler_s${SCALE}.tar.gz" "$PREFIX/ruler_s${SCALE}.tar.gz"
done
```

Save logs:

```bash
docker logs hapi-cqf-ruler > /tmp/ruler.log 2>&1 || true
sudo dmesg -T | tail -n 300 > /tmp/ruler-dmesg.txt || true
tar -czf /tmp/ruler-engine-logs.tar.gz /tmp/ruler.log /tmp/ruler-dmesg.txt
aws s3 cp /tmp/ruler-engine-logs.tar.gz "$PREFIX/ruler-engine-logs.tar.gz"
```

Remove CQF Ruler:

```bash
docker rm -f hapi-cqf-ruler
```

## 10. Finish

- Terminate the EC2
- Launch the next instance type
- Repeat from step 1

## Rules to Keep It Fair

- Run **one engine at a time**
- Run **Mercury first**
- Use the **same CPU and memory limits** for both engines on the same EC2 shape
- Upload artifacts after each scale
- If CQF Ruler is unstable before `500`, stop and record it
