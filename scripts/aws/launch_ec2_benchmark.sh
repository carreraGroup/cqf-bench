#!/usr/bin/env bash
# ⚠️ Pool-flow launcher. Each instance downloads the harness (which carries the in-repo
# tiny pool), resolves a Synthea pool, and tiles it to N patients at load time:
#   load.py --pool <dir> --scale N  +  execute_synthea.py --pool <dir> --scale N  +  report.py
# Forward --pool-tier / --pool-s3 to select a larger pool. See docs/AWS_FORMAL_BENCHMARK_WORKFLOW.md.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: scripts/aws/launch_ec2_benchmark.sh [options]

Launches one EC2 instance per requested instance type. Each instance downloads
the uploaded cqf-bench bundle, runs scripts/aws/ec2_benchmark_runner.sh via
user-data, uploads results to S3, and terminates itself when the run succeeds,
fails, or reaches --max-runtime-hours, whichever comes first.

Required:
  --bucket BUCKET
  --prefix PREFIX
  --region REGION
  --ami-id AMI
  --subnet-id SUBNET
  --security-group-id SG        Repeatable
  --iam-instance-profile-name NAME
  --instance-type TYPE          Repeatable
  --engine ENGINE               mercury | hapi-cqf-ruler
  --scales CSV                  e.g. 100,1000,10000

Engine images:
  --mercury-image IMAGE         Required when --engine mercury
  --ruler-image IMAGE           Optional, default alphora/cqf-ruler:latest

Pool options:
  --pool-tier NAME              Registry tier resolved on-instance (e.g. standard | blaze)
  --pool-s3 KEY                 S3 key (relative to PREFIX) of a staged pool tarball,
                                e.g. pools/standard.tar.gz
                                (default when neither is given: in-harness bench/pools/tiny)

Benchmark options:
  --repetitions N               Fresh load+execute repetitions per scale (default: 1)
  --mode MODE                   per-patient | measure (default: per-patient)
  --max-patients N              Optional execute_synthea --max-patients
  --load-timeout SECONDS        default 300
  --execute-timeout SECONDS     default 120

Instance options:
  --max-runtime-hours N         Terminate after N hours no matter what, 1-168 (default: 12)
  --market MODE                 on-demand | spot (default: on-demand)
  --key-name NAME               Optional SSH key pair
  --root-volume-gb N            Root EBS size (default: 300)
  --stage-device DEVICE         Optional local NVMe device for stage root
  --docker-cpus N               Optional docker --cpus limit
  --docker-memory SIZE          Optional docker --memory limit
  --name-prefix PREFIX          Tag prefix (default: cqf-bench)
  --dry-run                     Print AWS CLI commands without launching

Assumes upload_benchmark_assets.sh already pushed:
  s3://BUCKET/PREFIX/artifacts/cqf-bench-src.tar.gz
EOF
}

die() {
  echo "error: $*" >&2
  exit 1
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "missing required command: $1"
}

shell_quote() {
  printf '%q' "$1"
}

