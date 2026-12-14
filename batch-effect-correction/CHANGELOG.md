# Changelog

## 2026-12-14 — 0.3.0

- Ported to CAB-aiSkills (renamed from `batch-effect-correction-std`); license CC BY-NC-SA 4.0, `metadata.author` added.
- Environment consolidated to one conda `environment.yml` (Python + R) built once by `scripts/ensure_env.sh` under
  `~/.cache/cursor-skills/batch-effect-correction/conda-env/`; added `skill_env.py` (auto-bootstrap) and
  `run_with_skill_env.sh`. Removed `environment-python.yml`, `environment-r.yml`, `python-requirement.txt`;
  `requirements.txt` is now the documented Python-only alternative.
- Pinned `inmoose==0.9.1` and `bioconductor-sva>=3.50`: an unconstrained solve picked a 2015 sva build that does not load on R 4.
- `batch_correct.py`: InMoose preferred over pyComBat (maintained successor); ComBat-Seq now calls the current
  `pycombat_seq(covar_mod=...)` API (the old `group=`/`full_mod=` arguments no longer exist), with `--full-mod` mapped to
  a group covariate like `sva::ComBat_seq(full_mod=TRUE)`; count outputs written as integers; fail fast on non-finite
  values and non-integer counts for ComBat-Seq; logging to `<outputDir>/logs/batch_correct.log` (new `--outputDir` flag);
  confounding warning; helper functions renamed without leading underscores; copyright header.
- `batch_correct.R`: fixed option parsing (hyphenated option names were read as NULL, so `--id-column`,
  `--design-format`, column flags and `--no-log-transform` did not work); fixed undefined variable in the
  missing-sample warning; subsets with missing samples are corrected on the overlapping samples instead of skipped;
  single-level groups no longer break the design matrix; non-finite checks; prints R/sva/limma versions; `--inplace`
  help no longer promises a backup.
- Python ComBat-Seq output verified identical to R `sva::ComBat_seq` (reduced and full model) on bundled data.
- Added synthetic examples (`synthetic_counts.tsv`, `sample_metadata.tsv`, `positional_design.tsv`), pytest suite,
  `references/citations.md`, README, and Attribution section; removed St. Jude-specific runtime paths and pipeline
  references; `run_metadata.json` listed in the run contract.

## 2026-09-23 — 0.2.0

- Standalone skill replacing an earlier codebase-dependent draft.
- Added `scripts/batch_correct.R` (sva/limma) and `scripts/batch_correct.py` (pyComBat / InMoose).
- Added method and metadata reference docs.
