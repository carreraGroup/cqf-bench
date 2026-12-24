#!/usr/bin/env bash
# ⚠️ Pool-flow runner. There is NO per-scale corpus download. A single Synthea reference
# POOL is resolved ONCE, then tiled to N patients AT LOAD TIME for every scale:
#   load.py --pool <dir> --scale N  +  execute_synthea.py --pool <dir> --scale N  +  report.py
# The pool is the in-harness bench/pools/tiny by default, a registry tier (--pool-tier),
# or a staged S3 tarball (--pool-s3). See docs/AWS_FORMAL_BENCHMARK_WORKFLOW.md.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: scripts/aws/ec2_benchmark_runner.sh [options]

Runs on an EC2 instance. Installs host dependencies, resolves a Synthea pool once,
starts one benchmark engine, tiles the pool to each scale at load time, executes the
CQF Bench query set, renders a report, uploads artifacts back to S3, and exits.

Required:
  --bucket BUCKET              S3 bucket with uploaded harness (+ optional pool) artifacts
  --prefix PREFIX              S3 key prefix used by upload_benchmark_assets.sh
  --region REGION              AWS region
  --run-id ID                  Logical run id (used in S3 result paths)
  --engine ENGINE              mercury | hapi-cqf-ruler
  --scales CSV                 Comma-separated patient scales, e.g. 100,1000

Engine images:
  --mercury-image IMAGE        Required when --engine mercury
  --ruler-image IMAGE          Optional for hapi-cqf-ruler
                               (default: alphora/cqf-ruler:latest)

Pool selection (resolved once, tiled per scale):
  --pool-tier NAME             Registry tier resolved on-instance via fetch_pool.py
                               (downloads + sha256-verifies + caches). e.g. standard | blaze
  --pool-s3 KEY               S3 key (relative to PREFIX) of a staged pool tarball to
                               download + extract, e.g. pools/standard.tar.gz
                               (default when neither is given: in-harness bench/pools/tiny)

Benchmark behavior:
  --repetitions N              Fresh load+execute repetitions per scale (default: 1)
  --mode MODE                  execute_synthea mode: per-patient | measure (default: per-patient)
  --max-patients N             Optional execute_synthea --max-patients
  --load-timeout SECONDS       load.py timeout (default: 300)
  --execute-timeout SECONDS    execute_synthea.py timeout (default: 120)

Host / staging:
  --stage-root DIR             Local working root (default: /benchmark)
  --stage-device DEVICE        Optional block device to format/mount at stage root
  --keep-stage                 Keep local artifacts after S3 upload

Docker:
  --docker-cpus N              Optional docker --cpus value
  --docker-memory SIZE         Optional docker --memory value (e.g. 16g)

Uploads results under:
  s3://BUCKET/PREFIX/results/RUN_ID/

Note: --scale and --seed are matched automatically between load.py and execute_synthea.py
so the tiling (and its frozen answer key) is identical across the load and the run.
EOF
}

