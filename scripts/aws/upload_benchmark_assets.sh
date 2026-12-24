#!/usr/bin/env bash
# ⚠️ Pool-flow staging. There is NO per-scale corpus generation any more.
# CQF Bench ships a Synthea reference POOL that is tiled to N patients AT LOAD TIME:
#   load.py --pool <dir> --scale N  +  execute_synthea.py  +  report.py
# The in-repo tiny pool (bench/pools/tiny) travels inside the harness tarball, so most
# runs need no pool download. Use --pool DIR only to stage a larger maintainer-built pool
# (standard/blaze) that is not in git. See docs/AWS_FORMAL_BENCHMARK_WORKFLOW.md.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: scripts/aws/upload_benchmark_assets.sh --bucket BUCKET --prefix PREFIX [options]

Packages the tracked files of this cqf-bench checkout (harness) for EC2 and uploads it to S3 so
benchmark instances can start without manual file copying. The harness tarball already
carries the in-repo tiny pool (bench/pools/tiny); larger tiers are tiled from a pool you
optionally stage with --pool.

Required:
  --bucket BUCKET              S3 bucket for benchmark assets
  --prefix PREFIX              S3 key prefix (for example cqf-bench/paper-20260709)

Pool options:
  --pool DIR                   Optional pre-built pool dir (from scripts/build_pool.py) to
                               tar + sha256 + upload as pools/<basename>.tar.gz. Repeatable.
                               Omit to upload only the harness (the tiny pool ships with it).

Harness options:
  --skip-harness               Upload staged pools only (requires at least one --pool)

General:
  --region REGION              AWS region (default: AWS_REGION / AWS_DEFAULT_REGION)
  --help                       Show this help text

Uploads:
  s3://BUCKET/PREFIX/artifacts/cqf-bench-src.tar.gz
  s3://BUCKET/PREFIX/pools/<basename>.tar.gz   (one per --pool)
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
SKIP_HARNESS="0"
POOLS=()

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
    --pool)
      POOLS+=("${2:-}")
      shift 2
      ;;
    --skip-harness)
      SKIP_HARNESS="1"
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

if [[ "${SKIP_HARNESS}" == "1" && "${#POOLS[@]}" -eq 0 ]]; then
  die "--skip-harness requires at least one --pool"
fi

require_cmd aws
require_cmd git
require_cmd tar
require_cmd mktemp

upload_harness() {
  local tarball
  local sha
  local ref
  tarball="$(mktemp "${TMPDIR:-/tmp}/cqf-bench-src.XXXXXX")"

  # Package tracked files only. Untracked and gitignored files can hold credentials
  # (.env, bench/config/local.engines.yaml) and must never reach S3. `git stash create`
  # captures uncommitted edits to tracked files without changing the working tree.
  echo "Packaging tracked files from ${REPO_ROOT} (untracked files are not uploaded)"
  ref="$(git -C "${REPO_ROOT}" stash create)"
  git -C "${REPO_ROOT}" archive --format=tar.gz --prefix=cqf-bench/ \
    -o "${tarball}" "${ref:-HEAD}"

  sha="$(sha256_file "${tarball}")"
  echo "Uploading harness bundle -> s3://${BUCKET}/${PREFIX}/artifacts/cqf-bench-src.tar.gz"
  aws s3 cp "${tarball}" "s3://${BUCKET}/${PREFIX}/artifacts/cqf-bench-src.tar.gz" --region "${REGION}"
  echo "Harness SHA256: ${sha}"
  rm -f "${tarball}"
}

upload_pool() {
  local pool_dir="$1"
  local base
  local tarball
  local sha

  [[ -d "${pool_dir}" ]] || die "pool dir not found: ${pool_dir}"
  [[ -f "${pool_dir}/manifest.json" ]] || die "not a pool dir (no manifest.json): ${pool_dir}"
  base="$(basename "${pool_dir}")"
  tarball="$(mktemp "${TMPDIR:-/tmp}/cqf-bench-pool-${base}.XXXXXX")"

  echo "Packaging pool '${base}' from ${pool_dir}"
  tar -czf "${tarball}" -C "$(dirname "$(cd "${pool_dir}" && pwd)")" "${base}"
  sha="$(sha256_file "${tarball}")"

  echo "Uploading pool '${base}' -> s3://${BUCKET}/${PREFIX}/pools/${base}.tar.gz"
  aws s3 cp "${tarball}" "s3://${BUCKET}/${PREFIX}/pools/${base}.tar.gz" --region "${REGION}"
  echo "Pool '${base}' SHA256: ${sha}"
  rm -f "${tarball}"
}

echo "Using region: ${REGION}"
echo "S3 root: s3://${BUCKET}/${PREFIX}"

if [[ "${SKIP_HARNESS}" != "1" ]]; then
  upload_harness
fi

for pool in "${POOLS[@]}"; do
  upload_pool "${pool}"
done

echo
echo "Uploads complete."
if [[ "${SKIP_HARNESS}" != "1" ]]; then
  echo "Harness: s3://${BUCKET}/${PREFIX}/artifacts/cqf-bench-src.tar.gz (carries bench/pools/tiny)"
fi
for pool in "${POOLS[@]}"; do
  echo "Pool $(basename "${pool}"): s3://${BUCKET}/${PREFIX}/pools/$(basename "${pool}").tar.gz"
done
