#! /bin/bash
### Core script borrowed from http://wresch.github.io/2014/01/31/merge-bigwig-files.html (Wolfgang Resch)
### Modifications Copyright (c) 2025-~ Wojciech Rosikiewicz && St Jude
###   2025-11-03: auto chrom sizes from input bigWigs
###   2026: portable build (UCSC kent utilities via PATH or UCSC_BINDIR; awk instead of bc; -h exits 0)
### Part of the CAB-aiSkills `merge-bigwig-average` skill; released under CC BY-NC-SA 4.0.
### Prefer scripts/merge_bigwig_average.py, which adds logs/ and run_metadata.json around this script.
set -o pipefail

function usage {
    echo "NAME"
    echo "    merge_bigwig.sh - average bigwig files"
    echo "SYNOPSIS"
    echo "    merge_bigwig.sh [OPTIONS] outfile chrom_sizes bigwig1 bigwig2 [bigwig3 ...]"
    echo "DESCRIPTION"
    echo "    Takes multiple bigwig files and creates a single averaged"
    echo "    bigwig file. Creates an intermediate bedgraph file which"
    echo "    may be large."
    echo "        chrom_sizes: tab separated file listing sizes of chromosomes"
    echo "                      or the literal 'auto' to auto-extract and merge chrom sizes from input bigwigs"
    echo "        bigwig:      two or more bigwig files to merge"
    echo "OPTIONS"
    echo "    -g  memory available for sort in GB [1]"
    echo "    -T  temp dir for sort [${TMPDIR:-/tmp}]"
    echo "    -h  display help message"
    exit "${1:-1}"
}

function fail {
    echo "$@" >&2
    exit 1
}

function ucsc_bin {
    local name="$1"
    if [[ -n "${UCSC_BINDIR:-}" && -x "${UCSC_BINDIR}/${name}" ]]; then
        echo "${UCSC_BINDIR}/${name}"
        return 0
    fi
    if command -v "${name}" >/dev/null 2>&1; then
        command -v "${name}"
        return 0
    fi
    fail "Required UCSC utility '${name}' not on PATH. Run 'bash scripts/ensure_env.sh' (bioconda ucsc-bigwigmerge, ucsc-bedgraphtobigwig, ucsc-bigwiginfo) or set UCSC_BINDIR."
}

suftmp=tmp.$(date +%Y%m%d-%H%M%S-%N).${RANDOM}.tmp

mem_gb=1
tmpdir=${TMPDIR:-/tmp}
while getopts ":g:T:h" opt; do
    case $opt in
        g)
        mem_gb=$OPTARG
        ;;
        T)
        tmpdir=$OPTARG
        ;;
        \?)
        echo -e "Invalid option: -$OPTARG\n\n" >&2
        usage >&2
        ;;
        :)
        echo -e "Option -$OPTARG requires an argumen\n\n" >&2
        usage >&2
        ;;
        h)
        usage 0
        ;;
    esac
done
shift $((OPTIND - 1))
mem_mb=$(awk "BEGIN {printf(\"%.0f\", $mem_gb * 1024)}")

BIGWIGINFO=$(ucsc_bin bigWigInfo) || exit 1
BIGWIGMERGE=$(ucsc_bin bigWigMerge) || exit 1
BEDGRAPH_TO_BIGWIG=$(ucsc_bin bedGraphToBigWig) || exit 1

out_bw=${1:-none}
shift
[[ "${out_bw}" != "none" ]] || usage >&2

genome=${1:-none}
shift
[[ "${genome}" != "none" ]] || usage >&2