die() {
  echo "error: $*" >&2
  exit 1
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "missing required command: $1"
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

BUCKET=""
PREFIX=""
REGION=""
RUN_ID=""
ENGINE=""
SCALES_CSV=""
MERCURY_IMAGE=""
RULER_IMAGE="alphora/cqf-ruler:latest"
REPETITIONS="1"
MODE="per-patient"
MAX_PATIENTS=""
LOAD_TIMEOUT="300"
EXECUTE_TIMEOUT="120"
POOL_TIER=""
POOL_S3=""
STAGE_ROOT="/benchmark"
STAGE_DEVICE=""
KEEP_STAGE="0"
DOCKER_CPUS=""
DOCKER_MEMORY=""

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
    --run-id)
      RUN_ID="${2:-}"
      shift 2
      ;;
    --engine)
      ENGINE="${2:-}"
      shift 2
      ;;
    --scales)
      SCALES_CSV="${2:-}"
      shift 2
      ;;
    --mercury-image)
      MERCURY_IMAGE="${2:-}"
      shift 2
      ;;
    --ruler-image)
      RULER_IMAGE="${2:-}"
      shift 2
      ;;
    --repetitions)
      REPETITIONS="${2:-}"
      shift 2
      ;;
    --mode)
      MODE="${2:-}"
      shift 2
      ;;
    --pool-tier)
      POOL_TIER="${2:-}"
      shift 2
      ;;
    --pool-s3)
      POOL_S3="${2:-}"
      shift 2
      ;;
    --max-patients)
      MAX_PATIENTS="${2:-}"
      shift 2
      ;;
    --load-timeout)
      LOAD_TIMEOUT="${2:-}"
      shift 2
      ;;
    --execute-timeout)
      EXECUTE_TIMEOUT="${2:-}"
      shift 2
      ;;
    --stage-root)
      STAGE_ROOT="${2:-}"
      shift 2
      ;;
    --stage-device)
      STAGE_DEVICE="${2:-}"
      shift 2
      ;;
    --keep-stage)
      KEEP_STAGE="1"
      shift
      ;;
    --docker-cpus)
      DOCKER_CPUS="${2:-}"
      shift 2
      ;;
    --docker-memory)
      DOCKER_MEMORY="${2:-}"
      shift 2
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
[[ -n "${REGION}" ]] || die "--region is required"
[[ -n "${RUN_ID}" ]] || die "--run-id is required"
[[ -n "${ENGINE}" ]] || die "--engine is required"
[[ -n "${SCALES_CSV}" ]] || die "--scales is required"
[[ "${ENGINE}" == "mercury" || "${ENGINE}" == "hapi-cqf-ruler" ]] || die "--engine must be mercury or hapi-cqf-ruler"
[[ "${MODE}" == "per-patient" || "${MODE}" == "measure" ]] || die "--mode must be per-patient or measure"
if [[ "${ENGINE}" == "mercury" && -z "${MERCURY_IMAGE}" ]]; then
  die "--mercury-image is required when --engine mercury"
fi
if [[ -n "${POOL_TIER}" && -n "${POOL_S3}" ]]; then
  die "--pool-tier and --pool-s3 are mutually exclusive"
fi

LOG_ROOT="/var/log/cqf-bench"
mkdir -p "${LOG_ROOT}"
MASTER_LOG="${LOG_ROOT}/${RUN_ID}.log"
exec > >(tee -a "${MASTER_LOG}") 2>&1

SCALES=()
IFS=',' read -r -a SCALES <<< "${SCALES_CSV}"
[[ "${#SCALES[@]}" -gt 0 ]] || die "no scales parsed from --scales"

RESULTS_ROOT="${STAGE_ROOT}/results/${RUN_ID}"
POOL_STAGE_ROOT="${STAGE_ROOT}/pools"
DATA_ROOT="${STAGE_ROOT}/data"
WORK_ROOT="${STAGE_ROOT}/work"
ENGINE_YAML="${WORK_ROOT}/aws.engine.yaml"
POOL_DIR=""
POOL_SEED="0"

TOKEN=""
INSTANCE_ID=""
INSTANCE_TYPE=""
AMI_ID=""
AVAILABILITY_ZONE=""
ENGINE_IMAGE_DIGEST=""

