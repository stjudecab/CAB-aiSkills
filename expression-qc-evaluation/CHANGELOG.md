# Changelog

## 2026-12-17 (0.4.2)

- Shared dashboard core 1.1.0 (`qc_dashboard_core.py`, `dashboard_core.{js,css}` copied verbatim from the master
  `CAB-aiSkills/peak-qc-evaluation`; `core_manifest.json` re-hashed): the report header has a search box, like the
  search of a Sphinx site. Typing a sample name, rule, flowcell ID or any other word (two characters or more; `/`
  focuses the box) lists every page and section that contains it, each with a snippet; a result opens the page at that
  section (the right tab, the table page with the matching row, a collapsed note opened), highlights every match and
  scrolls to the first; Enter opens a results page `#search/<words>` grouped by page. The index is built in the
  browser on first use from the rendered pages (tables in full, all tabs, every sample page; charts and controls are
  not indexed): offline, no library, the report stays one file. Cards reached by a link now stop below the sticky
  header. No change to rules, values or output files.

## 2026-12-17 (0.4.1)

- Shared dashboard core 1.0.2 (`qc_dashboard_core.py`, `dashboard_core.{js,css}`; `core_manifest.json` re-hashed):
  sample and file names are no longer cut in charts (metric explorer, stacked composition bars, QC matrix rows,
  heatmap labels, horizontal bars) — the left margin grows to fit the longest name; QC-matrix column titles are
  shown in full; tooltips widen to keep a name on one line (prose still wraps at 340 px); toolbar drop-downs such as
  the sample picker are no longer capped at 260 px. Point labels inside scatter plots stay shortened (hover shows the
  full name). No change to rules, values or outputs other than the HTML layout.

## 2026-12-14 (0.4.0)

- Ported to CAB-aiSkills (renamed from `expression-qc-evaluation-std`): skill name, titles, `SKILL_NAME`/report labels,
  `skill-package.json`, tests and docs use `expression-qc-evaluation`; frontmatter adds `license`, `metadata.author` and
  `last_reviewed`; `packaging: STD` dropped. St. Jude paths, environment names, project/run identifiers and references to
  private skills removed; the differential-expression handoff is now generic.
- Universal inputs: new `scripts/expr_qc_layouts.py` and `assets/metric_synonyms.json`. The CAB Automapper layout is one
  auto-detected route; nf-core/rnaseq results folders are auto-detected (`--inputDir`); any pipeline works through a sample
  sheet plus `--matrix` (featureCounts, nf-core merged tables, RSEM tables, any TSV/CSV; counts/CPM/TPM/FPKM detected,
  log-scale rejected) or per-sample `QUANT` files (Salmon, kallisto with `--tx2gene`, RSEM, HTSeq, featureCounts) and
  `--metrics` tables (MultiQC general stats and per-tool tables, STAR, Picard, RSeQC, Qualimap, RNA-SeQC names) with
  `--columnRenames` for unknown headers. Sample sheets accept nf-core headers (`sample`, `condition`, `strandedness`),
  strand aliases (ISR, fr-firststrand, ...), `REPLICATE`, `BATCH`, `ALIAS` and per-sample `STAR_LOG`/`SALMON_DIR`/
  `INFER_EXPERIMENT`/`TIN_SUMMARY` paths; malformed sheets stop with actionable errors.
- Missing metrics are never passed: every verdict-relevant rule without input is logged (WARNING), listed in a "not assessed"
  dataset finding and in `run_metadata.json`; a missing core metric keeps a sample from GOOD. TPM/CPM input disables
  library-size-dependent rules. Figures without data are skipped and logged.
- CAB raw/mapped-read rules (`cab_reads_raw`, `cab_reads_mapped`) are restricted to the CAB layout (`"layouts": ["cab"]`,
  `--cabCriteria auto|on|off`). New informational rules `five_three_bias` and `multi_mapped`. Rule texts no longer assume
  Automapper/RSEM; references gain DOIs (RSeQC, RLE, Conesa) and Qualimap, Picard, STAR, MultiQC entries.
