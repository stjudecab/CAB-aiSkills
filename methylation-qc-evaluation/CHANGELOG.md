# Changelog

## 2026-12-17 (0.5.2)

- Shared dashboard core 1.1.0 (`qc_dashboard_core.py`, `dashboard_core.{js,css}` copied verbatim from the master
  `CAB-aiSkills/peak-qc-evaluation`; `core_manifest.json` re-hashed): the report header has a search box, like the
  search of a Sphinx site. Typing a sample name, rule, flowcell ID or any other word (two characters or more; `/`
  focuses the box) lists every page and section that contains it, each with a snippet; a result opens the page at that
  section (the right tab, the table page with the matching row, a collapsed note opened), highlights every match and
  scrolls to the first; Enter opens a results page `#search/<words>` grouped by page. The index is built in the
  browser on first use from the rendered pages (tables in full, all tabs, every sample page; charts and controls are
  not indexed): offline, no library, the report stays one file. Cards reached by a link now stop below the sticky
  header. No change to rules, values or output files.

## 2026-12-17 (0.5.1)

- Shared dashboard core 1.0.2 (`qc_dashboard_core.py`, `dashboard_core.{js,css}`; `core_manifest.json` re-hashed):
  sample and file names are no longer cut in charts (metric explorer, stacked composition bars, QC matrix rows,
  heatmap labels, horizontal bars) — the left margin grows to fit the longest name; QC-matrix column titles are
  shown in full; tooltips widen to keep a name on one line (prose still wraps at 340 px); toolbar drop-downs such as
  the sample picker are no longer capped at 260 px. Point labels inside scatter plots stay shortened (hover shows the
  full name). No change to rules, values or outputs other than the HTML layout.

## 2026-12-14 (0.5.0)

- TAPS and Illumina 5-base convert modified cytosines, so their non-CpG level no longer counts as conversion: the new
  rule `background_noncpg` (core, critical, same 3% CAB line) reports it as a false-positive background, and
  `conversion_noncpg` now applies to bisulfite and EM-seq only.
- TAPS / 5-base conversion is judged only on a CpG-methylated control with declared expectations (`ctrl_meth`). Without
  one, `ctrl_meth` is listed as not evaluated ("conversion of modified cytosines unverified"), the verdict is capped at
  ACCEPTABLE, the new inventory test `modc_conversion` is MISSING_NEEDS_INPUT (NOT_APPLICABLE for bisulfite / EM-seq),
  and a dataset finding explains why. The "conversion rests on the non-CpG measurement" finding is shown only for
  bisulfite / EM-seq samples.
- SKILL.md documents reusing a previous run's `qc/derived/` caches for a fast rerun into a new folder.
- Verdict policy, `references/qc-rules.md`, `references/input-contract.md`, SKILL.md hard rule 5 and the dashboard
  metric help updated; new tests `tests/test_taps_conversion.py` (5); both 0.4.0 and 0.5.0 test files registered in
  `skill-package.json`.

## 2026-12-14 (0.4.0)

- CHG / CHH methylation is derived per sample from delivered CHG and CHH bedGraphs (TwistBFX `METHYLATION/Coverage_bdg/`
  or manifest paths) when no report or metrics table gives it: counts are streamed (pigz when available), mitochondrial
  and spike-in contigs are excluded, results are cached in `derived/context_cache.json`. The inventory marks
  `context_conversion` DERIVED (or DERIVED_FAILED per sample); the non-CpG conversion proxy is filled from the same counts
  only when the delivery lacks it, and a finding is raised when a delivered value differs by more than 0.5 points.
  New options `--contextConversion {auto,off}` and `--threads` (10 WGS samples at 45x: 29 min with 8 threads).
- Controls that are not judged (no `--controls` / `--controlProfile`) are compared with the median of at least three
  biological samples; a reading at least 20 points away is named as an informational finding (verdicts unchanged).
- The evidence inventory accepts per-sample derived status.
- New tests `tests/test_context_and_controls.py` (7).

## 2026-12-14 (0.3.0)