cleanup() {
  set +e
  stop_engine >/dev/null 2>&1 || true
  if [[ -d "${RESULTS_ROOT}" ]]; then
    aws s3 cp "${MASTER_LOG}" "s3://${BUCKET}/${PREFIX}/results/${RUN_ID}/logs/runner.log" --region "${REGION}" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

imds_token() {
  curl -fsS -X PUT "http://169.254.169.254/latest/api/token" \
    -H "X-aws-ec2-metadata-token-ttl-seconds: 21600" || true
}

imds_get() {
  local path="$1"
  if [[ -z "${TOKEN}" ]]; then
    return 1
  fi
  curl -fsS -H "X-aws-ec2-metadata-token: ${TOKEN}" "http://169.254.169.254/latest/meta-data/${path}"
}

install_host_deps() {
  echo "Installing host dependencies"
  # Amazon Linux 2023: python3 is 3.9, below this project's floor, and the preinstalled
  # curl-minimal provides curl and conflicts with the full package.
  dnf install -y awscli docker jq python3.11 python3.11-pip tar gzip xfsprogs
  command -v curl >/dev/null 2>&1 || dnf install -y curl-minimal
  systemctl enable --now docker
}

prepare_stage_root() {
  if [[ -n "${STAGE_DEVICE}" ]]; then
    echo "Formatting and mounting ${STAGE_DEVICE} at ${STAGE_ROOT}"
    mkdir -p "${STAGE_ROOT}"
    mkfs -t xfs -f "${STAGE_DEVICE}"
    mount "${STAGE_DEVICE}" "${STAGE_ROOT}"
  fi

  mkdir -p "${STAGE_ROOT}" "${POOL_STAGE_ROOT}" "${DATA_ROOT}" "${WORK_ROOT}" "${RESULTS_ROOT}"
}

bootstrap_python_env() {
  if [[ ! -x "${REPO_ROOT}/.venv/bin/python" ]]; then
    echo "Bootstrapping Python environment in ${REPO_ROOT}"
    (
      cd "${REPO_ROOT}"
      ./scripts/bootstrap_python_env.sh
    )
  fi
}

write_engine_yaml() {
  mkdir -p "$(dirname "${ENGINE_YAML}")"
  if [[ "${ENGINE}" == "mercury" ]]; then
    cat > "${ENGINE_YAML}" <<'EOF'
engines:
- name: mercury-local
  adapter: mercury-cqf
  base_url: http://127.0.0.1:8080
  cqf_base_path: /cqf
  data_base_path: /api
  fhir_base_path: /fhir
  headers: {}
EOF
  else
    cat > "${ENGINE_YAML}" <<'EOF'
engines:
- name: hapi-cqf-ruler-local
  adapter: hapi-cqf-ruler
  base_url: http://127.0.0.1:8081
  cqf_base_path: /fhir
  data_base_path: /fhir
  fhir_base_path: /fhir
  headers: {}
EOF
  fi
}

ecr_login_if_needed() {
  local image_ref="$1"
  local registry="${image_ref%%/*}"
  local registry_region=""

  if [[ "${registry}" =~ ^[0-9]+\.dkr\.ecr\.([a-z0-9-]+)\.amazonaws\.com$ ]]; then
    registry_region="${BASH_REMATCH[1]}"
    echo "Logging into ECR registry ${registry} (${registry_region})"
    aws ecr get-login-password --region "${registry_region}" \
      | docker login --username AWS --password-stdin "${registry}"
  fi
}

docker_common_args() {
  if [[ -n "${DOCKER_CPUS}" ]]; then
    printf '%s\n' "--cpus" "${DOCKER_CPUS}"
  fi
  if [[ -n "${DOCKER_MEMORY}" ]]; then
    printf '%s\n' "--memory" "${DOCKER_MEMORY}"
  fi
}

stop_engine() {
  if [[ "${ENGINE}" == "mercury" ]]; then
    docker rm -f mercury-cqf-bench >/dev/null 2>&1 || true
  else
    docker rm -f hapi-cqf-ruler >/dev/null 2>&1 || true
  fi
}

wait_for_http() {
  local url="$1"
  local label="$2"
  local attempts="${3:-120}"
  local sleep_seconds="${4:-2}"
  local code=""
  local i=""

  for ((i = 1; i <= attempts; i++)); do
    code="$(curl -s -o /dev/null -w "%{http_code}" "${url}" || true)"
    echo "${label} health try ${i}/${attempts}: HTTP ${code}"
    if [[ "${code}" == "200" ]]; then
      return 0
    fi
    sleep "${sleep_seconds}"
  done
  return 1
}

start_engine() {
  local data_dir="$1"
  local docker_args=()

  mapfile -t docker_args < <(docker_common_args)
  stop_engine

  if [[ "${ENGINE}" == "mercury" ]]; then
    mkdir -p "${data_dir}"
    docker run -d \
      --name mercury-cqf-bench \
      -p 8080:8080 \
      "${docker_args[@]}" \
      -v "${data_dir}:/var/lib/mercury/rocks" \
      -e MERCURY_PACKS=interoperability \
      -e MERCURY_INTEROPERABILITY_PACK_ENABLED=true \
      -e MALLOC_ARENA_MAX=2 \
      -e MERCURY_ROCKS_DISABLE_WAL=true \
      -e MERCURY_ROCKS_PATH=/var/lib/mercury/rocks \
      -e CQF_BASE_PATH=/cqf \
      -e API_BASE_PATH=/api \
      -e FHIR_BASE_PATH=/fhir \
      "${MERCURY_IMAGE}"
    wait_for_http "http://127.0.0.1:8080/cqf/metadata" "Mercury"
  else
    # On disk like Mercury: the image's default database is in memory.
    mkdir -p "${data_dir}"
    docker run -d \
      --name hapi-cqf-ruler \
      -p 8081:8080 \
      "${docker_args[@]}" \
      --user root \
      -v "${data_dir}:/data" \
      -e spring.datasource.url=jdbc:h2:file:/data/h2/cqf-ruler \
      -e hapi.fhir.cql_enabled=true \
      "${RULER_IMAGE}"
    wait_for_http "http://127.0.0.1:8081/fhir/metadata" "CQF Ruler" 180 2
  fi
}

prepare_engine_image() {
  if [[ "${ENGINE}" == "mercury" ]]; then
    ecr_login_if_needed "${MERCURY_IMAGE}"
    docker pull "${MERCURY_IMAGE}"
  else
    docker pull "${RULER_IMAGE}"
  fi
  ENGINE_IMAGE_DIGEST="$(docker image inspect "$(engine_image)" --format '{{join .RepoDigests ","}}' 2>/dev/null || true)"
}

resolve_pool() {
  # Resolves POOL_DIR ONCE (not per scale): a registry tier, a staged S3 tarball, or the
  # in-harness tiny pool. Every scale tiles this same frozen pool + answer key.
  if [[ -n "${POOL_TIER}" ]]; then
    echo "Resolving pool tier '${POOL_TIER}' via fetch_pool.py"
    POOL_DIR="$(
      cd "${REPO_ROOT}"
      ./.venv/bin/python scripts/fetch_pool.py --tier "${POOL_TIER}"
    )"
  elif [[ -n "${POOL_S3}" ]]; then
    local base tarball
    base="$(basename "${POOL_S3}")"
    tarball="${POOL_STAGE_ROOT}/${base}"
    echo "Downloading staged pool s3://${BUCKET}/${PREFIX}/${POOL_S3}"
    aws s3 cp "s3://${BUCKET}/${PREFIX}/${POOL_S3}" "${tarball}" --region "${REGION}"
    tar -xzf "${tarball}" -C "${POOL_STAGE_ROOT}"
    # The tarball contains a single top-level pool dir; locate the one with a manifest.
    POOL_DIR="$(find "${POOL_STAGE_ROOT}" -maxdepth 2 -name manifest.json -print -quit)"
    [[ -n "${POOL_DIR}" ]] || die "no manifest.json found after extracting ${base}"
    POOL_DIR="$(dirname "${POOL_DIR}")"
  else
    echo "Using in-harness pool bench/pools/tiny"
    POOL_DIR="${REPO_ROOT}/bench/pools/tiny"
  fi

  [[ -f "${POOL_DIR}/manifest.json" ]] || die "resolved pool has no manifest.json: ${POOL_DIR}"
  echo "Pool resolved: ${POOL_DIR}"
}

