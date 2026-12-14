# Replicate reproducibility: methods, calibration, limits

Implemented in `scripts/pqc_replicates.py` and `scripts/pqc_peaks.py`. It generalises a manual replicate-validation procedure
used in the lab (bigWig bin PCA/correlation with deepTools, peak counts, reproducible peaks) so that it runs on any peak-based protocol.

## Signal comparison

1. **Bins.** Mean signal per bin with uncovered bases counted as 0 (pyBigWig `sum` divided by the bin width; a plain `mean` would average only the covered bases of a partly covered bin). Non-overlapping fixed-width bins on the numbered autosomes plus X (chrY, chrM and unplaced contigs are
   excluded: sex differences, copy number and mappability distort between-sample correlation). Default width by assay
   class: 500 bp for TF and ATAC, 1,500 bp for narrow histone marks (the width used in the lab's manual validations), 5,000 bp
   for broad marks. The last partial bin of each chromosome is dropped. Bins without a bigWig record carry no coverage
   and are 0; their fraction is reported per sample.
2. **Speed.** A whole-genome pass takes about 100 s per sample for an 880 MB bigWig at 1,500 bp, on a network file system.
   `--genomeFraction 0.1-0.25` reads a random subset of 1-Mb blocks (seeded; the seed is recorded) and is statistically
   fair; use `--threads` for parallel reading and submit large jobs to a batch scheduler.
3. **Bin sets.**
   - `genomewide`: bins with signal in at least one sample of the compared set (comparable with deepTools
     `multiBigwigSummary` followed by `plotCorrelation`).
   - `peak_bins`: bins overlapping the union of the called peaks of the target's IP samples. More sensitive to enrichment
     failure, but also less calibrated; it is only used when at least `minPeakBins` (200) bins qualify.
4. **Statistics.** Spearman (rank, the verdict statistic), Pearson on log2(x + p) and Pearson on raw values (for comparison with
   deepTools, whose default is raw). The pseudocount p is 10% of the median positive bin value over all samples. PCA is
   computed on centred log2 signal by SVD.
5. **Sparsity guard.** If the median fraction of non-zero bins among the members is below `minNonzeroFraction` (10%) the band
   of that bin set is **NA, not LOW**: with a handful of reads per bin, correlation measures sampling noise. Reference
   values: ChIP-seq 0.95-0.99; CUT&RUN with 30 M fragments 0.71-0.87; a 0.4 M-read ATAC test set about 0.004.

## Verdict per replicate group

- Spearman bands (grade L): HIGH >= 0.7, MODERATE 0.4-0.7, LOW < 0.4. The verdict uses the **better** band of the two bin
  sets, so a group is DISCORDANT only when replicates disagree in both views.
- **Outliers** (three or more replicates only): a replicate is an outlier if its mean Spearman to its peers is at least 0.2
  below the median Spearman of the other replicates, in either bin set. An outlier whose mean Spearman is below 0.25 is a
  FAIL for that sample, otherwise a WARN. When outliers exist, the remaining replicates are judged on their own and the group
  is OUTLIER_PRESENT if they are concordant or moderate.
- **Control contrast:** if replicates are no more similar to each other than to their matched control (median Spearman within
  0.05), the group is DISCORDANT: the enrichment is not reproducible.
- **Condition contrast:** replicates no more similar to each other than to other conditions of the same target produces a note
  (not a verdict change): either the conditions barely differ for this target or replicate variability exceeds the effect.
- **Two replicates:** the odd one cannot be named. The note says so and asks for a third replicate or a locus check.

## Peak comparison

Per replicate pair: peak counts and their ratio, the fraction of each set overlapping the other (at least 1 bp), base-pair
Jaccard, and the overlap of the top-N peaks by score (N = the smaller peak count, capped at 20,000; narrowPeak -log10 p
or the SICER/BED score) which removes most of the dependence on caller sensitivity. HIGH >= 0.6, MODERATE 0.3-0.6 (grade L).
Per target and condition with two or more IP peak files: reproducible peaks from ChIP-R (Newell et al., bioRxiv 2020), run
through the reproducible-peaks skill (`scripts/pqc_chipr.py`). Replicates are never pooled across targets or conditions, and
controls are excluded. The default minimum number of supporting replicates is M-1; the optimal set and the counts are in
`replicates/chipr/<target>.<condition>/` and `replicates/chipr_groups.tsv`. If ChIP-R or the skill script is missing, the report
says NOT RUN with the reason.

## Calibration against the lab's own decisions

| Dataset | Evidence | Lab decision | This skill |
|---|---|---|---|
| BRD4 ChIP-seq, lymphoblastoid cell line, 15 samples (internal validation set) | deepTools genome-wide Spearman, 1,500 bp: accepted pairs 0.43-0.74 | kept 8 samples | none flagged by correlation or context |
| same | excluded for extremely low correlation: 0.09-0.15 against all others (samples A, B) | excluded | both FAIL as replicate outliers (mean Spearman 0.14, 0.17; peak-bin about 0.05) |
| same | excluded for < ~1 k peaks (samples A-E) | excluded | all five flagged on peak count (WARN or FAIL) and rated CAUTION or POOR overall (three POOR, two CAUTION, once replicate and context findings are added) |
| same | excluded for ChromHMM mismatch (samples A-D) | excluded | the same four FAIL; sample E is a borderline WARN (27% in depleted states vs limit 25%) |
| H3K27me3, two DMSO replicates, different batches | deepTools Spearman 0.7335, Pearson 0.5069 | accepted | this skill, full genome (final code): Spearman 0.741 (0.728-0.735 in the prototype). Raw Pearson is 0.60 here versus 0.51 in deepTools: deepTools averages only the covered bases of a partly covered bin, which inflates edge bins; this skill divides the covered-base sum by the bin width (uncovered bases are 0). Verdicts use Spearman |
| DHX9 (two DMSO replicates) | deepTools Spearman 0.58 | accepted | not re-run; 0.58 falls in the MODERATE band by construction |

This is validation against past manual decisions on one cell line (a lymphoblastoid line; the GM12878 Roadmap model was used for context) and mostly ChIP-seq. It has not been
validated on CUT&Tag, on ATAC with real depth, or on other organisms.

## Limitations

- Not an IDR. IDR and the ENCODE rescue and self-consistency ratios need pseudoreplicates from BAMs; run the
  `reproducible-peaks` skill (ChIP-R) or an IDR pipeline when a statistical reproducible set is required.
- Correlations depend on the normalisation of the supplied bigWigs. Spearman is unaffected by global scaling; raw Pearson
  is not. For hybrid spike-in data choose `--coverageSet` deliberately.
- With no matching control in the data, the IP-versus-control contrast is not available.
- bigWigs built with different bin-level processing (different mappability filters, different fragment extension) are not
  comparable; all samples of one target should come from the same pipeline version.
- Bin sizes are a trade-off: wide bins smooth broad domains, narrow bins amplify noise at low depth.

## Reuse and figure notes (added 0.1.1)

Per-sample bin vectors are cached (`replicates/bin_cache`), keyed by bigWig path, mtime, size, bin width and block plan (seed and genome fraction change the plan), so reruns that change only metadata or thresholds are fast. When several replicate groups of one target are drawn together (different conditions or antibodies), the PCA and heatmap carry a footnote: correlations between groups are not replicate concordance. Samples with fewer non-zero bins than `minNonzeroFraction` are named in the footnote.
