#!/usr/bin/env bash
# Preflight for genomic-set-analysis overlap step.
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MANIFEST=""
INPUT_PEAKS=""
MIN_SETS=2

usage() {
  cat <<EOF
Usage: preflight_overlap.sh (--manifest FILE | --inputPeaks CSV)

Checks: skill env, manifest/CSV parse, >=2 inputs, unique labels, files exist and non-empty.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --manifest) MANIFEST="$2"; shift 2 ;;
    --inputPeaks) INPUT_PEAKS="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; exit 1 ;;
  esac
done

echo "== Skill environment =="
bash "$SKILL_DIR/scripts/ensure_env.sh" 2>&1 | tail -3

declare -a PATHS LABELS

if [[ -n "$MANIFEST" ]]; then
  [[ -f "$MANIFEST" ]] || { echo "FAIL: manifest not found: $MANIFEST" >&2; exit 1; }
  while IFS=$'\t' read -r p l || [[ -n "${p:-}" ]]; do
    [[ -z "${p:-}" || "$p" =~ ^# ]] && continue
    PATHS+=("$p")
    LABELS+=("$l")
  done < "$MANIFEST"
elif [[ -n "$INPUT_PEAKS" ]]; then
  IFS=',' read -ra PATHS <<< "$INPUT_PEAKS"
  for p in "${PATHS[@]}"; do LABELS+=("auto"); done
else
  echo "FAIL: pass --manifest or --inputPeaks" >&2
  usage
  exit 1
fi

n=${#PATHS[@]}
if (( n < MIN_SETS )); then
  echo "FAIL: need >= $MIN_SETS sets; got $n" >&2
  exit 1
fi

echo ""
echo "== Inputs ($n sets) =="
for i in "${!PATHS[@]}"; do
  p="${PATHS[$i]}"
  l="${LABELS[$i]}"
  if [[ ! -s "$p" ]]; then
    echo "FAIL: missing or empty: $p" >&2
    exit 1
  fi
  lines=$(wc -l < "$p")
  echo "  OK  $lines lines  label=$l  $(basename "$p")"
done

if [[ "${LABELS[0]}" != "auto" ]]; then
  dup=$(printf '%s\n' "${LABELS[@]}" | sort | uniq -d)
  if [[ -n "$dup" ]]; then
    echo "FAIL: duplicate labels in manifest:" >&2
    echo "$dup" >&2
    exit 1
  fi
fi

if (( n > 5 )); then
  echo ""
  echo "NOTE: With $n sets, prefer --toPlot upset,pairwise (Venn may be unreadable)."
fi

echo ""
echo "Preflight passed."