engine_name() {
  if [[ "${ENGINE}" == "mercury" ]]; then
    echo "mercury-local"
  else
    echo "hapi-cqf-ruler-local"
  fi
}

engine_image() {
  if [[ "${ENGINE}" == "mercury" ]]; then
    echo "${MERCURY_IMAGE}"
  else
    echo "${RULER_IMAGE}"
  fi
}

capture_instance_metadata() {
  TOKEN="$(imds_token)"
  INSTANCE_ID="$(imds_get instance-id || true)"
  INSTANCE_TYPE="$(imds_get instance-type || true)"
  AMI_ID="$(imds_get ami-id || true)"
  AVAILABILITY_ZONE="$(imds_get placement/availability-zone || true)"
}

write_metadata() {
  local metadata_file="$1"
  local scale="$2"
  local repetition="$3"
  local status="$4"
  local load_seconds="$5"
  local execute_seconds="$6"
  local report_seconds="$7"
  local pool_dir="$8"
  local image_digest="$9"

  jq -n \
    --arg run_id "${RUN_ID}" \
    --arg engine "${ENGINE}" \
    --arg engine_name "$(engine_name)" \
    --arg image "$(engine_image)" \
    --arg image_digest "${image_digest}" \
    --arg region "${REGION}" \
    --arg instance_id "${INSTANCE_ID}" \
    --arg instance_type "${INSTANCE_TYPE}" \
    --arg ami_id "${AMI_ID}" \
    --arg availability_zone "${AVAILABILITY_ZONE}" \
    --arg stage_root "${STAGE_ROOT}" \
    --arg pool_dir "${pool_dir}" \
    --arg mode "${MODE}" \
    --argjson seed "${POOL_SEED}" \
    --argjson scale "${scale}" \
    --argjson repetition "${repetition}" \
    --argjson load_seconds "${load_seconds}" \
    --argjson execute_seconds "${execute_seconds}" \
    --argjson report_seconds "${report_seconds}" \
    --arg status "${status}" \
    '{
      run_id: $run_id,
      engine: $engine,
      engine_name: $engine_name,
      image: $image,
      image_digest: $image_digest,
      region: $region,
      instance_id: $instance_id,
      instance_type: $instance_type,
      ami_id: $ami_id,
      availability_zone: $availability_zone,
      stage_root: $stage_root,
      pool_dir: $pool_dir,
      mode: $mode,
      seed: $seed,
      scale: $scale,
      repetition: $repetition,
      status: $status,
      timings: {
        load_seconds: $load_seconds,
        execute_seconds: $execute_seconds,
        report_seconds: $report_seconds
      }
    }' > "${metadata_file}"
}

