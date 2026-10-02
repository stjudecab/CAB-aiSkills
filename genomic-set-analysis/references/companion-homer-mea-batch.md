# Companion workflow: after homer-mea-nextflow-cbd batch

When the user runs MEA on multiple peak files from one directory, they often want **the same sets intersected** for Venn/UpSet/Fisher analysis.

## Shared inputs

Use the **same peak paths** as the MEA batch TSV (`bed1` column) or the same directory with `build_manifest_from_peaks.sh`:

```bash
SKILL_GSA=/path/to/genomic-set-analysis
SKILL_MEA=/path/to/homer-mea-nextflow-cbd

PEAKS=/path/to/report/Peaks
OUT=/path/to/report/Peaks_intersection

"$SKILL_GSA/scripts/build_manifest_from_peaks.sh" \
  --peaksDir "$PEAKS" \
  --outManifest "$OUT/peaks_manifest.tsv" \
  --labelMode sampleId

"$SKILL_GSA/scripts/preflight_overlap.sh" --manifest "$OUT/peaks_manifest.tsv"
```

`--labelMode sampleId` yields short labels (`S247`, …) when filenames contain `_S247.` patterns.

## MEA delivery vs intersection

| | homer-mea-nextflow-cbd | genomic-set-analysis |
|---|------------------------|----------------------|
| Question | Motif enrichment per sample | Which peaks overlap across samples |
| Output root | `Peaks_MEA/<batchName>/` | `Peaks_intersection/<prefix>.intervene/` |
| Genome | Required (`hg38`, …) | Required only for annotation/pathway chain |

## Optional follow-up

- **Motif on shared peaks:** run MEA on `setsCounted/*__111111_*.bed` (single BED mode).
- **Genes/pathways on sectors:** chain `genomic-regions-annotation` + `pathway-enrichment-enrichr` with user-confirmed genome build.

Do not assume annotation or MEA on intersections unless the user asks.
