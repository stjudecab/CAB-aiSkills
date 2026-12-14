# Forge Provenance

This reference records why the workflow was proposed when the skill was generated with `skill-forge`
(0.1.0, 2026-12-07). It is not proof that every documented scenario has been observed. Private run
identifiers and paths of the original development data were removed for publication.

## Decision

- Operation: `create`; coverage decision: `novel`.
- License/copy decision: code was authored for this skill; public tools and annotations are declared,
  not vendored.

## Evidence (summarized)

- **User request** (user confirmed): run per-sample methylation QC on two processings of the same TAPS
  libraries, then compare all statistics between them in detail and reusably: basic statistics,
  publication-ready figures and genomic-context analyses (CpG islands and surroundings, promoters, other
  features); cover both the same reads processed by different pipelines and the same samples profiled with
  different protocols. Three papers were supplied as inspiration, not templates.
- **Kulkarni et al. 2026, Nat Commun** (documented): per-tool CpG coverage curves, Pearson, MAE and RMSE
  against a reference, methylation dip at the TSS.
- **Liu, Rosikiewicz et al. 2021, Genome Biol 22:295** (documented): context-resolved evaluation —
  singleton vs non-singleton CpGs, gene structure, CGI/shore/shelf, CpG density, repeat classes, TSS and
  CTCF metaprofiles, overlap of CpGs called per tool.
- **MethylBench preprint (bioRxiv 2026.04.28.721268v2)** (documented): coverage and methylation per method,
  shared CpGs per coverage filter, correlation versus coverage threshold (saturating at 10-15x), beta
  densities, PCA; warns that overlapping annotations inflate context statistics.
- **Observed development run** (observed): 12 TAPS libraries (including two control libraries) processed
  by a TwistBFX-style workflow (bwa-meth, MethylDackel merged-strand bedGraph) and nf-core/methylseq 4.2.0
  `--taps` (rastair per-strand calls, samtools stats, Picard, Trim Galore); full hg38 benchmark
  (29.4M reference CpGs, 24 sample x arm vectors): per-library r ~0.997 and MAE ~0.008 at >=10x; tables,
  figures and the HTML report produced.
- **Tests** (observed): unit and end-to-end tests on a synthetic genome with two arms in different formats
  (strand-split bedGraph, Bismark cov), both modes and depth matching, plus dashboard checks.
- **Environment** (observed): a clean conda-forge + bioconda prefix built from `environment.yml`; the tests
  pass there.
- **QC skill handoff** (existing skill): `methylation-qc-evaluation` reads TwistBFX-style deliveries only;
  `export-twistbfx` produced such a view of the nf-core delivery so both arms were judged by the same rules.

## Assumptions

- In pipeline mode SAMPLE_KEY pairs by library ID, valid when both arms processed the same FASTQs.
- Context classes are exclusive by priority; overlapping definitions (for example promoter vs CGI) are
  separate context families, not combined.
- Without a truth set the benchmark measures agreement, bias and coverage, not accuracy.

## Proposed steps awaiting approval

None.

## Open questions (non-blocking)

- **uq-002**: add an accuracy mode against a truth set (fully methylated/unmethylated standards or a
  reference methylome, for example a `--truth <TRUTH_COUNTS.npz>` input) and DMR-level concordance between
  conditions. Needs truth data and design decisions.
- **uq-003**: validate protocol mode on a real protocol comparison (for example EM-seq vs WGBS of the same
  samples); only synthetic tests and a pipeline-mode run exist so far.
- **uq-004**: control-library methylation expectations depend on the kit; take them from the library-prep
  documentation.

## Related skills

- `methylation-qc-evaluation`: per-sample QC verdicts and replicate concordance within one delivery; no
  cross-arm comparison, genomic context or profiles (handoff compatible).
- Differential methylation and region-annotation workflows answer different questions (not a method comparison).