BUCKET=""
PREFIX=""
REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-}}"
AMI_ID=""
SUBNET_ID=""
IAM_INSTANCE_PROFILE_NAME=""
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
MARKET="on-demand"
MAX_RUNTIME_HOURS="12"
KEY_NAME=""
ROOT_VOLUME_GB="300"
STAGE_DEVICE=""
DOCKER_CPUS=""
DOCKER_MEMORY=""
NAME_PREFIX="cqf-bench"
DRY_RUN="0"
SECURITY_GROUP_IDS=()
INSTANCE_TYPES=()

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
    --ami-id)
      AMI_ID="${2:-}"
      shift 2
      ;;
    --subnet-id)
      SUBNET_ID="${2:-}"
      shift 2
      ;;
    --security-group-id)
      SECURITY_GROUP_IDS+=("${2:-}")
      shift 2
      ;;
    --iam-instance-profile-name)
      IAM_INSTANCE_PROFILE_NAME="${2:-}"
      shift 2
      ;;
    --instance-type)
      INSTANCE_TYPES+=("${2:-}")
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
    --max-runtime-hours)
      MAX_RUNTIME_HOURS="${2:-}"
      shift 2
      ;;
    --market)
      MARKET="${2:-}"
      shift 2
      ;;
    --key-name)
      KEY_NAME="${2:-}"
      shift 2
      ;;
    --root-volume-gb)
      ROOT_VOLUME_GB="${2:-}"
      shift 2
      ;;
    --stage-device)
      STAGE_DEVICE="${2:-}"
      shift 2
      ;;
    --docker-cpus)
      DOCKER_CPUS="${2:-}"
      shift 2
      ;;
    --docker-memory)
      DOCKER_MEMORY="${2:-}"
      shift 2
      ;;
    --name-prefix)
      NAME_PREFIX="${2:-}"
      shift 2
      ;;
    --dry-run)
      DRY_RUN="1"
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
[[ -n "${REGION}" ]] || die "--region is required"
[[ -n "${AMI_ID}" ]] || die "--ami-id is required"
[[ -n "${SUBNET_ID}" ]] || die "--subnet-id is required"
[[ -n "${IAM_INSTANCE_PROFILE_NAME}" ]] || die "--iam-instance-profile-name is required"
[[ -n "${ENGINE}" ]] || die "--engine is required"
[[ -n "${SCALES_CSV}" ]] || die "--scales is required"
[[ "${#SECURITY_GROUP_IDS[@]}" -gt 0 ]] || die "at least one --security-group-id is required"
[[ "${#INSTANCE_TYPES[@]}" -gt 0 ]] || die "at least one --instance-type is required"
[[ "${ENGINE}" == "mercury" || "${ENGINE}" == "hapi-cqf-ruler" ]] || die "--engine must be mercury or hapi-cqf-ruler"
[[ "${MARKET}" == "on-demand" || "${MARKET}" == "spot" ]] || die "--market must be on-demand or spot"
[[ "${MODE}" == "per-patient" || "${MODE}" == "measure" ]] || die "--mode must be per-patient or measure"
if ! [[ "${MAX_RUNTIME_HOURS}" =~ ^[1-9][0-9]{0,2}$ ]] || (( MAX_RUNTIME_HOURS > 168 )); then
  die "--max-runtime-hours must be a whole number from 1 to 168"
fi
if [[ "${ENGINE}" == "mercury" && -z "${MERCURY_IMAGE}" ]]; then
  die "--mercury-image is required when --engine mercury"
fi
if [[ -n "${POOL_TIER}" && -n "${POOL_S3}" ]]; then
  die "--pool-tier and --pool-s3 are mutually exclusive"
fi

require_cmd aws
require_cmd mktemp

