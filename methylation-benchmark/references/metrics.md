# Methylation benchmark (mbench): design and metric rationale

Written 2026-12-07 for a TAPS pipeline comparison (a TwistBFX-style workflow vs nf-core/methylseq 4.2.0 on the same
reads) and as the evidence base for the reusable `methylation-benchmark` skill. Full citations: [citations.md](citations.md).

## Contents

- Scope and scenarios
- Common CpG universe
- Metric set and why
- Implementation notes
- Report
- Verification of the numbers

## Scope and scenarios

An *arm* is one way of producing methylation calls for a set of biological samples. Two scenarios share all metrics but
differ in what a difference means and how it is shown:

| | pipeline mode | protocol mode |
|---|---|---|
| What differs | processing (aligner, filters, caller) of the **same reads** | library chemistry / kit / lab on the **same biological samples** |
| Pairing | same library in both arms (SAMPLE_KEY = library) | same biological sample; replicates may differ in number |
| Expected agreement | near identical; any difference is caused by processing | biological + library noise expected; compare against replicate noise |
| Emphasis in figures | paired slope plots, per-library 2D density, Bland-Altman, discordant CpGs, profile differences | box/strip by arm, replicate reproducibility within arm, depth-matched concordance, coverage bias by context |
| Depth matching | not needed (same reads) | `--thinTo` (all vectors thinned to one mean depth before every statistic) or `--depthMatch` (extra depth-matched concordance curve) |

Arms can be more than two; pairs are (reference arm, other) when `--referenceArm` is set, else all unordered pairs.

## Common CpG universe

All arms are projected onto one reference CpG index: every CG of the primary chromosomes (hg38: 29,401,795), strands
merged (calls on the G moved to the C). Statistics use the nuclear universe chr1-22 + chrX; chrY (sex/mapping) and
chrM (organellar, usually unmethylated) are reported separately. This removes differences in what each pipeline writes
(merged vs strand-split tables, contig sets, spike contigs) and makes every number comparable.

## Metric set and why

1. **Basic statistics** (pipeline outputs, mapped to common names): reads, trimming retention, mapping rate, proper
   pairs, duplication, chrM fraction, insert size, mismatch rate, delivered depth, delivered global methylation,
   non-CpG methylation. Definitions differ between pipelines (denominators, depth definition), so the same quantities
   are also **recomputed identically** from the projected counts: mean CpG depth, fraction of CpGs >= 1/3/5/10/15/20/30x,
   depth CV and Gini (evenness), fraction within 0.5-2x mean, weighted and site-mean methylation, low/intermediate/high
   fractions, chrX/chrY depth ratios, chrM depth and methylation. Inspired by MethylBench Fig. 3 (coverage, mean
   methylation, shared CpGs per threshold) and the coverage curves of Kulkarni et al. 2026 Fig. 1b.
2. **Coverage agreement**: CpGs covered by both arms / one arm (>=1x, >=10x), Pearson of log depth, median depth ratio,
   fraction of identical calls. Liu et al. 2021 Fig. 6 (UpSet of CpGs per tool) motivated the overlap view.
3. **Site-level concordance** at CpGs >= k in both arms, k in {1,3,5,10,15,20,30}: Pearson, Spearman, **Lin's CCC**
   (agreement about the identity line, which Pearson does not test), MAE, RMSE, mean signed difference, fraction
   |delta| > 0.2. MAE/RMSE follow Kulkarni et al. 2026; the threshold curve follows MethylBench Fig. 4 (correlation
   saturates at 10-15x).
4. **Bias and discordance**: binned Bland-Altman (level-dependent bias), two-proportion z per CpG (CpGs differing
   beyond binomial sampling noise, by direction). Added beyond the papers because in pipeline mode a systematic
   direction (one pipeline calling more methylation) matters more than scatter.
5. **Methylome shape**: beta distribution at >=10x on a log scale (intermediate-value inflation; MethylBench Fig. 5).
6. **Cross-sample structure**: Pearson matrix and PCA of all sample x arm profiles at CpGs >=10x in all (MethylBench
   Fig. 6): arms should not separate more than biological groups.
7. **Replicate reproducibility within each arm** (ENCODE-style Pearson at >=10x): a pipeline or protocol that adds
   noise lowers replicate agreement even when arm-vs-arm agreement is high. **Protocol vs replicate**
   (`protocol_vs_replicate.tsv`, since 0.4.0): per arm pair and GROUP, median agreement of library pairs across arms
   and within each arm at CpGs >=10x in both (at most 9 library pairs per cell); `excess_mae` = cross MAE - mean
   within MAE and `excess_1_minus_r` = mean within r - cross r are the part of the arm difference beyond library
   noise.
