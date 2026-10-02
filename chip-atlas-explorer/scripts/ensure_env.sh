#!/usr/bin/env bash
# Persistent reusable Conda environment for chip-atlas-explorer.
#
# Cache: ~/.cache/cursor-skills/chip-atlas-explorer/conda-env/
# Force rebuild: bash scripts/ensure_env.sh --force-rebuild

set -euo pipefail

SKILL_NAME="chip-atlas-explorer"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_YML="${SKILL_ROOT}/environment.yml"
CACHE_ROOT="${HOME}/.cache/cursor-skills/${SKILL_NAME}"
ENV_PREFIX="${CACHE_ROOT}/conda-env"
SPEC_HASH_FILE="${CACHE_ROOT}/environment.yml.sha256"

FORCE_REBUILD=0
PRINT_PYTHON=0
PRINT_PREFIX=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --force-rebuild) FORCE_REBUILD=1; shift ;;
    --print-python) PRINT_PYTHON=1; shift ;;
    --print-prefix) PRINT_PREFIX=1; shift ;;
    -h|--help)
      echo "Usage: bash scripts/ensure_env.sh [--force-rebuild] [--print-python] [--print-prefix]"
      exit 0
      ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

[[ -f "${ENV_YML}" ]] || { echo "Missing ${ENV_YML}" >&2; exit 1; }

hash_spec() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "${ENV_YML}" | awk '{print $1}'
  else
    shasum -a 256 "${ENV_YML}" | awk '{print $1}'
  fi
}

find_solver() {
  if command -v micromamba >/dev/null 2>&1; then echo micromamba; return; fi
  if command -v mamba >/dev/null 2>&1; then echo mamba; return; fi
  if command -v conda >/dev/null 2>&1; then echo conda; return; fi
  echo ""
}

env_ready() {
  [[ -x "${ENV_PREFIX}/bin/python" ]] \
    && [[ -x "${ENV_PREFIX}/bin/bedtools" ]] \
    && [[ -f "${SPEC_HASH_FILE}" ]] \
    && [[ "$(cat "${SPEC_HASH_FILE}")" == "$(hash_spec)" ]]
}

SOLVER="$(find_solver)"
if [[ -z "${SOLVER}" ]]; then
  echo "Need micromamba, mamba, or conda on PATH." >&2
  exit 1
fi

if [[ "${FORCE_REBUILD}" -eq 1 ]]; then
  rm -rf "${ENV_PREFIX}" "${SPEC_HASH_FILE}"
fi

if ! env_ready; then
  mkdir -p "${CACHE_ROOT}"
  rm -rf "${ENV_PREFIX}"
  echo "Creating ${SKILL_NAME} env with ${SOLVER} at ${ENV_PREFIX}" >&2
  case "${SOLVER}" in
    micromamba) micromamba create -y -p "${ENV_PREFIX}" -f "${ENV_YML}" ;;
    mamba) mamba env create -y -p "${ENV_PREFIX}" -f "${ENV_YML}" ;;
    conda) conda env create -y -p "${ENV_PREFIX}" -f "${ENV_YML}" ;;
  esac
  hash_spec > "${SPEC_HASH_FILE}"
fi

[[ -x "${ENV_PREFIX}/bin/python" ]] || { echo "Python missing under ${ENV_PREFIX}" >&2; exit 1; }

if [[ "${PRINT_PYTHON}" -eq 1 ]]; then
  echo "${ENV_PREFIX}/bin/python"
elif [[ "${PRINT_PREFIX}" -eq 1 ]]; then
  echo "${ENV_PREFIX}"
else
  echo "ensure_env.sh: ready ${ENV_PREFIX}" >&2
fi
