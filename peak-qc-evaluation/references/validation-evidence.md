# Validation evidence and known gaps

The real-data checks below were run on 2026-11-04 on an institutional HPC cluster, in a shared environment (Python
3.10.19, numpy 2.2.6, pandas 2.3.3, scipy 1.15.2, matplotlib 3.8.4, pyBigWig 0.3.25). The datasets are internal and not
redistributed, so they are described rather than named. The synthetic tests ship with the skill.

## What was tested

| Test | Data | Result |
|---|---|---|
| Unit and integration tests | synthetic bigWigs, reports and pipeline layouts (`tests/test_pqc.py`, `tests/test_pqc_inputs_universal.py`; 99 tests in 0.6.0) | all pass: schema generations, dangling links, rule tiers, verdict policy, outlier logic, review gate, end-to-end run with a signal-discordant replicate, frozen dashboard core hashes |
| Universal inputs (0.6.0) | synthetic nf-core/chipseq-like tree (MultiQC general statistics, MACS2 narrowPeak, bigWigs, manifest) and a hand-made CUT&RUN SEACR set with a CSV metrics table (`tests/fixtures/`) | CAB layouts still detected; manifest, metrics-table and discovery routes; MultiQC header mapping; Picard fraction and FRiP percent conversion; malformed manifests fail with exit 2; missing metrics never give GOOD/ACCEPTABLE; gzip peaks read |
| CAB standard report ingest and assessment | ChIP-seq report with 16 IPs and 2 inputs | 18 samples read, 16 with peaks, all 18 with bigWigs; H4K16ac (143 and 110 peaks at ~100 M fragments) rated CAUTION, the other histone samples GOOD or ACCEPTABLE |
| CAB PeakQC ingest | two small test deliveries (new and legacy summary schema) | both read; toy depth (3.8 M fragments) correctly gives POOR (critical depth) |
| CUT&RUN report | 8 H3K27ac samples | read with `.CRall.bw`; replicate groups inferred correctly from names; GOOD (22-34 M fragments, 15-26% duplicates) |
| ATAC report | 2 conditions x 2 replicates, small test set | read with `.free_macs2` peaks and `.free.bw`; depth FAIL (0.4 M reads); signal correlation correctly declared uninformative (0.4% non-zero bins), peak overlap HIGH |
| Replicate analysis vs the lab's deepTools | H3K27me3 pair, whole genome, 1,500 bp | Spearman 0.741 vs 0.7335 (prototype 0.728-0.735); raw Pearson 0.60 vs 0.5069 because of the deliberate zero-fill of partly covered bins (see replicate-reproducibility.md) |
| Decision replay on BRD4 (15 samples) | internal BRD4 ChIP-seq validation set | the lab's exclusions are reproduced (see `replicate-reproducibility.md`); none of the 8 accepted samples is flagged on correlation, peaks or chromatin context |
| Chromatin context | Roadmap E116 (GM12878, hg38), BRD4 and 8 histone marks | 4/4 lab-flagged BRD4 samples FAIL, 8/8 accepted PASS; all 16 deep histone samples PASS after class-specific limits |

## Known gaps (state them when asked)

1. CUT&Tag, ATAC with realistic depth, and organisms other than human were not run on real data. The CUT&RUN and ATAC checks above used
   small test reports; their thresholds are grade V/L or A-from-ENCODE but unvalidated against lab decisions.
2. Calibrated bands (Spearman 0.7/0.4, outlier delta 0.2, outlier FAIL below 0.25, context limits, peak floor 1,000/300) come from one lab,
   mainly lymphoblastoid ChIP-seq. They are grade L and editable in `assets/thresholds.json`.
3. NRF, PBC1, PBC2 and TSS enrichment are not present in either CAB layout; they are evaluated only when supplied in a manifest or metrics
   table (for example copied from ENCODE `qc.json`).
4. Whether "reads" in the CAB report mean reads or fragments for paired-end data was not verified.
5. The skill was not run on a large (> 40 samples) dataset; whole-genome bigWig reading is the cost driver.
6. Online verification covered the three ENCODE standards pages and the NSC/RSC thresholds; see `citations.md`.
7. Universal inputs (0.6.0) were tested on synthetic layouts only: real nf-core, ENCODE and MultiQC exports of other versions may use
   other directory or column names. Check `column_mapping.tsv` and `metrics_missing` on the first run of a new pipeline, and add synonyms
   with a test when needed.

## Independent code review (2026-11-04)

A fresh reviewer who had not seen the design read the scripts and tried to break them with small reproducible inputs. It reported 15 defects; all were fixed and have regression tests (`ReviewRegressionTests`):

1. NRF/PBC rules applied to CUT&RUN, CUT&Tag and controls (triple counting of duplicates, grade-A FAILs where the standard does not exist): now ChIP and ATAC only.
2. A replicate with an all-zero bigWig (undefined correlations) was never flagged: now an outlier with "no signal".
3. An undefined signal-concentration delta passed the rule: now NA.
4. `_M` (millions) columns were not converted and a "values below 10,000 mean millions" heuristic could mis-scale tiny runs: conversion is by column suffix only; fractional alignment rates are rejected.
5. Bare numbers in names (time points, doses) were taken as replicate labels: only a number right before `IP` is.
6. Two replicates that each disagreed with a third were both flagged while the group was CONCORDANT: only the worst candidate is flagged.
7. Partly covered bins were averaged over covered bases only: now zero-filled (differs from deepTools raw Pearson; documented).
8. Expected-group enrichment was an unweighted mean (a group without peaks lowered it): now weighted by peak share.
9. Peer flags counted towards dataset-level "systematic" findings: excluded.
10. The ATAC peak-count rule claimed grade A for a quantity ENCODE defines on another object: now grade L, soft reference.
11. Single-sample fraction-versus-percent check did not fire: now an error for alignment rate, a warning for duplicates.
12. `H2A.Z` and `H2Bub` could never match: now classified.
13. A very small `--genomeFraction` selected no block and crashed: at least one block is kept.
14. Touching half-open peaks counted as shared support: now separate regions.
15. Non-default DataFrame index in the context stage, and `include=no` samples still being assessed: both fixed.

Three behaviours noted by the reviewer remain by design and are documented: a signal-concentration delta of exactly 0 passes (text now says "below 0"); the robust z-score is 0 when the MAD is 0 (a lone deviant replicate then needs the correlation rule); `--acceptInferred` allows inferred groups (recorded in the provenance).