for instance_type in "${INSTANCE_TYPES[@]}"; do
  run_ts="$(date -u +%Y%m%dT%H%M%SZ)"
  run_id="${run_ts}-${ENGINE}-${instance_type//./-}"
  user_data_file="$(mktemp "${TMPDIR:-/tmp}/cqf-bench-user-data.${instance_type//./-}.XXXXXX")"

  cat > "${user_data_file}" <<EOF
#!/usr/bin/env bash
# Billing guard. Shutdown terminates this instance, and it must happen however the run ends:
#   - any exit, successful or not: the EXIT trap
#   - a hang, or this script being killed: the deadline scheduled here
#   - a reboot, which would drop both: a unit that shuts down on the next boot
trap 'shutdown -h now || systemctl poweroff --force' EXIT
shutdown -h +$(( MAX_RUNTIME_HOURS * 60 )) "cqf-bench reached its ${MAX_RUNTIME_HOURS}h limit"
set -euo pipefail
unit_dir="\${CQF_BENCH_UNIT_DIR:-/etc/systemd/system}"
cat > "\${unit_dir}/cqf-bench-reboot-guard.service" <<'UNIT'
[Unit]
Description=Terminate this cqf-bench instance if it reboots
[Service]
Type=oneshot
ExecStart=/usr/bin/systemctl poweroff
[Install]
WantedBy=multi-user.target
UNIT
systemctl enable cqf-bench-reboot-guard.service

dnf install -y awscli tar gzip
rm -rf /opt/cqf-bench
mkdir -p /opt/cqf-bench
aws s3 cp "s3://${BUCKET}/${PREFIX}/artifacts/cqf-bench-src.tar.gz" /opt/cqf-bench-src.tar.gz --region $(shell_quote "${REGION}")
tar -xzf /opt/cqf-bench-src.tar.gz -C /opt/cqf-bench --strip-components=1
cd /opt/cqf-bench
bash scripts/aws/ec2_benchmark_runner.sh \
  --bucket $(shell_quote "${BUCKET}") \
  --prefix $(shell_quote "${PREFIX}") \
  --region $(shell_quote "${REGION}") \
  --run-id $(shell_quote "${run_id}") \
  --engine $(shell_quote "${ENGINE}") \
  --scales $(shell_quote "${SCALES_CSV}") \
  --repetitions $(shell_quote "${REPETITIONS}") \
  --mode $(shell_quote "${MODE}") \
  --load-timeout $(shell_quote "${LOAD_TIMEOUT}") \
  --execute-timeout $(shell_quote "${EXECUTE_TIMEOUT}") \
  $( [[ -n "${POOL_TIER}" ]] && printf -- '--pool-tier %q ' "${POOL_TIER}" )\
  $( [[ -n "${POOL_S3}" ]] && printf -- '--pool-s3 %q ' "${POOL_S3}" )\
  $( [[ -n "${MAX_PATIENTS}" ]] && printf -- '--max-patients %q ' "${MAX_PATIENTS}" )\
  $( [[ -n "${STAGE_DEVICE}" ]] && printf -- '--stage-device %q ' "${STAGE_DEVICE}" )\
  $( [[ -n "${DOCKER_CPUS}" ]] && printf -- '--docker-cpus %q ' "${DOCKER_CPUS}" )\
  $( [[ -n "${DOCKER_MEMORY}" ]] && printf -- '--docker-memory %q ' "${DOCKER_MEMORY}" )\
  $( [[ "${ENGINE}" == "mercury" ]] && printf -- '--mercury-image %q ' "${MERCURY_IMAGE}" )\
  $( [[ "${ENGINE}" == "hapi-cqf-ruler" ]] && printf -- '--ruler-image %q ' "${RULER_IMAGE}" )
EOF

  echo
  echo "Prepared user-data: ${user_data_file}"
  echo "Run id: ${run_id}"
  echo "Result prefix: s3://${BUCKET}/${PREFIX}/results/${run_id}/"

  cmd=(
    aws ec2 run-instances
    --region "${REGION}"
    --image-id "${AMI_ID}"
    --count 1
    --instance-type "${instance_type}"
    --subnet-id "${SUBNET_ID}"
    --iam-instance-profile "Name=${IAM_INSTANCE_PROFILE_NAME}"
    --instance-initiated-shutdown-behavior terminate
    --metadata-options "HttpTokens=required,HttpEndpoint=enabled"
    --block-device-mappings "[{\"DeviceName\":\"/dev/xvda\",\"Ebs\":{\"VolumeSize\":${ROOT_VOLUME_GB},\"VolumeType\":\"gp3\",\"DeleteOnTermination\":true}}]"
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=${NAME_PREFIX}-${ENGINE}-${instance_type//./-}},{Key=Project,Value=cqf-bench},{Key=Engine,Value=${ENGINE}},{Key=RunId,Value=${run_id}},{Key=Market,Value=${MARKET}}]"
    --security-group-ids "${SECURITY_GROUP_IDS[@]}"
    --user-data "file://${user_data_file}"
    --query "Instances[0].InstanceId"
    --output text
  )

  if [[ -n "${KEY_NAME}" ]]; then
    cmd+=(--key-name "${KEY_NAME}")
  fi
  if [[ "${MARKET}" == "spot" ]]; then
    cmd+=(--instance-market-options "MarketType=spot,SpotOptions={SpotInstanceType=one-time,InstanceInterruptionBehavior=terminate}")
  fi

  if [[ "${DRY_RUN}" == "1" ]]; then
    printf 'DRY RUN:'
    printf ' %q' "${cmd[@]}"
    printf '\n'
    continue
  fi

  instance_id="$("${cmd[@]}")"
  echo "Launched ${instance_id} (${instance_type}); terminates within ${MAX_RUNTIME_HOURS}h"
  echo "Stop it early with: aws ec2 terminate-instances --instance-ids ${instance_id} --region ${REGION}"
  echo "Follow results with: aws s3 ls s3://${BUCKET}/${PREFIX}/results/${run_id}/ --recursive --region ${REGION}"
done
