#!/usr/bin/env bash
# Build a two-column TSV manifest for intervene_peaks_combine.py (-i manifest.tsv).
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: build_manifest_from_peaks.sh --peaksDir DIR --outManifest FILE [options]

Writes path<TAB>label lines (no header). Only files directly under peaksDir (maxdepth 1).

Options:
  --glob PATTERN     Default: *.narrowPeak
  --labelMode MODE   basename (default) | sampleId
                     sampleId: extract _S### from basename when present (e.g. S247)
EOF
}

PEAKS_DIR=""
OUT=""
GLOB_PATTERN="*.narrowPeak"
LABEL_MODE="basename"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --peaksDir) PEAKS_DIR="$2"; shift 2 ;;
    --outManifest) OUT="$2"; shift 2 ;;
    --glob) GLOB_PATTERN="$2"; shift 2 ;;
    --labelMode) LABEL_MODE="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

if [[ -z "$PEAKS_DIR" || -z "$OUT" ]]; then
  echo "ERROR: --peaksDir and --outManifest are required." >&2
  usage
  exit 1
fi

label_for() {
  local base="$1"
  local name="${base%.narrowPeak}"
  name="${name%.bed}"
  name="${name%.bed.gz}"
  if [[ "$LABEL_MODE" == "sampleId" ]]; then
    if [[ "$name" =~ _(S[0-9]+)(\.|$|_) ]]; then
      echo "${BASH_REMATCH[1]}"
      return
    fi
  fi
  echo "$name"
}

mkdir -p "$(dirname "$OUT")"
: > "$OUT"
shopt -s nullglob
count=0
for f in "$PEAKS_DIR"/$GLOB_PATTERN; do
  [[ -f "$f" ]] || continue
  lab=$(label_for "$(basename "$f")")
  printf '%s\t%s\n' "$(readlink -f "$f")" "$lab" >> "$OUT"
  count=$((count + 1))
done

if (( count < 2 )); then
  echo "ERROR: need at least 2 peak files; found $count under $PEAKS_DIR/$GLOB_PATTERN" >&2
  exit 1
fi

echo "Wrote $count rows to $OUT"