8. **Genomic context** (Liu et al. 2021 Fig. 4; MethylBench Fig. 2): per class, CpG count, fraction >=10x, relative
   depth (coverage bias), methylation, and arm-vs-arm agreement. Classes are **exclusive** where they are hierarchical
   (gene structure by priority) to avoid the annotation-redundancy inflation MethylBench describes:
   - CpG island / shore 0-2 kb / shelf 2-4 kb / open sea (UCSC cpgIslandExt);
   - promoter (TSS -1 kb..+500 bp) > 5'UTR > 3'UTR > CDS > other exon > intron > upstream 1-5 kb > intergenic
     (GENCODE basic protein-coding + lncRNA transcripts);
   - RepeatMasker class (SINE, LINE, LTR, DNA, satellite, simple/low complexity, other);
   - ENCODE SCREEN V3 cCRE class (PLS, pELS, dELS, CTCF-only, DNase-H3K4me3) and CTCF-bound flag;
   - local CpG density (other CpGs within +-50 bp) and singleton vs non-singleton (+-10 bp; Liu et al. 2021).
9. **Metaprofiles** (Liu et al. 2021 Fig. 5b-c; Kulkarni et al. TSS dip): methylation and relative depth around TSS
   (+-5 kb), CGI centres (+-5 kb), CTCF-bound cCRE centres (+-2 kb) and along scaled gene bodies; plus the B - A
   difference profile, which is the informative view in pipeline mode.
10. **M-bias** per arm with each pipeline's inclusion bounds (different trimming is a common source of pipeline
    differences).
11. **Per-chromosome difference** (mapping-driven differences concentrate on chrY, chrM, acrocentric arms).

Not included (needs data the deliveries lack or is out of scope): read-level accuracy against a truth set (needs
fully methylated/unmethylated controls or a reference methylome), DMR/DMC concordance between conditions (needs a
contrast), 5hmC separation, phasing.

## Implementation notes

- Counts per CpG as uint32 `.npz` per sample x arm (~235 MB each for hg38); a 24-vector hg38 benchmark fits in ~6 GB of memory.
- Measured on hg38 (24 vectors): reference build 102 s; ingest 134 s with 12 workers (about 9 GB per worker); `all` 12.4 min, 10.3 GB peak. All random steps are seeded (20261207).
- Adapters: TwistBFX-style deliveries, nf-core/methylseq (rastair, MethylDackel, Bismark), generic MethylDackel bedGraph, Bismark cov, bedMethyl (modkit / ENCODE; nM = rint(coverage x percent / 100), so nM may differ by one read from the original count).
- Ingest sanity checks (0.4.0): likely channel-swapped counts (non-CpG methylation > 50%, or global CpG < 30% for a ROLE=sample row without a non-CpG metric) and likely 1-based coordinates (> 5% of calls on indexed chromosomes not at a reference CpG) are logged as WARNING and stored in the count metadata.
- Universe and depth (0.4.0): `--regions` intersects the nuclear universe with BED intervals; `--thinTo` thins each vector by per-CpG binomial sampling with keep fraction target / mean depth (seeded); `--pairBy group` sums the ROLE=sample libraries of each (arm, GROUP) for pairwise and context concordance. The cross-sample PCA drops the lowest-coverage vectors until >= 10,000 CpGs are shared at >=10x (`dropped_low_coverage`).
- `export-twistbfx` writes a TwistBFX-style view so `methylation-qc-evaluation` can evaluate the other arms.

## Report

`report.html` follows the CAB-aiSkills QC-evaluation dashboard style (peak-qc-evaluation core 1.0.0): the shared
`dashboard_core.css` unchanged, the inlined CAB aiSkills logo at the top of the sidebar (same placement as the shared core), and ten pages (overview; basic statistics, coverage,
concordance; genomic context, profiles; samples and replicates, chromosomes and M-bias; methods, provenance). The
benchmark has no per-sample verdicts, so the pages are drawn by `assets/dashboard_bench.js` with the core's markup and
classes, not by the verdict-based `dashboard_core.js`. Figures are the same 300-dpi PNGs as in `figures/`, embedded.

Explanations are templates (`scripts/mbench_texts.py`): one definition per metric (source, formula, unit, how to read
a difference), one "how to read it" panel per figure and table (collapsed under it) and the Methods sections. They are
filled with the run's arm names, minCov, CpG universe size and scenario, and contain no run-specific results.

## Verification of the numbers

A development-only audit script (not shipped) recomputed the basic statistics and the pairwise statistics of chosen
libraries directly from the `.npz` counts with independent numpy code and compared them with the run's tables. The
audit of the first real benchmark (2026-12-07) found two definitions to fix: the Gini coefficient capped depth at 5000 (now exact), and
beta thresholds (|diff| > 0.2, 0.2/0.8 classes) were subject to float32 rounding at exact ratios (now a 1e-6
tolerance). The dashboard also showed every non-integer table value rounded to an integer (a null decimals setting
reached `toLocaleString`); fixed in `assets/dashboard_bench.js`.
