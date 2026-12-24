#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: scripts/bootstrap_python_env.sh [--venv-dir DIR] [--python BIN] [--recreate] [--dev]

Creates a Python virtual environment and installs cqf-bench dependencies.

Options:
  --venv-dir DIR   Virtualenv directory (default: .venv)
  --python BIN     Python interpreter to use (default: the first python3.x on PATH
                   that satisfies requires-python)
  --recreate       Remove existing venv directory before creating
  --dev            Also install test extras (pytest), matching CI
  -h, --help       Show this help message
EOF
}

# Keep in sync with `requires-python` in pyproject.toml.
MIN_MAJOR=3
MIN_MINOR=10

VENV_DIR=".venv"
PYTHON_BIN=""
RECREATE="false"
DEV="false"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --venv-dir)
      VENV_DIR="${2:-}"
      shift 2
      ;;
    --python)
      PYTHON_BIN="${2:-}"
      shift 2
      ;;
    --recreate)
      RECREATE="true"
      shift
      ;;
    --dev)
      DEV="true"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      exit 2
      ;;
  esac
done

# Is $1 an interpreter at or above the pyproject floor?
version_ok() {
  "$1" -c "import sys; sys.exit(0 if sys.version_info[:2] >= (${MIN_MAJOR}, ${MIN_MINOR}) else 1)" \
    >/dev/null 2>&1
}

version_of() {
  "$1" -c "import sys; print('.'.join(map(str, sys.version_info[:3])))" 2>/dev/null || echo "unknown"
}

if [[ -n "${PYTHON_BIN}" ]]; then
  # An explicit --python must satisfy the floor; never silently substitute another.
  command -v "${PYTHON_BIN}" >/dev/null 2>&1 || {
    echo "error: --python ${PYTHON_BIN} not found on PATH." >&2
    exit 1
  }
  if ! version_ok "${PYTHON_BIN}"; then
    echo "error: ${PYTHON_BIN} is Python $(version_of "${PYTHON_BIN}"), but cqf-bench needs" \
         ">= ${MIN_MAJOR}.${MIN_MINOR} (see requires-python in pyproject.toml)." >&2
    exit 1
  fi
else
  # Prefer the default python3, but fall through to any newer interpreter on PATH —
  # a system python3 is often older than the floor.
  for candidate in python3 python3.13 python3.12 python3.11 python3.10; do
    if command -v "${candidate}" >/dev/null 2>&1 && version_ok "${candidate}"; then
      PYTHON_BIN="${candidate}"
      break
    fi
  done
  if [[ -z "${PYTHON_BIN}" ]]; then
    found="$(command -v python3 >/dev/null 2>&1 && version_of python3 || echo "none")"
    echo "error: no Python >= ${MIN_MAJOR}.${MIN_MINOR} found on PATH (python3 is ${found})." >&2
    echo "       Install a newer Python (e.g. 'brew install python@3.12') or pass one" >&2
    echo "       explicitly: scripts/bootstrap_python_env.sh --python /path/to/python3.12" >&2
    exit 1
  fi
fi

if [[ "${RECREATE}" == "true" && -d "${VENV_DIR}" ]]; then
  rm -rf "${VENV_DIR}"
fi

echo "Using Python: ${PYTHON_BIN} ($(version_of "${PYTHON_BIN}"))"
echo "Creating virtualenv: ${VENV_DIR}"
"${PYTHON_BIN}" -m venv "${VENV_DIR}"

# shellcheck disable=SC1090
source "${VENV_DIR}/bin/activate"

echo "Upgrading pip/setuptools/wheel..."
python -m pip install --upgrade pip setuptools wheel

echo "Installing cqf-bench dependencies from pyproject.toml..."
# No fallback on failure: a partial install (e.g. PyYAML but not zstandard) yields an
# environment that looks fine and then cannot read the shipped .zst pool. Fail loudly.
if [[ "${DEV}" == "true" ]]; then
  python -m pip install -e ".[test]"
else
  python -m pip install -e .
fi

echo "Verifying the environment..."
python - <<'PY'
import sys

import cqf_bench  # noqa: F401  — the package itself must be importable
import yaml
import zstandard  # required to read the shipped NDJSON+zstd pool

print("  Python:    ", ".".join(map(str, sys.version_info[:3])))
print("  PyYAML:    ", yaml.__version__)
print("  zstandard: ", zstandard.__version__)
print("  cqf_bench:  importable")
PY

cat <<EOF
Bootstrap complete.

Activate with:
  source ${VENV_DIR}/bin/activate
EOF
