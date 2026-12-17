# Changelog

## 0.6.3 (2026-12-17): Report search

- Shared dashboard core 1.1.0 (`qc_dashboard_core.py`, `dashboard_core.{js,css}` copied verbatim from the master
  `CAB-aiSkills/peak-qc-evaluation`; `core_manifest.json` re-hashed): the report header has a search box, like the
  search of a Sphinx site. Typing a sample name, rule, flowcell ID or any other word (two characters or more; `/`
  focuses the box) lists every page and section that contains it, each with a snippet; a result opens the page at that
  section (the right tab, the table page with the matching row, a collapsed note opened), highlights every match and
  scrolls to the first; Enter opens a results page `#search/<words>` grouped by page. The index is built in the
  browser on first use from the rendered pages (tables in full, all tabs, every sample page; charts and controls are
  not indexed): offline, no library, the report stays one file. Cards reached by a link now stop below the sticky
  header. No change to rules, values or output files. This skill holds the master copy; README section "Report search"
  describes the search and the `QCX.indexing` flag for domain modules.

## 0.6.2 (2026-12-17): Full sample names in the dashboard

- Shared dashboard core 1.0.2 (`qc_dashboard_core.py`, `dashboard_core.{js,css}`; `core_manifest.json` re-hashed):
  sample and file names are no longer cut in charts (metric explorer, stacked composition bars, QC matrix rows,
  heatmap labels, horizontal bars) — the left margin grows to fit the longest name; QC-matrix column titles are
  shown in full; tooltips widen to keep a name on one line (prose still wraps at 340 px); toolbar drop-downs such as
  the sample picker are no longer capped at 260 px. Point labels inside scatter plots stay shortened (hover shows the
  full name). No change to rules, values or outputs other than the HTML layout.
  This skill holds the master copy of the core.

## 0.6.1 (2026-12-16): Hand-off to sample-swap evaluation

- SKILL.md: new section "Hand-off: suspected sample swap or contamination". It lists the QC signals that call for a
  sample-swap evaluation (a control with enrichment, a replicate outlier with normal library metrics, an apparently
  inverted IP/control pair in one batch, a library clustering with another target) and points to the
  `sample-swap-evaluation-std` skill when installed. Until that runs, such libraries are reported as "compatible with a
  swap or contamination, not tested"; a swap is never called from QC metrics alone.
- `references/interpretation-guide.md`: the replicate-outlier row points to the hand-off.
- No change to rules, thresholds or outputs; `SKILL_VERSION` 0.6.1.

## 0.6.0 (2026-12-14): Ported to CAB-aiSkills (renamed from `peak-qc-evaluation-std`); universal inputs

Port:

- Renamed from `peak-qc-evaluation-std` to `peak-qc-evaluation`; "(STD)" dropped from titles; `SKILL_NAME`/`SKILL_VERSION`
  in `scripts/pqc_common.py` and the provenance of the report follow.
- Frontmatter: `license: CC-BY-NC-SA-4.0`, `metadata.author`, `last_reviewed: "2026-12-14"`; `packaging: STD` removed.
- Persistent environment: new `scripts/ensure_env.sh`, `scripts/skill_env.py` and `scripts/run_with_skill_env.sh`
  (conda prefix `~/.cache/cursor-skills/peak-qc-evaluation/conda-env`, rebuilt when `environment.yml` changes). Every
  `pqc_*.py` entry point re-executes itself in that environment (`PEAK_QC_EVALUATION_SKIP_ENV_BOOTSTRAP=1` disables it).
  `environment.yml` adds `adjusttext` (it was imported but not declared) and pytest.
- Logs: `pqc_evaluate.py` writes `<outDir>/logs/pqc_evaluate.log` (command, versions, ingest summary); `pqc_inputs.py`
  writes `<outDir>/logs/pqc_inputs.log`. `pqc_run.py` gains `--agentRequestFile`, `--agentWorkflowFile` and `--runId`
  (`--request` keeps working, alias `--agentRequest`); `run_metadata.json` is listed as a required run artifact.
