#!/usr/bin/env bash
# ⚠️ PENDING pool-flow update: this targets the retired parametric generate.py flow.
# The corpus is now a Synthea pool (bench/pools/) tiled at load time:
#   load.py --pool <dir> --scale N  +  execute_synthea.py  +  report.py
# This EC2 automation is being reworked + AWS-tested separately (see docs/AWS_FORMAL_BENCHMARK_WORKFLOW.md).
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: scripts/aws/upload_benchmark_assets.sh --bucket BUCKET --prefix PREFIX [options]

Packages the current cqf-bench workspace for EC2, generates one or more corpora
locally, and uploads everything to S3 so benchmark instances can start without
manual file copying.

Required:
  --bucket BUCKET              S3 bucket for benchmark assets
  --prefix PREFIX              S3 key prefix (for example cqf-bench/paper-20260709)

Corpus options:
  --scale N                    Corpus scale to generate/upload (repeatable)
  --corpus-root DIR            Local corpus cache root
                               (default: $HOME/cqf-bench-aws-corpora)
  --format FORMAT              ndjson | ndjson-gz | ndjson-zst
                               (default: ndjson-zst)
  --density N                  Conditions per patient (default: 100)
  --seed N                     Variation seed (default: 0)
  --shard-size N               Patients per shard (default: 50000)
  --population-mix L,M,H       Default 20,50,80
  --force-generate             Regenerate corpora even if manifest exists
  --skip-corpora               Upload harness only

Harness options:
  --skip-harness               Upload corpora only

General:
  --region REGION              AWS region (default: AWS_REGION / AWS_DEFAULT_REGION)
  --help                       Show this help text

Uploads:
  s3://BUCKET/PREFIX/artifacts/cqf-bench-src.tar.gz
  s3://BUCKET/PREFIX/corpora/scale-N.tar.gz
EOF
}

die() {
  echo "error: $*" >&2
  exit 1
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "missing required command: $1"
}

sha256_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | awk '{print $1}'
  else
    die "need sha256sum or shasum to compute artifact checksums"
  fi
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

BUCKET=""
PREFIX=""
REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-}}"
CORPUS_ROOT="${CQF_BENCH_AWS_CORPUS_ROOT:-${HOME}/cqf-bench-aws-corpora}"
FORMAT="ndjson-zst"
DENSITY="100"
SEED="0"
SHARD_SIZE="50000"
POPULATION_MIX="20,50,80"
FORCE_GENERATE="0"
SKIP_HARNESS="0"
SKIP_CORPORA="0"
SCALES=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --bucket)
      BUCKET="${2:-}"
      shift 2
      ;;
    --prefix)
      PREFIX="${2:-}"
      shift 2
      ;;
    --region)
      REGION="${2:-}"
      shift 2
      ;;
    --scale)
      SCALES+=("${2:-}")
      shift 2
      ;;
    --corpus-root)
      CORPUS_ROOT="${2:-}"
      shift 2
      ;;
    --format)
      FORMAT="${2:-}"
      shift 2
      ;;
    --density)
      DENSITY="${2:-}"
      shift 2
      ;;
    --seed)
      SEED="${2:-}"
      shift 2
      ;;
    --shard-size)
      SHARD_SIZE="${2:-}"
      shift 2
      ;;
    --population-mix)
      POPULATION_MIX="${2:-}"
      shift 2
      ;;
    --force-generate)
      FORCE_GENERATE="1"
      shift
      ;;
    --skip-harness)
      SKIP_HARNESS="1"
      shift
      ;;
    --skip-corpora)
      SKIP_CORPORA="1"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      die "unknown argument: $1"
      ;;
  esac
done

[[ -n "${BUCKET}" ]] || die "--bucket is required"
[[ -n "${PREFIX}" ]] || die "--prefix is required"
[[ -n "${REGION}" ]] || die "--region is required (or set AWS_REGION)"

