# Troubleshooting — genomic-set-analysis

Operational issues from production overlap runs (including multi-sample CUT&Run + narrowPeak).

## Environment

| Symptom | Cause | Action |
|---------|--------|--------|
| `ImportError: Iterable from collections` | Python ≥3.10 | Use skill env only: `bash scripts/ensure_env.sh`; Python must be 3.8–3.9 |
| `intervene: command not found` | Env not bootstrapped | `bash scripts/ensure_env.sh` or `run_with_skill_env.sh` |
| Font / matplotlib warnings on headless node | No writable font cache | `export MPLCONFIGDIR=/tmp/mplcache.$$` |

## Inputs and labels

| Symptom | Cause | Action |
|---------|--------|--------|
| Only one file found | Single BED | Need ≥2; use `build_manifest_from_peaks.sh` |
| Absurdly long filenames in `sets/` | Long basenames with `-n auto` | Short labels: TSV manifest or `-n S247,S248,...` (see Short set labels in SKILL.md) |
| Duplicate label error | Manifest collision | Lengthen one label minimally |

## Plots

| Symptom | Cause | Action |
|---------|--------|--------|
| `DataFrame object has no attribute 'ix'` during **pairwise tribar** | Intervene 0.6.4 vs pandas ≥1.0 | **Not a failed run.** Matrix, `setsCounted/`, UpSet, Venn, Fisher clustermaps, `*_pairwise_frac_matrix.txt`, and often **color/pie** pairwise PDFs still succeed. Log says tribar skipped. |
| Venn PDF empty or unreadable | **>5 sets** | Expected; use **UpSet** (`--toPlot upset,pairwise` or add `venn` only for ≤5 sets) |
| Missing tribar PDF | Same as `.ix` issue | Use `pairwiseSignificance/` clustermaps and `Sathish2026_*_pairwise_frac_matrix.txt` |

## Output location

| Symptom | Cause | Action |
|---------|--------|--------|
| User expected results next to `Peaks_MEA` but got `agentResults/` | Skill default examples use `agentResults/` | Set **`--outputDir`** to the project folder (e.g. `.../report/Peaks_intersection`). See [project-delivery-layout.md](project-delivery-layout.md). |
| Cannot find six-way intersection BED | Unfamiliar naming | Look in **`setsCounted/`** for filename containing **`111111`** (all bits set) or all labels, e.g. `*__111111_S247_S248_*.bed`. Leading number is region count. |

## Performance

| Symptom | Cause | Action |
|---------|--------|--------|
| Slow merge / high RAM | Many large peak files (e.g. 80k+ each) | Normal for ~10⁵ union; run on a node with adequate memory; overlap is local (no LSF in skill) |
| 57 sector files for 6 inputs | Combinatorial sectors | Expected: 2⁶−1 exclusive sectors in `setsCounted/` |

## Chaining (annotation / pathway)

| Symptom | Cause | Action |
|---------|--------|--------|
| Agent assumed hg38 | Genome not stated | Ask user before annotation/pathway; overlap alone needs no genome |
| User wanted MEA on intersection | Different skill | Use **homer-mea-nextflow-cbd** on chosen sector BED from `setsCounted/` |

## Acceptance when Intervene warns

Treat overlap as **success** if all are true:

1. Exit code 0 from `intervene_peaks_combine.py`
2. `run_metadata.json` present
3. `*.mergedPeaks_matrix.tsv` and `setsCounted/` non-empty
4. UpSet PDF exists (for ≥5 sets)
5. User-facing path documented in summary (not only `.cache` or CWD)