- `QC_results/` is now written inside the run directory (`<runDir>/QC_results/`) instead of next to it.
- Tests moved from `scripts/test_pqc.py` to `tests/`; run with `python -m pytest tests -q` (99 tests).
- Private coupling removed: internal paths, sample and project names, ticket numbers and internal tool names in the
  documentation, examples and `assets/thresholds.json` sources (lab rules are now cited as "CAB lab practice"); internal
  sample IDs in tests and examples replaced by synthetic ones. Removed `REVIEW.md`, `skill-spec.json`, `evidence/` and
  `references/forge-provenance.md` (forge artifacts); the useful ENCODE content was already in `references/qc-standards.md`.
- Functions with a leading underscore renamed (for example `_norm_target` -> `normalise_target_name`).
- New `references/citations.md`; README Citation and SKILL.md Attribution sections.

Universal inputs (any peak-calling pipeline):

- New `--manifest` (on `pqc_inputs.py`, `pqc_evaluate.py`, `pqc_run.py`): one row per library with sample, condition,
  replicate, target, assay, peaks, peak_type, bigwig, bam, control, is_control and optional metric columns. It is validated
  up front (missing columns, duplicate or blank samples, missing files, dangling links, unknown controls, mixed assays,
  bad peak types give exit status 2 with every problem listed). A manifest that declares target and condition for every
  non-control row replaces the metadata review stop.
- New `pqc_inputs.py --scanDir`: inventories an unknown directory and writes `manifest.draft.tsv` and `discovery.json`.
- Routes, logged as `input_route`: manifest, metrics_table, discovery (a single `multiqc_general_stats.txt` under the
  results directory), cab_standard_report, cab_peakqc. An unrecognised directory without metrics fails with advice to use
  `--scanDir`. Layout hints for nf-core, ENCODE and MultiQC are logged.
- Column synonyms extended (generic and MultiQC general-statistics names, module prefixes stripped); new canonical
  `peak_count_generic`. Rows of a MultiQC table (one per read file) are matched to samples by prefix and merged.
  `column_mapping.tsv` and `unmapped_columns` record the mapping.
- Units: Picard `PERCENT_DUPLICATION` and other duplication fractions are converted to percent; FRiP percent columns to a
  fraction (values above 100 are an error); alignment rate and duplication are derived from counts when absent.
- Generic peak discovery: narrowPeak, broadPeak and SEACR BED, gzip allowed, recursive (depth 6, Nextflow `work/`
  skipped); summits, xls, gappedPeak, FDR50/LoQ, pseudo-replicate, pooled and relaxed p-value sets are excluded; SEACR
  stringent preferred over relaxed; other ambiguities skipped with a warning. bigWigs also as `.bigWig`/`.bigwig`.
- Missing metrics: `metrics_missing` in `ingest_report.json` and the log list every reported metric without a value;
  metrics missing for all samples and missing core metrics get explicit warnings (rules not evaluated; never a pass).
- `pqc_peaks.read_peaks` and the context stage read gzip files.
- New `references/input-layouts.md` (replaces `references/input-contracts.md`), `examples/manifest.example.tsv`,
  synthetic fixtures (`tests/fixtures/`, generator `make_fixtures.py`) and `tests/test_pqc_inputs_universal.py` (21 tests).

## 2026-12-09 (0.5.1: ATRX broad; broad-binding non-histone proteins)

- ATRX moved from `assets/knownMixedPeakTargets.txt` to `assets/knownBroadPeakTargets.txt` (lab decision from ATRX replicate evaluations: broad no-control peaks describe ATRX best). DAXX stays in the mixed list.
- New assay class `chip_tf_broad` ("ChIP-seq, broad-binding chromatin protein (non-histone)"): a ChIP-seq target of class `tf` whose expected peak mode is broad (from the lists or `peak_mode=broad` in the sample sheet). Rules: depth as chip_tf (ENCODE TF, grade A), FRiP warn 5% as chip_histone_broad (L), NSC/RSC not applicable (flat for broad binding), other rules as chip_tf; replicate bins default to 5 kb. Before, such targets were labelled "transcription factor / narrow-binding protein" and graded with the TF NSC/RSC and 1% FRiP limits.
- `pqc_common.assay_class` takes an optional `expected_mode`; `pqc_inputs` now resolves the expected peak mode before the assay class. CUT&RUN / CUT&Tag classes are unchanged.
- The copy of these scripts vendored in the CAB PeakQC pipeline was not changed.
- Tests: `test_atrx_is_a_known_mixed_target` replaced by `test_atrx_is_a_known_broad_target`; new `test_broad_non_histone_protein_assay_class` (78 pass).