if [[ "${SKIP_CORPORA}" != "1" && "${#SCALES[@]}" -eq 0 ]]; then
  die "at least one --scale is required unless --skip-corpora is set"
fi

require_cmd aws
require_cmd tar
require_cmd python3
require_cmd mktemp

ensure_python_env() {
  if [[ ! -x "${REPO_ROOT}/.venv/bin/python" ]]; then
    echo "Bootstrapping Python environment in ${REPO_ROOT}/.venv"
    (
      cd "${REPO_ROOT}"
      ./scripts/bootstrap_python_env.sh
    )
  fi
}

upload_harness() {
  local tarball
  local sha
  tarball="$(mktemp -t cqf-bench-src)"

  echo "Packaging cqf-bench workspace from ${REPO_ROOT}"
  tar \
    --exclude='.git' \
    --exclude='.venv' \
    --exclude='corpus' \
    --exclude='results' \
    --exclude='__pycache__' \
    --exclude='.DS_Store' \
    --exclude='docs-site/node_modules' \
    -czf "${tarball}" \
    -C "$(dirname "${REPO_ROOT}")" \
    "$(basename "${REPO_ROOT}")"

  sha="$(sha256_file "${tarball}")"
  echo "Uploading harness bundle -> s3://${BUCKET}/${PREFIX}/artifacts/cqf-bench-src.tar.gz"
  aws s3 cp "${tarball}" "s3://${BUCKET}/${PREFIX}/artifacts/cqf-bench-src.tar.gz" --region "${REGION}"
  echo "Harness SHA256: ${sha}"
  rm -f "${tarball}"
}

upload_corpus() {
  local scale="$1"
  local out_dir="${CORPUS_ROOT}/scale-${scale}"
  local tarball
  local sha

  mkdir -p "${CORPUS_ROOT}"

  if [[ "${FORCE_GENERATE}" == "1" || ! -f "${out_dir}/manifest.json" ]]; then
    echo "Generating corpus scale=${scale} -> ${out_dir}"
    rm -rf "${out_dir}"
    (
      cd "${REPO_ROOT}"
      "${REPO_ROOT}/.venv/bin/python" scripts/generate.py \
        --out "${out_dir}" \
        --scale "${scale}" \
        --density "${DENSITY}" \
        --seed "${SEED}" \
        --shard-size "${SHARD_SIZE}" \
        --population-mix "${POPULATION_MIX}" \
        --format "${FORMAT}"
    )
  else
    echo "Reusing existing corpus ${out_dir}"
  fi

  tarball="$(mktemp -t "cqf-bench-scale-${scale}")"
  tar -czf "${tarball}" -C "${CORPUS_ROOT}" "scale-${scale}"
  sha="$(sha256_file "${tarball}")"

  echo "Uploading corpus scale=${scale} -> s3://${BUCKET}/${PREFIX}/corpora/scale-${scale}.tar.gz"
  aws s3 cp "${tarball}" "s3://${BUCKET}/${PREFIX}/corpora/scale-${scale}.tar.gz" --region "${REGION}"
  echo "Corpus scale=${scale} SHA256: ${sha}"
  rm -f "${tarball}"
}

echo "Using region: ${REGION}"
echo "S3 root: s3://${BUCKET}/${PREFIX}"

if [[ "${SKIP_HARNESS}" != "1" ]]; then
  upload_harness
fi

if [[ "${SKIP_CORPORA}" != "1" ]]; then
  ensure_python_env
  for scale in "${SCALES[@]}"; do
    upload_corpus "${scale}"
  done
fi

echo
echo "Uploads complete."
echo "Harness: s3://${BUCKET}/${PREFIX}/artifacts/cqf-bench-src.tar.gz"
if [[ "${SKIP_CORPORA}" != "1" ]]; then
  for scale in "${SCALES[@]}"; do
    echo "Corpus scale ${scale}: s3://${BUCKET}/${PREFIX}/corpora/scale-${scale}.tar.gz"
  done
fi
