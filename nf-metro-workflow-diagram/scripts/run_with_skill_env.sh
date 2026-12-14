#!/usr/bin/env bash
# Run a command with the nf-metro-workflow-diagram persistent venv on PATH.
#
# Usage:
#   bash scripts/run_with_skill_env.sh scripts/nfm_render.py map.mmd out/map --formats svg png
#   bash scripts/run_with_skill_env.sh nf-metro validate map.mmd
#   bash scripts/run_with_skill_env.sh python -m unittest discover -s scripts -p "test_*.py"
#
# Environment cache: ~/.cache/cursor-skills/nf-metro-workflow-diagram/venv/

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENSURE="${SCRIPT_DIR}/ensure_env.sh"

if [[ $# -eq 0 ]]; then
  echo "Usage: bash scripts/run_with_skill_env.sh <command> [args...]" >&2
  exit 2
fi

PYTHON="$(bash "${ENSURE}" --print-python)"
PREFIX="$(bash "${ENSURE}" --print-prefix)"
export PATH="${PREFIX}/bin:${PATH}"
export NF_METRO_WORKFLOW_DIAGRAM_ENV_ACTIVE=1

if [[ "$1" == *.py ]]; then
  exec "${PYTHON}" "$@"
fi
exec "$@"