run_one_repetition() {
  local scale="$1"
  local repetition="$2"
  local rep_root="${RESULTS_ROOT}/scale-${scale}/repetition-${repetition}"
  local rep_results="${rep_root}/results"
  local rep_report="${rep_root}/report"
  local data_dir="${DATA_ROOT}/${ENGINE}-scale-${scale}-rep-${repetition}"
  local load_log="${rep_root}/load.log"
  local execute_log="${rep_root}/execute.log"
  local report_log="${rep_root}/report.log"
  local metadata_file="${rep_root}/metadata.json"
  local status="success"
  local load_rc="0"
  local execute_rc="0"
  local report_rc="0"
  local load_seconds="0"
  local execute_seconds="0"
  local report_seconds="0"
  local start_ts=""
  local upload_prefix="s3://${BUCKET}/${PREFIX}/results/${RUN_ID}/scale-${scale}/repetition-${repetition}"

  rm -rf "${rep_root}" "${data_dir}"
  mkdir -p "${rep_results}" "${rep_report}"

  echo
  echo "=== scale=${scale} repetition=${repetition} ==="
  start_engine "${data_dir}"

  start_ts="$(date +%s)"
  set +e
  (
    cd "${REPO_ROOT}"
    ./.venv/bin/python scripts/load.py \
      --pool "${POOL_DIR}" \
      --scale "${scale}" \
      --seed "${POOL_SEED}" \
      --engines "${ENGINE_YAML}" \
      --engine "$(engine_name)" \
      --timeout "${LOAD_TIMEOUT}"
  ) | tee "${load_log}"
  load_rc="${PIPESTATUS[0]}"
  set -e
  load_seconds="$(( $(date +%s) - start_ts ))"

  if [[ "${load_rc}" -ne 0 ]]; then
    status="load_failed"
  else
    start_ts="$(date +%s)"
    set +e
    (
      cd "${REPO_ROOT}"
      ./.venv/bin/python scripts/execute_synthea.py \
        --pool "${POOL_DIR}" \
        --scale "${scale}" \
        --seed "${POOL_SEED}" \
        --engines "${ENGINE_YAML}" \
        --engine "$(engine_name)" \
        --out "${rep_results}" \
        --mode "${MODE}" \
        --timeout "${EXECUTE_TIMEOUT}" \
        $( [[ -n "${MAX_PATIENTS}" ]] && printf -- '--max-patients %s' "${MAX_PATIENTS}" )
    ) | tee "${execute_log}"
    execute_rc="${PIPESTATUS[0]}"
    set -e
    execute_seconds="$(( $(date +%s) - start_ts ))"
    if [[ "${execute_rc}" -ne 0 ]]; then
      status="execute_failed"
    fi
  fi

  if [[ "${status}" == "success" ]]; then
    start_ts="$(date +%s)"
    set +e
    (
      cd "${REPO_ROOT}"
      ./.venv/bin/python scripts/report.py \
        --dir "${rep_results}" \
        --out "${rep_report}/report"
    ) | tee "${report_log}"
    report_rc="${PIPESTATUS[0]}"
    set -e
    report_seconds="$(( $(date +%s) - start_ts ))"
    if [[ "${report_rc}" -ne 0 ]]; then
      status="report_failed"
    fi
  fi

  docker logs "$( [[ "${ENGINE}" == "mercury" ]] && echo mercury-cqf-bench || echo hapi-cqf-ruler )" \
    > "${rep_root}/engine.log" 2>&1 || true
  docker inspect "$( [[ "${ENGINE}" == "mercury" ]] && echo mercury-cqf-bench || echo hapi-cqf-ruler )" \
    > "${rep_root}/docker.inspect.json" 2>/dev/null || true

  write_metadata \
    "${metadata_file}" \
    "${scale}" \
    "${repetition}" \
    "${status}" \
    "${load_seconds}" \
    "${execute_seconds}" \
    "${report_seconds}" \
    "${POOL_DIR}" \
    "${ENGINE_IMAGE_DIGEST}"

  echo "Uploading repetition artifacts -> ${upload_prefix}"
  aws s3 cp "${rep_root}/" "${upload_prefix}/" --recursive --region "${REGION}"
  tar -czf "${rep_root}.tar.gz" -C "$(dirname "${rep_root}")" "$(basename "${rep_root}")"
  aws s3 cp "${rep_root}.tar.gz" "${upload_prefix}.tar.gz" --region "${REGION}"

  stop_engine
  rm -rf "${data_dir}"
  if [[ "${KEEP_STAGE}" != "1" ]]; then
    rm -rf "${rep_root}" "${rep_root}.tar.gz"
  fi

  if [[ "${status}" != "success" ]]; then
    die "benchmark failed for scale=${scale} repetition=${repetition} (status=${status})"
  fi
}

