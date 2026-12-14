# Forge provenance

Why the workflow looks the way it does, and which questions are still open. This is design history, not proof that every
scenario has been observed. Run-level provenance comes from `scripts/record_run.py` (see
[runtime-reproducibility.md](runtime-reproducibility.md)).

## Contents

- Decision
- Evidence used for the design
- Assumptions
- Open questions

## Decision

- Created with `skill-forge` (version 0.1.0, 2026-11-19) as a standalone skill; ported to CAB-aiSkills as version 0.3.0
  (2026-12-14), where the pipeline-agnostic manifest / metrics-table route and the report logo were added; 0.4.0 (2026-12-14) derives
  CHG / CHH from bedGraphs and flags outlying unjudged controls. 0.5.0 (2026-12-14) separates the TAPS / 5-base non-CpG
  background from conversion, which is judged on a methylated control.
- All code was written for this skill by the author and is bundled; public tools (numpy, pandas, matplotlib, pytest) are
  declared in `requirements.txt` / `environment.yml`, not vendored. Gap-filling tools (MethylDackel, Bismark, Picard,
  samtools) are only named in the evidence inventory and never run by the skill.

## Evidence used for the design

- **User request**: a QC evaluation skill for DNA methylation sequencing (targeted or whole-genome bisulfite, EM-seq, TAPS,
  Illumina 5-base) built like the CAB peak and expression QC evaluation skills: evidence-graded rules, per-sample verdicts,
  evidence inventory, interactive report.
- **Sibling skills** `expression-qc-evaluation` and `peak-qc-evaluation`: evidence grades A/B/C/V/L/I, grade V capped at WARN,
  grade I informational, verdict vocabulary, replicate rules that never name an outlier from two samples, shared dashboard core.
- **Observed deliveries** (CAB TwistBFX-style layout): a public WGBS + EM-seq dataset of NA12878 (GEO GSE208549, two replicates
  each) and an in-house targeted EM-seq run. They fixed the summary-table columns, the spike-in table, the processed CpG
  tables (strand-merged, two-base rows), the MethylDackel M-bias tables and logs, and the Picard outputs read by the
  TwistBFX route. In the WGBS libraries lambda read ~97% and pUC19 ~0.07% methylated, the reverse of the NEB EM-seq
  convention, which is why control expectations are never guessed.
- **Documented standards** (all in `assets/rules.json` with grades and URLs): ENCODE WGBS standards (replicate Pearson >= 0.8
  at CpGs with >= 10 reads; 30X coverage), NEB EM-seq control FAQ (lambda <= 0.5-1% methylated, pUC19 96-98%), Liu et al. 2019
  TAPS conversion rates, Illumina DRAGEN 5-base QC notes, Ziller et al. 2015 coverage recommendations, Twist Human Methylome
  Panel vendor figures.
- **CAB standard** (user-confirmed 2026-11-19): conversion of at least 97% measured on non-CpG cytosines (non-CpG methylation
  <= 3%), which already allows for natural residual methylation.
- **Pipeline-agnostic inputs** (port, 2026-12-14): Bismark alignment, deduplication, splitting and M-bias report formats,
  MethylDackel bedGraph and M-bias tables, Biscuit CpG BED, Qualimap `genome_results.txt`, Picard metrics files and MultiQC
  general-statistics column names. No non-TwistBFX delivery was available, so this route is covered by synthetic fixtures
  (`tests/fixtures/`) only.

## Assumptions

- Percent methylation is oriented as percent modified unless `INVERTED=yes`.
- Reference CpG counts (`assets/reference_cpg_counts.json`) count CG dinucleotides on the forward strand of chr1..N, X, Y of
  hg19, hg38, mm10 and mm39 (counted 2026-11-19 with `scripts/mqc_refcount.py`).
- The 30X depth line is quoted from the ENCODE page from memory and is marked "not re-verified" in `rules.json`.
- Bismark M-bias tables pool both strands; their retained positions come from the extractor's `--ignore` options printed in
  the splitting report. Qualimap's mapped-read percentage is not used (it usually runs on mapped-only BAMs).
- When only CHG and CHH percentages are given (no counts), non-CpG methylation is the higher of the two, a conservative
  stand-in for the count-weighted value.

## Open questions

- Calibrate the grade-L lines (FAIL lines for mapping, retention, controls, M-bias, CpG coverage fraction, target metrics)
  against known good and bad runs.
- Validate TAPS and Illumina 5-base behaviour (INVERTED handling, thresholds) on real data; only synthetic tests exist.
- Validate the manifest route on real nf-core/methylseq (Bismark and bwa-meth), Biscuit and MultiQC outputs.
- Per-read non-conversion, genomic-context geography and SNP identity checks are listed as missing evidence with the command
  that fills them; implementing them needs BAM-scale runs, annotation BEDs and reference genotypes.