## 2026-11-24 (PeakQC CUT&RUN deliveries, recorded 0 peaks)

- A sample with no file in `Peaks/` is a SERIOUS missing-peaks case (`peak_files_missing`, INCONCLUSIVE) only when the summary table records no peak count either. PeakQC delivers only non-empty HiQ filtered files, so a recorded 0 (for example an IgG whose peaks all fall in the blacklist) is graded as 0 peaks. `ingest_report.json` lists such samples in `samples_with_zero_peaks_no_file` with an informational warning, and the dashboard inventory says "0 HiQ peaks after the blacklist filter (summary table; no file delivered)". `pa.peak_file_integrity` takes a new optional `peaks_any` argument.
- PeakQC CUT&RUN / CUT&Tag deliveries: `parse_peakqc` takes the protocol (depth from `fragments_lt2kb`), the `<sample>.CRall.spikein_scaled.bw` track is recognised, the PeakQC column names `chrm_mapped_reads`, `chrm_nonduplicate_mapped_reads` and `fraction_fragments_20_120bp` are aliases, and the optional SEACR peak files (`*.seacr_*`) are not reported as unrecognised peak files.
- These changes made `pqc_inputs.py`, `pqc_assess.py`, `pqc_dashboard.py` and `pqc_common.py` identical to the copy vendored in the CAB PeakQC pipeline at that time.
- Tests: 1 new (`test_recorded_zero_peaks_without_file_is_not_missing`).

## 2026-11-19 (logo)

- The report sidebar shows the skill logo (`assets/logo.svg`, inlined SVG with transparent background) instead of the title text. The shared renderer takes an optional `logo` argument; without a logo file it falls back to the text.

## 0.5.0 (2026-11-19)

