# Interpretation guide: from flag to likely cause to next check

The report is a decision aid. When explaining it to a user, state the evidence grade of every flag you quote, say what
was **not** evaluated, and always end with a concrete check that could overturn the call.

## Verdicts

| Verdict | Meaning | Typical reply |
|---|---|---|
| GOOD | all evaluated rules passed and all core evidence existed | usable; say which evidence the call rests on |
| ACCEPTABLE | warnings only | usable; name the warnings |
| CAUTION | one failure or several warnings | check the flagged issue before using |
| POOR | a critical failure or several failures | do not rely on it without a repeat or an independent check |
| INCONCLUSIVE | a core measurement was missing | not a pass; list what is missing and how to obtain it |

Core evidence = depth, alignment, duplication and at least one enrichment measure (FRiP, peak count, TSS enrichment,
chromatin context, signal concentration). Controls are exempt from the enrichment requirement.

## Failure signatures

| Pattern | Likely cause | What to check |
|---|---|---|
| low depth, good complexity (low duplication) | under-sequenced | top up the same library |
| low depth with high duplication or low NRF/PBC | low-complexity library | re-prepare with more input; deeper sequencing will not help |
| few peaks, low RSC, normal depth | weak or failed IP (antibody, crosslinking, input amount) | browser at positive-control loci; compare with the control |
| many peaks but FRiP far below the other samples of the target | noisy peak calls | raise the peak threshold; compare broad and narrow calls |
| IP signal Gini not above the control's | failed IP | confirm at positive-control loci |
| control has > 1,000 peaks | enriched input or IgG (real signal in the background) | do not use it for control-paired calling; compare the no-control peak set |
| one replicate with mean Spearman < 0.25 to its peers | failed or mislabelled sample | sample sheet (swap?), browser, per-sample QC; a sample-swap evaluation (see SKILL.md hand-off) |
| replicates correlate no better than with the control | enrichment not reproducible | treat the group as unreplicated |
| replicates correlate with other conditions as well as with each other | little condition effect, or batch effect | PCA; batch variables |
| chromatin geography does not fit the target | wrong cell-type model, antibody cross-reactivity, or failed IP | model-to-sample match, antibody lot, loci |
| all samples of a target flag the same rule | protocol or design, or an over-strict rule | the dataset-level finding in the report |
| signal correlation uninformative (few non-zero bins) | depth too low for bin-level comparison | sequence deeper; use peak overlap meanwhile |

## Assay-specific cautions

- **Broad histone marks** (H3K27me3, H3K9me3, H3K36me3, H3K79me2, H4K20me1/3, H3K4me1 partly): cross-correlation is not
  applicable; FRiP depends strongly on the caller (SICER domains vs MACS broad); expected depth is 45 M, and the bin size
  for correlation is larger.
- **TFs with few binding sites** can be genuine low-peak-count samples; request or supply antigen-specific expectations.
- **CUT&RUN/CUT&Tag**: duplicates, fragment length distribution and IgG choice matter more than ENCODE-style metrics. The
  skill does not judge fragment-length periodicity; inspect the fragment-size plots of the pipeline (for example the CAB
  `fsizes.dis.png` or the MultiQC fragment-length panel) or compute them from the BAMs.
- **ATAC-seq**: needs TSS enrichment (from the pipeline, for example nf-core/atacseq or ENCODE `qc.json`, or computed from BAMs) and the
  reproducible peak set; depth is counted on non-duplicate non-mitochondrial reads; the CAB report calls peaks on the
  nucleosome-free fraction (`*.free_macs2.filter.narrowPeak`) and the skill compares the `.free.bw` tracks by default.
- **Spike-in normalised data** (`Coverage/spikeNorm`): use for cross-condition quantitative comparisons; for replicate
  concordance within a condition the sequence-depth normalised tracks are usually enough.
- **Hyper-ChIPable regions** (highly expressed loci can show signal in any ChIP, Teytelman 2013): peak overlap between
  unrelated antibodies is not evidence of success; a failed IP can still correlate with the control at such loci.

## Decision aid from CAB lab practice (grade L)

- Redo the library: duplicates above 50%, fewer than 1 M fragments, or an IgG/input with visible peaks.
- Top off, then re-run QC: fewer than 5 M fragments (CUT&RUN) with a clear peak profile.
- Pass: a plausible peak count for the target, at least 5 M fragments (CUT&RUN) and duplicates below 50%.
- No peaks at all: first confirm the peak-calling step ran, then treat the IP as failed.

Prefer re-checking (different cut-offs, contamination, public-data overlap such as ChIP-Atlas, cumulative read distribution,
FRiP) before recommending a redo; an automated flag is a prompt to look, not a verdict on the experiment.

## Troubleshooting a run

| Symptom | Likely cause | Fix |
|---|---|---|
| Every IP sample INCONCLUSIVE, all rules `NA`; dataset finding "No rule could be evaluated" | `target_class` unresolved (`unknown`) so no rule set applies | leave `target_class` blank in the sheet, or give a valid class; rerun |
| Sample names are barcodes; targets all `unknown` | the meaningful names are in a lab-ID folder | `--labIdMap` or a sibling `*LabIDs*` folder; check the suggestions at the review stop |
| Mitochondrial WARN looks extreme (30-45%) | the raw share counts duplicated chrM reads (75-96% duplicates) | the rule uses the non-duplicate fraction; the raw share is informational (`mito_raw`) |
| Rerun takes as long as the first run | bin cache disabled or inputs changed | keep `<outDir>/replicates/bin_cache`; do not pass `--noCache` |
| Correlation between two groups of one target in the figures | different conditions or antibodies are drawn together | the figure footnote says so; correlations across groups are not replicate concordance |
| Ingest fails with "layout not recognised" | a non-CAB delivery without a metrics table | run `pqc_inputs.py --scanDir`, build a manifest (references/input-layouts.md, section 8) |
| Many metrics `NA` for a nf-core/ENCODE run | the metric is not in the table, or its column name is not recognised | read `column_mapping.tsv` and `unmapped_columns`; add the column to the manifest or a renamed table |
| `record_run.py` refuses to finalise | a declaration is missing, or a run file was edited | use `pqc_run.py`; never edit run files, rerun the step |

`signal_profile.tsv` already holds the fraction of signal in each sample's own peak bins (`sip`); `Stats/*.bedpe.dat` holds counts only (no coordinates), so FRiP cannot be computed from the report alone. Add FRiP upstream (BAM-based) or use `sip` as a proxy.