if [[ "${genome}" == "auto" ]]; then
    [[ $# -gt 0 ]] || fail "auto chrom sizes requested but no bigWig inputs provided"

    declare -A CHR2SIZE
    declare -a ORDER
    chrom_sizes_out="${out_bw}.chromSizes.txt"

    i=0
    for bw in "$@"; do
        [[ -e "${bw}" ]] || fail "Input bigWig not found: ${bw}"

        tmp_cs=$(mktemp "${tmpdir}/chromsizes.${suftmp}.XXXX")
        if "${BIGWIGINFO}" -chroms=stdout "${bw}" 2>/dev/null \
            | awk 'BEGIN{OFS="\t"} NF>=3 && $2 ~ /^[0-9]+$/ && $3 ~ /^[0-9,]+$/ {gsub(/,/,"",$3); print $1,$3}' > "${tmp_cs}" \
            && [[ -s "${tmp_cs}" ]]; then
            :
        elif "${BIGWIGINFO}" -chroms "${bw}" 2>/dev/null \
            | awk 'BEGIN{OFS="\t"} /^[[:space:]]/ && NF>=3 && $2 ~ /^[0-9]+$/ && $3 ~ /^[0-9,]+$/ {gsub(/,/,"",$3); print $1,$3}' > "${tmp_cs}" \
            && [[ -s "${tmp_cs}" ]]; then
            :
        else
            rm -f "${tmp_cs}"
            fail "Could not extract chrom sizes from '${bw}' using bigWigInfo."
        fi

        if (( i == 0 )); then
            echo "${suftmp}:AUTO CHROM SIZES: initializing from ${bw}"
            while IFS=$'\t' read -r chr size; do
                CHR2SIZE["$chr"]="$size"
                ORDER+=("$chr")
                echo "${suftmp}:  add  ${chr}: ${size}"
            done < "${tmp_cs}"
        else
            echo "${suftmp}:AUTO CHROM SIZES: merging from ${bw}"
            while IFS=$'\t' read -r chr size; do
                if [[ -z "${CHR2SIZE[$chr]+x}" ]]; then
                    CHR2SIZE["$chr"]="$size"
                    ORDER+=("$chr")
                    echo "${suftmp}:  add  ${chr}: ${size} (new)"
                else
                    old="${CHR2SIZE[$chr]}"
                    if (( size > old )); then
                        CHR2SIZE["$chr"]="$size"
                        echo "${suftmp}:  grow ${chr}: ${old} -> ${size}"
                    else
                        echo "${suftmp}:  keep ${chr}: ${old} (<= ${size})"
                    fi
                fi
            done < "${tmp_cs}"
        fi

        rm -f "${tmp_cs}"
        ((i++))
    done

    : > "${chrom_sizes_out}.tmp"
    for chr in "${ORDER[@]}"; do
        printf "%s\t%s\n" "$chr" "${CHR2SIZE[$chr]}" >> "${chrom_sizes_out}.tmp"
    done
    mv "${chrom_sizes_out}.tmp" "${chrom_sizes_out}"

    genome="${chrom_sizes_out}"
    echo "${suftmp}:AUTO CHROM SIZES: merged from $i bigWigs -> ${genome}"
else
    [[ -f "${genome}" ]] || fail "Could not find '${genome}'"
fi

[[ $# -gt 1 ]] || usage >&2

echo "${suftmp}:OUTPUT FILE:       ${out_bw}"
echo "${suftmp}:CHROM SIZES:       ${genome}"
echo "${suftmp}:INPUT FILES:       $#"
echo "${suftmp}:MEMORY FOR SORT:   $mem_gb GB = $mem_mb MB"
echo "${suftmp}:TEMP DIR FOR SORT: $tmpdir"

for f in "$@"; do
    [[ -e $f ]] || fail "Could not find '${f}'"
    echo "${suftmp}:    - ${f} - ${out_bw}"
done

n=$#
f=$(awk -v n="$n" 'BEGIN {printf("%.12f", 1 / n)}')
echo "${suftmp}:NORM FACTOR: $f" >&2

tmp=$(mktemp "${tmpdir}/merged_bg.XXXX")
trap 'rm -f "${tmp}"' EXIT
export LC_ALL=C
# bigWigMerge sums signal per base across inputs (missing coverage counts as 0);
# scaling by 1/N turns the sum into the arithmetic mean of the N tracks.
"${BIGWIGMERGE}" "$@" stdout \
    | awk -v f="$f" 'BEGIN{OFS="\t"}{$4=f*$4; print}' \
    | sort -S "${mem_mb}M" -T "$tmpdir" -k1,1 -k2,2n > "${tmp}" \
    || fail "${suftmp}:bigWigMerge failed"

"${BEDGRAPH_TO_BIGWIG}" "${tmp}" "${genome}" "${out_bw}" || fail "${suftmp}:bedGraphToBigWig failed"