- `report/report.html` is now the interactive dashboard shared with the methylation and expression QC skills: sidebar menu, tabs, sortable tables with horizontal scrolling, collapsed list of samples that need attention, per-sample scorecards with a fixed-scale "position vs limits" bar and an info popover (exact PASS/WARN/FAIL ranges for the sample's assay class, bar scale, basis and grade of the limit), metric explorer and scatter, signal-concentration curves, per-target replicate pages (Spearman heatmap with clustering toggle, PCA, replicate-group table with ChIP-R and peak-overlap columns), chromatin-context page when a state model was given, evidence inventory (available, derived and missing tests with the command that fills each gap), methods with collapsible method details, and provenance.
- New shared core (`scripts/qc_dashboard_core.py`, `assets/dashboard_core.js`, `assets/dashboard_core.css`, `assets/core_manifest.json`) plus this skill's module (`scripts/pqc_dashboard.py`, `assets/dashboard_peak.js`); a test fails when a shared file differs from the manifest.
- `assets/thresholds.json`: every rule has a fixed display `axis` (used only to draw the bars); limits, grades and verdict logic are unchanged.
- `pqc_report.py` keeps report.md, summary.json, rule_results.tsv and the static overview and signal figures; the old long-page HTML builders and the embedded heatmap fragments were removed (the fragments are still written under `replicates/figures` as supplemental files).
- New rule `peak_modes` (grade L): the peak files present must cover the target's expected mode(s) (mixed targets: broad and narrow; broad targets: broad; others: narrow), so a mixed target called in one mode only now warns. `assets/knownBroadPeakTargets.txt` and `knownMixedPeakTargets.txt` were refreshed from the CAB PeakQC pipeline lists (adds ATRX, DAXX and H33). The evidence inventory shows which modes and control variants exist for each sample and the expected mode.
- Dashboard fixes: info popovers open, limit lines are only drawn for assay classes present in the run and are labelled, point labels use a ggrepel-style placement, the sample table has the Fail / Warn column next to the verdict and a column guide below it.
- Deliverable layout like expression-qc-evaluation: the recorded wrapper publishes `QC_results/` (`QC_report.html`, `QC_report.md`, `summary.json`, `tables/`, `figures/`) next to the run directory, so the report is no longer under `<run>/qc/report`. `pqc_evaluate.py --publishDir` does the same; without it the old `<outDir>/report/report.html` layout is kept.
- Tests: 76.

## 0.4.0

- Reproducible peaks are now ChIP-R sets, computed by the reproducible-peaks skill (`scripts/pqc_chipr.py`), one run per target and condition with two or more IP peak files. Controls are excluded and no group is pooled across targets or conditions. The merged-region support curve, `reproducible_regions.*.ge2.bed` and `peak_support.tsv` are removed. Options: `--chiprScript` (or `CHIPR_SKILL_SCRIPT`), `--chiprBinDir` (or `CHIPR_BIN_DIR`), `--noChipr`. When ChIP-R cannot run the report says NOT RUN with the reason.
- Sample names in figures default to the full sample name (`--labelMode sample`); the lab-ID-only labels are now opt-in (`labId`).
- PCA and signal-concentration scatter labels are repositioned with adjustText (`adjusttext` added to environment.yml).
- Correlation heatmaps are interactive in the report: tick boxes cluster rows and/or columns hierarchically (average linkage on 1 - Spearman). The static heatmap moved to `replicates/figures/supplemental/`.
- The report has a sticky left table of contents with the current section highlighted.
- Methods are the last subsection of section 7 (Methods, standards and evidence grades). The separate section 10 is removed. The peak-support method is replaced by a ChIP-R method entry, citing Newell et al. (bioRxiv 2020).
- Tests: 73 bundled tests (added interactive heatmap, clustering, ChIP-R gating, label-default, contents and Methods-placement tests).

## 2026-11-05 (0.2.1)

- Missing peak files are a SERIOUS integrity problem. Ingest lists `samples_without_peak_files` and writes a SERIOUS warning; a sample with no peak file is INCONCLUSIVE (never GOOD/ACCEPTABLE) and gets a `peak_files_missing` dataset finding. The finding says whether the other library statistics are in range (points to peak calling or moved outputs) or also off (library suspect too).
- Ingest also lists `ERROR*` files of the report pipeline found next to the results (`pipeline_error_files`) and warns about them.
- Tests: 65 bundled tests (added missing-peak tests); the `unittest.main()` guard now sits at the end of `test_pqc.py`, so every test class runs when the file is executed directly.

## 2026-11-05 (0.2.0)

- Peak-calling mode is checked against the target: `assets/knownBroadPeakTargets.txt` and `assets/knownMixedPeakTargets.txt` (copied from the CAB PeakQC pipeline lists); every other target is narrow. Sample sheet column `peak_mode` overrides it; the draft sheet shows `peak_mode_expected` and `peak_mode_source`.
- New rules: `peak_mode` (FAIL, grade L, when the primary peak set is in the other mode; the primary set is chosen in the expected mode), `peak_clustering` (WARN, provisional, narrow calls clustering in a broad domain). INFO note `control_dependent_calls` for broad targets whose control-paired and no-control counts differ more than 5-fold.
- Broad peaks are recognised as `*.macs2.filter.broadPeak` (MACS2 `--broad`), any `*.broadPeak`, `*.sicer.filter.bed` (SICER, as the report writes it) and `*.broad_HiQ.filter.bed`. Peak files with no recognised name are listed as `unrecognised_peak_files` with a warning instead of being ignored silently.
- PCA figures label samples by lab ID by default; `--labelMode sample|both` (also on `pqc_run.py`) selects the sample ID or both.
- `requiresColumn` rule option (a rule can apply only to samples with a given column value or a non-empty column).
- Tests: 61 bundled tests (added peak-mode, clustering, control-dependence, broad-file and label-mode tests).

## 2026-11-04

- Added the skill (then `peak-qc-evaluation-std`) from an evidence-linked skill-forge specification, version `0.1.1`.
- Added a machine-readable runtime environment contract.
- Added mandatory request, exact-command, parameter, skill/version, manifest, and JSON/Markdown summary recording for every run.
- Recorded generated workflow evidence and review requirements.

## 2026-11-04 (0.1.1)

- Sample-sheet `target_class` of `unknown`/blank is derived from the target instead of overriding it; no-rules-evaluated dataset finding.
- Lab-ID discovery (`*LabIDs*` folder, `--labIdMap`), lab-ID target/condition suggestions, `<name> (<lab ID>)` labels, unique-control prefill.
- Mitochondrial rule on the non-duplicate fraction; raw share informational.
- `pqc_run.py` recorded-run wrapper; bin-vector cache (`--noCache`); figure footnotes; troubleshooting documentation.
