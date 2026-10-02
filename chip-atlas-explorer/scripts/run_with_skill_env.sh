#!/usr/bin/env bash
# Run a command with the chip-atlas-explorer Conda environment.
set -euo pipefail
if [[ $# -lt 1 ]]; then
  echo "Usage: $(basename "$0") <command> [args...]" >&2
  exit 1
fi
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="$("${SCRIPT_DIR}/ensure_env.sh" --print-python)"
PREFIX="$("${SCRIPT_DIR}/ensure_env.sh" --print-prefix)"
export CHIP_ATLAS_EXPLORER_ENV_ACTIVE=1
export PATH="${PREFIX}/bin:${PATH}"
if [[ "$1" == *.py ]]; then
  exec "${PYTHON}" "$@"
fi
exec "$@"