main() {
  install_host_deps
  prepare_stage_root
  require_cmd aws
  require_cmd docker
  require_cmd jq
  require_cmd python3.11
  capture_instance_metadata

  echo "Verifying AWS identity"
  aws sts get-caller-identity --region "${REGION}" >/dev/null

  bootstrap_python_env
  resolve_pool
  write_engine_yaml
  prepare_engine_image

  echo "Run id: ${RUN_ID}"
  echo "Engine: ${ENGINE}"
  echo "Pool: ${POOL_DIR}"
  echo "Mode: ${MODE}"
  echo "Scales: ${SCALES[*]}"
  echo "Repetitions: ${REPETITIONS}"
  echo "Results prefix: s3://${BUCKET}/${PREFIX}/results/${RUN_ID}/"

  for scale in "${SCALES[@]}"; do
    for repetition in $(seq 1 "${REPETITIONS}"); do
      run_one_repetition "${scale}" "${repetition}"
    done
  done

  jq -n \
    --arg run_id "${RUN_ID}" \
    --arg engine "${ENGINE}" \
    --arg region "${REGION}" \
    --arg instance_id "${INSTANCE_ID}" \
    --arg instance_type "${INSTANCE_TYPE}" \
    --arg availability_zone "${AVAILABILITY_ZONE}" \
    --arg pool_dir "${POOL_DIR}" \
    --arg mode "${MODE}" \
    --argjson seed "${POOL_SEED}" \
    --argjson repetitions "${REPETITIONS}" \
    --arg scales "${SCALES_CSV}" \
    '{
      run_id: $run_id,
      engine: $engine,
      region: $region,
      instance_id: $instance_id,
      instance_type: $instance_type,
      availability_zone: $availability_zone,
      pool_dir: $pool_dir,
      mode: $mode,
      seed: $seed,
      repetitions: $repetitions,
      scales: $scales
    }' > "${RESULTS_ROOT}/run-summary.json"
  aws s3 cp "${RESULTS_ROOT}/run-summary.json" "s3://${BUCKET}/${PREFIX}/results/${RUN_ID}/run-summary.json" --region "${REGION}"

  echo "Benchmark run complete."
}

main "$@"
