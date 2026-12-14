#!/usr/bin/env bash
# Run any command with the persistent peak-qc-evaluation skill environment.
#
# Example:
#   scripts/run_with_skill_env.sh scripts/pqc_evaluate.py --help
#
# Environment cache:
#   ~/.cache/cursor-skills/peak-qc-evaluation/conda-env/

set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: $(basename "$0") <command> [args...]" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="$("${SCRIPT_DIR}/ensure_env.sh" --print-python)"
PREFIX="$("${SCRIPT_DIR}/ensure_env.sh" --print-prefix)"

export PEAK_QC_EVALUATION_ENV_ACTIVE=1
export PATH="${PREFIX}/bin:${PATH}"

if [[ "$1" == *.py ]]; then
  exec "${PYTHON}" "$@"
fi

exec "$@"
