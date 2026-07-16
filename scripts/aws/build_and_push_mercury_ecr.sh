#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: scripts/aws/build_and_push_mercury_ecr.sh --region REGION --tag TAG [options]

Builds the Mercury CQF Bench image as a multi-arch manifest with Docker buildx
and pushes it to AWS ECR. This is the recommended path from Apple Silicon
because local `docker build` would otherwise produce an arm64-only image.

Required:
  --region REGION              AWS region for ECR
  --tag TAG                    Image tag, for example paper-20260709

Optional:
  --repository NAME            ECR repository name
                               (default: mercury-cqf-bench)
  --account-id ID              AWS account id; auto-detected via STS if omitted
  --mercury-root DIR           Mercury repo root
                               (default: /Users/angelo/mercury-r)
  --platforms LIST             buildx platform list
                               (default: linux/amd64,linux/arm64)
  --builder NAME               buildx builder name
                               (default: mercury-cqf-bench-builder)
  --skip-repo-create           Do not create ECR repo(s) if missing
  --help                       Show this help text

Examples:
  scripts/aws/build_and_push_mercury_ecr.sh \
    --region us-east-1 \
    --tag paper-20260709

  scripts/aws/build_and_push_mercury_ecr.sh \
    --region us-east-1 \
    --repository mercury-cqf-bench \
    --tag paper-20260709
EOF
}

die() {
  echo "error: $*" >&2
  exit 1
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "missing required command: $1"
}

REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-}}"
TAG=""
REPOSITORY="mercury-cqf-bench"
ACCOUNT_ID=""
MERCURY_ROOT="/Users/angelo/mercury-r"
PLATFORMS="linux/amd64,linux/arm64"
BUILDER_NAME="mercury-cqf-bench-builder"
SKIP_REPO_CREATE="0"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --region)
      REGION="${2:-}"
      shift 2
      ;;
    --tag)
      TAG="${2:-}"
      shift 2
      ;;
    --repository)
      REPOSITORY="${2:-}"
      shift 2
      ;;
    --account-id)
      ACCOUNT_ID="${2:-}"
      shift 2
      ;;
    --mercury-root)
      MERCURY_ROOT="${2:-}"
      shift 2
      ;;
    --platforms)
      PLATFORMS="${2:-}"
      shift 2
      ;;
    --builder)
      BUILDER_NAME="${2:-}"
      shift 2
      ;;
    --skip-repo-create)
      SKIP_REPO_CREATE="1"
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

[[ -n "${REGION}" ]] || die "--region is required (or set AWS_REGION)"
[[ -n "${TAG}" ]] || die "--tag is required"
[[ -d "${MERCURY_ROOT}" ]] || die "mercury root not found: ${MERCURY_ROOT}"

require_cmd aws
require_cmd docker
require_cmd bash

if [[ -z "${ACCOUNT_ID}" ]]; then
  echo "Detecting AWS account id via STS"
  ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text --region "${REGION}")"
fi

[[ -n "${ACCOUNT_ID}" && "${ACCOUNT_ID}" != "None" ]] || die "could not determine AWS account id"

REGISTRY="${ACCOUNT_ID}.dkr.ecr.${REGION}.amazonaws.com"
IMAGE_REF="${REGISTRY}/${REPOSITORY}:${TAG}"

ensure_repo() {
  local repo_name="$1"
  if [[ -z "${repo_name}" ]]; then
    return 0
  fi
  if aws ecr describe-repositories --repository-names "${repo_name}" --region "${REGION}" >/dev/null 2>&1; then
    echo "ECR repository exists: ${repo_name}"
    return 0
  fi
  if [[ "${SKIP_REPO_CREATE}" == "1" ]]; then
    die "ECR repository missing and --skip-repo-create was set: ${repo_name}"
  fi
  echo "Creating ECR repository: ${repo_name}"
  aws ecr create-repository --repository-name "${repo_name}" --region "${REGION}" >/dev/null
}

ensure_builder() {
  if docker buildx inspect "${BUILDER_NAME}" >/dev/null 2>&1; then
    echo "Using existing buildx builder: ${BUILDER_NAME}"
    docker buildx use "${BUILDER_NAME}"
  else
    echo "Creating buildx builder: ${BUILDER_NAME}"
    docker buildx create --use --name "${BUILDER_NAME}"
  fi
  docker buildx inspect --bootstrap >/dev/null
}

login_ecr() {
  echo "Logging into ECR registry ${REGISTRY}"
  aws ecr get-login-password --region "${REGION}" \
    | docker login --username AWS --password-stdin "${REGISTRY}"
}

build_and_push() {
  echo "Building and pushing Mercury image"
  echo "  Mercury root: ${MERCURY_ROOT}"
  echo "  Image ref:    ${IMAGE_REF}"
  echo "  Platforms:    ${PLATFORMS}"

  (
    cd "${MERCURY_ROOT}"
    PUSH=1 PLATFORMS="${PLATFORMS}" ./scripts/build_cqf_bench_multiarch.sh "${IMAGE_REF}"
  )
}

inspect_image() {
  echo
  echo "Published image:"
  echo "  ${IMAGE_REF}"
  docker buildx imagetools inspect "${IMAGE_REF}"
}

ensure_repo "${REPOSITORY}"
ensure_builder
login_ecr
build_and_push
inspect_image

echo
echo "Use this Mercury image in CQF Bench:"
echo "  ${IMAGE_REF}"