- `skill_env.py` detects the active venv by `sys.prefix` and re-executes the unresolved venv interpreter; comparing resolved interpreter paths matched the host Python (a venv's `bin/python` is a symlink to it) and skipped activating the venv.
- Ported to CAB-aiSkills (renamed from `methylation-qc-evaluation-std`); `license`, `metadata.author` and `last_reviewed`
  added to the frontmatter; `SKILL_NAME`/`SKILL_VERSION` constants, `skill-package.json` and all self-references renamed.
- New pipeline-agnostic input route (`scripts/mqc_generic.py`): `--manifest` (sample, group, replicate, protocol,
  library type, per-sample file paths), repeatable `--metricsTable` with a column-synonym table (Bismark, MultiQC general
  statistics, Picard, Qualimap, generic names) and `--columnRenames` (`column_renames.tsv`); unit and range checks;
  ambiguous columns are logged and never mapped; malformed manifests stop the run with every problem listed.
- Parsers for Bismark alignment, deduplication and splitting reports, Bismark `M-bias.txt` (retained positions from the
  extractor's `--ignore` options), Qualimap `genome_results.txt`, Picard MarkDuplicates / AlignmentSummary / WGS metrics;
  per-CpG tables in MethylDackel bedGraph, Bismark `.cov`, Bismark `CpG_report` and Biscuit CpG BED formats.
- New subcommand `propose-manifest` (draft manifest from file names, refused until reviewed); `inventory` accepts
  `--manifest`. The CAB TwistBFX-style delivery is still auto-detected and evaluated as before.
- Missing metrics are listed per sample in `logs/mqc.log` and a dataset finding; new tables `input_sources.tsv` and
  `input_mapping.tsv`; CHG / CHH methylation shown when available (inventory `context_conversion` becomes AVAILABLE).
- Reported lambda/pUC19 values without coverage are usable controls (still judged only with `--controls`/`--controlProfile`).
- `mqc.py` writes `<outDir>/logs/mqc.log` and appends `logs/commands.log` (skipped inside a recorder run directory).
- Report sidebar shows the CAB aiSkills logo (`assets/logo.svg`); the shared dashboard core (`qc_dashboard_core.py`,
  `dashboard_core.css`, `core_manifest.json`) was re-synced to the version used by the peak and expression QC skills
  (adds the `logo` option; no other change).
- Persistent venv helpers (`scripts/ensure_env.sh`, `skill_env.py`, `run_with_skill_env.sh`), `requirements.txt`;
  `environment.yml` renamed and capped at Python < 3.13; `pyparsing<3.3` pinned.
- Removed St. Jude-specific LSF guidance and references to private skills; `references/input-contract.md` and
  `references/citations.md` added; `forge-provenance.md` rewritten; evidence snapshot `evidence/env-explicit.txt` removed.
- Functions renamed without leading underscores; copyright headers added; new tests in `tests/` (24) next to the original
  `scripts/test_mqc.py` (33).

## 2026-11-19 (batch-scheduler resource guidance)

- SKILL.md: `evaluate` is single-threaded; request one core and the total memory on a batch scheduler, and split very large cohorts into batches. No code change.

## 2026-11-19 (0.2.0, draft)

- The dashboard front end is split into a shared core (`assets/dashboard_core.js`, `assets/dashboard_core.css`, `scripts/qc_dashboard_core.py`, checked by `assets/core_manifest.json`) and this skill's module (`assets/dashboard_methyl.js`), so that the expression and peak QC reports use exactly the same layout. Pages, charts, verdicts and limits are unchanged; replicate pair tables now carry `r` instead of `pearson` in the embedded data.
- Dashboard fixes (shared core): info popovers open, point labels use a ggrepel-style placement, limit lines are labelled, the sample table has the Fail / Warn column next to the verdict and a column guide below it.
- Added a test that fails when a shared file differs from the manifest.

## 2026-11-19

- Added the skill (then `methylation-qc-evaluation-std`) from evidence-linked SkillSpec version `0.1.0` (`STD`, decision `novel`).
- Added a machine-readable runtime environment contract.
- Added mandatory request, exact-command, parameter, skill/version, manifest, and JSON/Markdown summary recording for every run.
- Recorded generated workflow evidence and review requirements.