- Internal metric columns renamed: `rsem_library_size` -> `counted_fragments`, `automapper_dominant_fraction`/
  `automapper_strand` -> `reported_dominant_fraction`/`reported_strand`; new `unique_mapped_pct`, `multi_mapped_pct`,
  `five_three_bias`, `genes_detected_reported`, `replicate`, `batch` columns. New table `tables/input_inventory.tsv`;
  `summary.json` gains `inputs` (layout, matrix type, notes, metric sources). Batch and replicate appear in the dashboard
  design fields; a finding is raised when all flagged samples share one batch.
- Audit trail: `expr_qc.py` writes `logs/expr_qc.log`, appends `logs/commands.log`, copies `agent_request.txt`/
  `agent_workflow.md` and writes `run_metadata.json` (new flags `--outputDir`, `--runId`, `--agentRequest(File)`,
  `--agentWorkflow(File)`); inside a `record_run.py` run directory it leaves those files to the recorder. `--rules` now
  defaults to `assets/rules.json`. Released flags (`--srmDir`, `--sampleSheet`, `--rules`, `--targets`, `--rseqcDir`,
  `--control`, `--runName`, `--outDir`) are unchanged.
- Environment: persistent venv (`scripts/ensure_env.sh`, `skill_env.py`, `run_with_skill_env.sh`, `requirements.txt`) under
  `~/.cache/cursor-skills/expression-qc-evaluation/`, replacing `environment.yml`; `skill-package.json` declares the venv
  manager (pip-freeze snapshots for the recorder).
- Functions renamed to drop leading underscores; copyright headers added to the skill's scripts.
- Docs: new `references/input-contract.md` (layouts, manifest, synonyms, units, errors, agent steps for an unknown folder)
  and `references/citations.md`; `references/qc-rules.md` is generated by the new `scripts/render_rules_reference.py`;
  README rewritten; `REVIEW.md`, `skill-spec.json` and `evidence/` (forge artifacts tied to an internal run) removed and
  `references/forge-provenance.md` condensed and sanitized. New examples: generic manifest and `column_renames.tsv`.
- Tests: 41 existing tests unchanged and passing; new `tests/test_universal_inputs.py` (23 tests) covers CAB detection,
  generic manifest + featureCounts matrix + renamed metrics, nf-core/MultiQC tables, missing metrics, TPM input, per-sample
  quant files, manifest validation, recorder mode and package consistency.

## 2026-11-19 (logo)

- The report sidebar shows the skill logo (`assets/logo.svg`, inlined SVG with transparent background) instead of the title
  text. The shared renderer takes an optional `logo` argument; without a logo file it falls back to the text.

## 2026-11-19 (0.3.0, draft)

- The HTML report became the interactive dashboard shared with the methylation and peak QC skills: sidebar menu, tabs,
  sortable tables, per-sample scorecards with "position vs limits" bars and info popovers, metric explorer, composition and
  strandedness charts, PCA, RLE boxplots, replicate heatmap, knockdown chart, evidence inventory, methods and provenance.
- Added the shared core (`scripts/qc_dashboard_core.py`, `assets/dashboard_core.js`, `assets/dashboard_core.css`) with
  `assets/core_manifest.json` and a drift test; expression module in `scripts/expr_qc_dashboard.py` and
  `assets/dashboard_expr.js`.
- `assets/rules.json`: each rule has a fixed display `axis` and `refs`; verdict logic and limits unchanged (verdicts on the
  internal CAB test delivery identical to 0.2.0).
- Removed the old static-section HTML and `figures/interactive/` fragments; static figures, tables, summary.json and
  QC_report.md unchanged. Added the evidence inventory.

## 2026-11-18 (0.2.0)

- First draft from an evidence-linked skill-forge specification: per-sample verdicts from the CAB Automapper report and RSEM
  counts, HTML report, tables, Markdown summary and 300-dpi PNG/PDF figures.
- Rule table with per-line evidence grades: C (CAB Automapper criteria), A (ENCODE, GTEx via PanKbase), V (community and
  nf-core defaults, capped at WARN), L (lab-style defaults), I (informational).
- Metrics beyond the pipeline report: gene detection at a common depth, quantified fraction, mitochondrial and biotype
  shares, gene dominance, RLE bias, leave-one-out PCA outlier ratio, gene-level Spearman concordance, knockdown check,
  optional RSeQC infer_experiment and TIN results.
