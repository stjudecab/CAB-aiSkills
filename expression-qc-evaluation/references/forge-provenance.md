# Forge provenance

Why the workflow and thresholds were chosen when the skill was first drafted with `skill-forge` (version 0.2.0, packaging
standalone, coverage decision "novel"), updated for the public CAB-aiSkills release (0.4.0). It records evidence, not proof
that every scenario was observed. Project-specific run names were removed; the CAB observations come from one internal
CAB Automapper delivery (23 samples, 10 replicate groups) that is not distributed.

## Contents

- [Evidence](#evidence)
- [Assumptions](#assumptions)
- [Open questions](#open-questions)

## Evidence

- **ev-user-001** (user request): an expression-data analogue of the peak QC skill with graded rules, per-sample status, a
  human-readable report with interactive figures, non-overlapping labels on static figures, an optional RSeQC strandedness
  check and further critical RNA-seq QC metrics. Extended in 0.4.0: accept outputs from any pipeline with only a slight
  preference for the CAB layout.
- **ev-doc-peakqc-001** (existing skill, `peak-qc-evaluation`): evidence-graded thresholds, the POOR/CAUTION/ACCEPTABLE/
  GOOD/INCONCLUSIVE policy, a reviewed sample-sheet gate, the dashboard layout, Okabe-Ito palette and label repulsion.
- **ev-obs-001** (observed): the CAB Automapper `.report` holds a markdown table with one row per sample and a SAMPLE column
  (STATUS, MAPPED %, DUPLICATION %, FORWARD/REVERSE_STRANDED %, BASE_* fractions, READS_RAW, READS_MAPPED).
- **ev-obs-002** (observed): the RSEM gene count table (geneID, geneSymbol, bioType, annotationLevel, samples) supports
  library size, detection at a common depth, quantified fraction, mitochondrial and biotype shares, RLE and Spearman.
- **ev-obs-003** (observed, CAB delivery): 11 GOOD, 8 ACCEPTABLE, 4 CAUTION on 23 samples; the CAB criteria reproduced the
  Automapper STATUS column for all 23 samples; replicate Spearman 0.95-0.99; knockdown -1.2 to -3.1 log2 for four targets.
- **ev-doc-encode-001** (ENCODE bulk RNA-seq standards, retrieved 2026-11-18): 30 M aligned reads per replicate; gene-level
  Spearman above 0.9 isogenic and above 0.8 anisogenic.
- **ev-user-002** (CAB-supplied criteria): READS_RAW >= 90 M, READS_MAPPED >= 60 M, BASE_RIBOSOMAL <= 15%, DUPLICATION <= 50%,
  REVERSE_STRANDED >= 75% pass; otherwise WARNING.
- **ev-doc-gtex-001** (PanKbase standards adopted from GTEx, retrieved 2026-11-18): more than 10 M aligned reads or pairs;
  mapping rate above 0.2; intergenic and rRNA rates below 0.3; replicate Spearman 0.9/0.8; no cutoff for duplication,
  strandedness or exonic fraction.
- **ev-doc-nfcore-001** (nf-core/rnaseq documentation): stranded at 0.8, unstranded within 0.1 (pipeline default).
- **ev-doc-community-001** (low confidence, community guides): rRNA above 10%, mitochondrial above 20%, duplication 30-60%
  common, mapping above 70% expected; rules of thumb only (grade V).
- **ev-doc-rseqc-001** (RSeQC documentation): infer_experiment fractions near 0.5/0.5 mean unstranded; single-end orientation
  labels differ between sources; no verified TIN threshold.
- **ev-design-040** (0.4.0 design): column names of nf-core/rnaseq, MultiQC (general statistics prefix and per-tool tables),
  STAR `Log.final.out`, Salmon `meta_info.json`/`lib_format_counts.json`, Picard, RSeQC, Qualimap and RNA-SeQC were encoded
  from the tools' documented output formats; they were exercised on synthetic fixtures only, because no non-CAB delivery
  was available.

## Assumptions

- The Automapper STATUS column reflects that pipeline's own rules; it is cross-checked against the CAB criteria and never
  used as a verdict.
- Expected strandedness, replicate groups and knockdown targets come from the sample sheet, never from the data.
- CAB raw/mapped-read criteria are house rules for CAB deliveries; they are not applied to other pipelines by default
  because read-count units and depth expectations differ.
- Metrics from different tools (base-level vs tag-level composition, genome vs transcriptome mapping rate) are treated as
  the same canonical metric only when they measure the same quantity; the source is always shown.
- REPLICATE_TYPE defaults to isogenic.

## Open questions

- Calibrate the grade-L lines (duplication FAIL 90%, intergenic WARN, exonic, detection, quantified fraction, RLE, PCA
  outlier, RSeQC agreement, knockdown) on runs with known good and bad samples.
- Validate the synonym table on real nf-core/rnaseq, MultiQC and RNA-SeQC outputs (especially MultiQC column names across
  MultiQC versions) and extend it from those runs.
- Confirm the RSeQC single-end orientation labels against the RSeQC manual; add a TIN threshold only from a cited source.
- Real-browser check of the interactive dashboard on generic-layout runs.
