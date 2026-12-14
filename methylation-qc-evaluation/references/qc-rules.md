# Methylation QC rules (draft)

Draft rule table for per-sample QC of DNA methylation profiling (BS-seq/WGBS/RRBS/capture, EM-seq, TAPS, Illumina 5-base) from any pipeline (CAB TwistBFX-style delivery or a manifest with Bismark, MethylDackel, Biscuit, MultiQC, Picard or Qualimap outputs). Every limit carries an evidence grade; several common cut-offs are quoted from memory and say so.

Generated from `assets/rules.json`; edit that file, not this one. The metric column names the evaluator's internal
metric; [input-contract.md](input-contract.md) shows which input columns feed it. A metric that no input provides is reported as
not assessed.

## Contents

- Evidence grades
- Verdict policy
- Rules
- Protocol overrides
- Sources and decision aids (one subsection per rule)
- References

## Evidence grades

- **A**: Published consortium data standard (ENCODE WGBS data standards, https://www.encodeproject.org/data-standards/wgbs/ and /wgbs-encode4/), retrieved 2026-11-19 (Pearson >= 0.8 at >=10x; 30X coverage definition). Lines whose source text says 'not re-verified' were stated from memory of the same page.
- **B**: Kit or method documentation retrieved 2026-11-19: NEB EM-seq FAQs (control conversion), Liu et al. 2019 Nat Biotechnol (TAPS), Illumina DRAGEN 5-base documentation, Ziller et al. 2015 (WGBS coverage). Defines what to measure and typical values, rarely a hard pass/fail value.
- **C**: CAB standard: a threshold CAB itself uses, either supplied by CAB staff (for example the 97% non-CpG conversion standard, confirmed 2026-11-19) or printed in the delivery's own STATS/metadata_summary_table_columns.md as typical values. Used as given; a line of this grade can produce a FAIL unless the rule says otherwise.
- **V**: Community or tool-default practice (Bismark/MethylDackel conventions, common ENCODE-style conversion cut-offs quoted from memory, generic bacterial controls). No consensus standard; capped at WARN.
- **L**: Lab-style default proposed with this draft. Not calibrated against CAB data; needs CAB review.
- **I**: Informational only. Reported and plotted, never changes a verdict.

## Verdict policy

- **POOR**: at least one FAIL on a rule with severity 'critical', or two or more FAILs of any severity
- **CAUTION**: exactly one non-critical FAIL, or three or more WARNs
- **ACCEPTABLE**: one or two WARNs and no FAIL; or a TAPS / 5-base sample that would be GOOD but has no judged CpG-methylated control (conversion of modified cytosines unverified)
- **GOOD**: no WARN and no FAIL, every core rule was evaluable and, for TAPS / 5-base, a CpG-methylated control was judged
- **INCONCLUSIVE**: a core rule could not be evaluated (missing metric) and nothing evaluated so far is FAIL; never GOOD on incomplete evidence

## Rules

| Id | Rule | Metric | Lines (grade) | Severity | Core | Applies (protocol; scope) |
|---|---|---|---|---|---|---|
| depth | Sequencing depth (mapped bases / target genome size) | `sequencing_depth` | warn 30 (A); fail 5 (B) | major | yes | bs,emseq,taps,5base; wgs |
| target_depth | Mean on-target coverage (Picard HsMetrics) | `target_mean_cov` | warn 50 (L); fail 20 (L) | major | yes | bs,emseq,taps,5base; targeted |
| target_on_rate | On-target base fraction (Picard PCT_SELECTED_BASES) | `target_on_rate` | warn 0.6 (L); fail 0.3 (L) | major |  | bs,emseq,taps,5base; targeted |
| target_pct_20x | Fraction of target bases at >=20X | `target_pct_20x` | warn 0.8 (L); fail 0.5 (L) | minor |  | bs,emseq,taps,5base; targeted |
| mapping_rate | Raw mapping rate (mapped / reads into mapping) | `raw_mapping_rate` | warn 70 (C); fail 50 (L) | major | yes | bs,emseq,taps,5base; wgs,targeted |
| properly_paired | Properly paired reads | `properly_paired_pct` | warn 80 (C); fail 60 (L) | minor |  | bs,emseq,taps,5base; wgs,targeted |
| duplication | Duplication rate | `duplication_rate` | warn 0.5 (C); fail 0.8 (L) | minor |  | bs,emseq,taps,5base; wgs,targeted |
| retention | Analysis-ready retention (dedup, properly paired / mapped) | `analysis_ready_retention` | warn 70 (L); fail 50 (L) | minor |  | bs,emseq,taps,5base; wgs,targeted |
| trim_retention | Reads retained after trimming | `trim_retention_pct` | warn 80 (C); fail 70 (C) | minor |  | bs,emseq,taps,5base; wgs,targeted |
| chrM | Mitochondrial read fraction | `chrM_pct` | warn 5 (C); fail 10 (C) | minor |  | bs,emseq,taps,5base; wgs,targeted |
| conversion_noncpg | Non-CpG (CHG+CHH) methylation: conversion (CAB standard: >=97%) | `noncpg_pct` | fail 3 (C) | critical | yes | bs,emseq; wgs,targeted |
| background_noncpg | Non-CpG (CHG+CHH) modified calls: false-positive background (TAPS / 5-base; not conversion) | `noncpg_pct` | fail 3 (C) | critical | yes | taps,5base; wgs,targeted |
| ctrl_unmeth_kit | Unmethylated kit control (e.g. lambda): residual methylation | `ctrl_unmeth_kit_max` | warn 1 (B); fail 2 (L) | critical |  | bs,emseq,taps,5base; wgs,targeted |
| ctrl_unmeth_generic | Unmethylated generic bacterial/phage reference (E. coli, phiX): residual methylation | `ctrl_unmeth_generic_max` | warn 2 (V); fail 5 (V) | minor |  | bs,emseq,taps,5base; wgs,targeted |
| ctrl_meth | CpG-methylated control (e.g. pUC19): methylation retained (TAPS / 5-base: modified-C conversion) | `ctrl_meth_min` | warn 95 (B); fail 85 (L) | major |  | bs,emseq,taps,5base; wgs,targeted |
| ctrl_pct | Graded methylation standards (Zymo-style amplicons): deviation from expected | `ctrl_pct_maxdev` | warn 5 (L); fail 10 (L) | major |  | bs,emseq,taps,5base; wgs,targeted |
| cpg_global | Global nuclear CpG methylation | `cpg_nuclear_pct` | outside 30-70 (WARN, C) | minor |  | bs,emseq,taps,5base; wgs |
| cpg_ge10 | Fraction of baseline CpGs covered at >=10x | `cpg_ge10_frac` | warn 0.6 (L); fail 0.3 (L) | minor |  | bs,emseq,taps,5base; wgs |
| target_cpg_10x | On-target CpGs covered at >=10x (delivered fraction of the panel's CpG reference) | `target_cpg_ge10_frac` | warn 0.9 (L); fail 0.7 (L) | major |  | bs,emseq,taps,5base; targeted |
| on_target_reads | Reads on target (on-target mapped / reads into mapping) | `on_target_read_rate` | informational | minor |  | bs,emseq,taps,5base; targeted |
| mbias | M-bias in retained read positions | `mbias_max_dev_pp` | warn 5 (L); fail 10 (L) | minor |  | bs,emseq,taps,5base; wgs,targeted |
| replicate | Replicate concordance (Pearson at CpGs >=10x in both) | `replicate_pearson` | warn 0.8 (A); fail 0.6 (L) | major |  | bs,emseq,taps,5base; wgs,targeted |
| effective_depth | Duplicate-adjusted depth | `effective_depth` | informational | minor |  | bs,emseq,taps,5base; wgs,targeted |
| insert_size | Median insert size (Picard) | `median_insert_size` | informational | minor |  | bs,emseq,taps,5base; wgs,targeted |
| at_dropout | AT dropout (Picard GC bias) | `at_dropout` | informational | minor |  | bs,emseq,taps,5base; wgs,targeted |
| gc_dropout | GC dropout (Picard GC bias) | `gc_dropout` | informational | minor |  | bs,emseq,taps,5base; wgs,targeted |
| meth_mid | CpGs with 10-90% methylation among >=10x sites | `meth_mid_frac` | informational | minor |  | bs,emseq,taps,5base; wgs,targeted |
| autosome_range | Spread of per-autosome mean CpG methylation | `autosome_range_pp` | informational | minor |  | bs,emseq,taps,5base; wgs,targeted |

## Protocol overrides

- **mapping_rate / bs**: warn 60, fail 40. Bisulfite damage lowers unique mapping; 60% is a common lower bound for directional WGBS (community practice).
- **ctrl_meth / taps, 5base**: note only. For TAPS / 5-base this is the conversion efficiency of modified cytosines, which non-CpG cytosines cannot measure; a sample without a judged methylated control is listed as not evaluated here and its verdict is capped at ACCEPTABLE.
- **mapping_rate / taps**: warn 75, fail 50. TAPS keeps unmodified cytosines, so it maps like ordinary DNA-seq (Liu 2019; Nat Commun 2021 report improved mapping vs BS).

## Sources and decision aids

### depth: Sequencing depth (mapped bases / target genome size)

- Source (A): WGBS/WGEM: ENCODE WGBS standard 30X (stated from the ENCODE page, not re-verified this session); FAIL line 5X is the lower end of the 5-15X per-sample range that Ziller et al. 2015 find sufficient for DMR work. Depth is not duplicate-adjusted; see effective_depth.
- Decision aid: Top up sequencing of the same library if complexity allows; below ~15X expect noisy single-CpG calls and use region-level analysis.

### target_depth: Mean on-target coverage (Picard HsMetrics)

- Source (L): No vendor or consortium recommendation for mean on-target coverage was found. Twist reports ~90% of target bases at >=30X for its Human Methylome Panel, but at 100-250X raw coverage, so that is capability, not a minimum. The 50X WARN and 20X FAIL lines are CAB lab defaults (grade L) that need CAB review.
- Decision aid: Check on-target rate and duplication; consider re-sequencing the capture library.

### target_on_rate: On-target base fraction (Picard PCT_SELECTED_BASES)

- Source (L): Twist reports ~95% on-target (probe specificity, vendor internal data, 5% off-bait). The 0.6 WARN and 0.3 FAIL lines are deliberately loose CAB lab defaults (grade L), not vendor recommendations; they flag failed captures, not routine variation.
- Decision aid: Inspect capture efficiency and the target BED used (a placeholder BED gives meaningless values).

### target_pct_20x: Fraction of target bases at >=20X

- Source (L): Twist reports ~90% of target bases at >=30X at 100-250X raw coverage (vendor internal data). The 0.8 WARN and 0.5 FAIL fractions at >=20X are CAB lab defaults (grade L), set below the vendor figure to allow for lower sequencing depth.
- Decision aid: Compare with mean coverage; a large gap means uneven capture.

### mapping_rate: Raw mapping rate (mapped / reads into mapping)

- Source (C): Delivery column reference: good EM-seq libraries often >70-80% (project-specific). FAIL line is a lab default. Denominator note: in spike mode raw_reads_mapped and the mapping rate count reads on the target genome only (control contigs excluded), whereas total_mapped_reads_unfiltered counts every aligned record, controls included.
- Decision aid: Check reference/contamination and conversion; low rates also follow poor conversion.

### properly_paired: Properly paired reads

- Source (C): Delivery column reference: good EM-seq libraries >80%. FAIL line is a lab default.
- Decision aid: Check insert size, adapter content and mate rescue settings.

### duplication: Duplication rate

- Source (C): Delivery column reference: >0.5 is common at high depth but reduces independent coverage. FAIL line is a lab default.
- Decision aid: Compare effective_depth; a high rate at low depth indicates low complexity (low input or over-amplification).

### retention: Analysis-ready retention (dedup, properly paired / mapped)

- Source (L): Lab-style default; the delivery gives no numeric limit.
- Decision aid: Inspect MAPQ and proper-pair filtering losses in STATS/MAPPING.

### trim_retention: Reads retained after trimming

- Source (C): Delivery column reference: loss >20-30% may indicate adapter contamination or over-trimming.
- Decision aid: Inspect STATS/FASTQC and STATS/TRIMMING for adapter dimers or poor quality.

### chrM: Mitochondrial read fraction

- Source (C): Delivery column reference: >5-10% mtDNA warrants protocol review.
- Decision aid: Check lysis/nuclei isolation; nuclear CpG metrics are unaffected but effective depth drops.

### conversion_noncpg: Non-CpG (CHG+CHH) methylation: conversion (CAB standard: >=97%)

- Source (C): CAB standard (confirmed by CAB 2026-11-19): conversion of at least 97% measured on non-CpG cytosines, i.e. non-CpG methylation of at most 3%; the 3% already allows for the small natural residual methylation of non-CpG cytosines. Bisulfite and EM-seq convert unmodified cytosines, so a non-CpG cytosine still read as C is a conversion failure; for TAPS and 5-base, which convert modified cytosines, see background_noncpg. Higher-purity limits quoted elsewhere (NEB lambda <=0.5-1%, CAB spike gate >=99%) apply to dedicated unmethylated controls, not to this genome-wide proxy. Skipped when CH_METHYLATION_EXPECTED=yes (neurons, ES cells, plants).
- Decision aid: Check the unmethylated spike-in (lambda) and CHH/CHG separately; for FFPE or low-input material consider damage-related artefacts; repeat conversion if the control agrees.

### background_noncpg: Non-CpG (CHG+CHH) modified calls: false-positive background (TAPS / 5-base; not conversion)

- Source (C): TAPS and Illumina 5-base convert modified cytosines (5mC, and 5hmC in TAPS) and leave unmodified ones as C, so non-CpG cytosines (almost all unmodified) are never conversion targets: a modified call there is a false positive (DNA damage or deamination, sequencing error, SNPs, true CH methylation) and says nothing about whether modified cytosines were converted (Liu 2019: 0.23% false-positive conversion of unmodified C; 96.5% conversion measured separately on a CpG-methylated control). Limit: the CAB 3% non-CpG standard (confirmed 2026-11-19), kept as the background ceiling. Conversion of modified cytosines is judged by ctrl_meth. Skipped when CH_METHYLATION_EXPECTED=yes (neurons, ES cells, plants).
- Decision aid: High background inflates methylation levels: check the unmethylated control (lambda), DNA damage (FFPE, low input) and CHG versus CHH; a low background does not show that conversion worked.

### ctrl_unmeth_kit: Unmethylated kit control (e.g. lambda): residual methylation

- Source (B): NEB EM-seq FAQ: unmethylated lambda reads <=0.5% methylated (200 ng) and <=1% (0.1 ng input), i.e. 99-99.5% conversion. TAPS: 0.23% of unmodified C converted (Liu 2019). The 2% FAIL line is a lab default (ENCODE-style >=98% conversion, quoted from memory). The CAB internal spike-in QC defaults uses lambda conversion >=0.99 (ideal >=0.995), consistent with the WARN line. Dedicated controls are held to a stricter limit than the 97% genome-wide non-CpG standard.
- Decision aid: Repeat conversion or exclude the sample from methylation-level conclusions; confirm control coverage and unique mapping.

### ctrl_unmeth_generic: Unmethylated generic bacterial/phage reference (E. coli, phiX): residual methylation

- Source (V): Unmethylated at CpG by biology, but reads on non-kit references may include mismapped human reads; community practice, capped at WARN.
- Decision aid: Check coverage and MAPQ of the control reads; compare with the kit control before suspecting conversion.

### ctrl_meth: CpG-methylated control (e.g. pUC19): methylation retained (TAPS / 5-base: modified-C conversion)

- Source (B): NEB EM-seq FAQ: CpG-methylated pUC19 reads 96-98% (100% is not expected); TAPS: 96.5% of mC converted on CpG-methylated lambda (Liu 2019). DRAGEN 5-base: a high methylated-control value indicates good quality (no number published). The 85% FAIL line is the acceptable-retention default of the CAB internal spike-in QC defaults (lab SOP default, grade L).
- Decision aid: Low values mean protection/oxidation or 5mC detection is incomplete; do not trust absolute methylation levels.

### ctrl_pct: Graded methylation standards (Zymo-style amplicons): deviation from expected

- Source (L): Lab-style default for percent-methylated standards whose expected value is encoded in the contig name or controls table.
- Decision aid: Inspect the per-control table for the amplicon that deviates.

### cpg_global: Global nuclear CpG methylation

- Source (C): Delivery column reference: human somatic cells often 30-70% (DRAGEN 5-base documentation: 40-60%). Range can be set per sample (EXPECTED_CPG_MIN/MAX). WARN only: biology, not a technical fault.
- Decision aid: Compare with the tissue/cell type; extreme values with good conversion are biology, with poor conversion they are not.

### cpg_ge10: Fraction of baseline CpGs covered at >=10x

- Source (L): Lab-style default. Baseline ('1') = all CpGs of the reference genome (hg19, hg38, mm10 or mm39 counts in assets/reference_cpg_counts.json; doubled for strand-split tables). With a relative baseline (custom panel, unknown genome, chromosome subset) the fraction is shown but not judged.
- Decision aid: Compare with depth and duplication; low fractions at adequate depth mean uneven coverage.

### target_cpg_10x: On-target CpGs covered at >=10x (delivered fraction of the panel's CpG reference)

- Source (L): Lab-style default for capture panels. The fraction comes from the delivery's own cpg_coverage_min10x (denominator: on_target_cpg_reference_count of the panel). No consortium standard.
- Decision aid: Compare with mean target coverage and duplication; low fractions at good mean coverage mean uneven capture or dropout in GC-extreme regions.

### on_target_reads: Reads on target (on-target mapped / reads into mapping)

- Source (I): Informational: delivered raw_mapping_rate_onTarget.

### mbias: M-bias in retained read positions

- Source (L): Largest deviation (percentage points) of any retained read position from the read's interior median methylation. Bismark/MethylDackel and DRAGEN documentation say methylation should be flat along the read, first/last ~10 bases often uneven (hence trimming). Numeric limits are lab defaults.
- Decision aid: Widen the trim bounds (MethylDackel --OT/--OB) and re-extract; residual bias distorts CpG calls near read ends.

### replicate: Replicate concordance (Pearson at CpGs >=10x in both)

- Source (A): ENCODE WGBS: Pearson correlation >=0.8 for sites with >=10X coverage between replicates (retrieved 2026-11-19). FAIL line is a lab default. Computed here from the delivered CpG tables.
- Decision aid: With two replicates the atypical one cannot be named from this number; check depth, conversion and M-bias of both.

### effective_depth: Duplicate-adjusted depth

- Source (I): Informational.

### insert_size: Median insert size (Picard)

- Source (I): Informational: bisulfite fragments are shorter than EM-seq/TAPS/5-base fragments because of chemical damage.

### at_dropout: AT dropout (Picard GC bias)

- Source (I): Informational: bisulfite libraries show AT-biased coverage; compare protocols, not a limit.

### gc_dropout: GC dropout (Picard GC bias)

- Source (I): Informational.

### meth_mid: CpGs with 10-90% methylation among >=10x sites

- Source (I): Informational: human somatic methylomes are bimodal; a large middle fraction can reflect heterogeneity or poor conversion.

### autosome_range: Spread of per-autosome mean CpG methylation

- Source (I): Informational: autosomes of one genome have similar mean methylation; a large spread suggests copy-number or technical effects.

## References

- ENCODE WGBS Data Standards and Processing Pipeline <https://www.encodeproject.org/data-standards/wgbs/> (retrieved; Pearson >=0.8 between replicates at >=10X CpGs; 30X coverage definition.)
- ENCODE WGBS Data Standards and gemBS-based Pipeline <https://www.encodeproject.org/data-standards/wgbs-encode4/> (retrieved; Same 0.8 Pearson standard; lambda used for conversion statistics; no numeric conversion cut-off found in the retrieved text.)
- NEB: control DNA conversion levels in EM-seq / EM-seq v2 kits <https://www.neb.com/en/faqs/what-levels-of-conversion-are-typical-with-the-control-dnas-supplied-in-the-em-seq-kit> (retrieved; Unmethylated lambda <=0.5% (200 ng) / <=1% (0.1 ng); CpG-methylated pUC19 96-98%; >=5,000 read pairs on lambda and >=500 on pUC19 suggested.)
- Liu et al. 2019, Bisulfite-free direct detection of 5mC and 5hmC at base resolution (TAPS) <https://www.nature.com/articles/s41587-019-0041-2> (retrieved; 0.23% conversion of unmodified C; 96.5% conversion of methylated C on CpG-methylated lambda.)
- Illumina DRAGEN 5-base Prep and methylation QC <https://help.dragen.illumina.com/dragen-v4.5/product-guides/dragen-v4.5/dragen-5-base/dragen-5base-pipeline> (retrieved; Lambda (unmethylated) and pUC19 (methylated) controls; global CpG 40-60%; M-bias first/last ~10 bases uneven; no numeric pass/fail.)
- Ziller et al. 2015, Coverage recommendations for methylation analysis by WGBS <https://pmc.ncbi.nlm.nih.gov/articles/PMC4344394/> (retrieved; 5-15X per sample depending on the analysis strategy.)
- CAB TwistBFX delivery: STATS/metadata_summary_table_columns.md (retrieved; Typical thresholds per column (mapping >70-80%, proper pairs >80%, chrM >5-10%, duplication >0.5, global CpG 30-70%).)
- CAB internal spike-in QC defaults (lab conversion-threshold catalog, not public) (retrieved; lambda conversion >=0.99 (ideal >=0.995); methylated spike retention >=0.85 (ideal >=0.90); non-CpG CHH <=0.01 (ideal <=0.005); 'verify lab SOP'.)
- Twist Human Methylome Panel product sheet / AACR 2023 poster (vendor-reported) <https://www.twistbioscience.com/products/ngs/fixed-panels/human-methylome-panel> (retrieved; Vendor internal data (Picard): ~90% of target bases at >=30X, ~95% on-target (probe specificity), ~5% off-bait, fold-80 1.54, all at 100-250X raw coverage. Describes what the panel can achieve, not a recommended minimum mean coverage.)
