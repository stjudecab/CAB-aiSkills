# Output contract

`pqc_run.py` creates `<outputRoot>/peak-qc-evaluation-<runId>/` (the run directory) holding the run record
(`agent_request.txt`, `agent_workflow.md`, `commands.sh`, `run_manifest.*`, `run_metadata.json`, `run_summary.*`,
`env-explicit.txt`, `logs/`), the analysis in `qc/` and the deliverables in `QC_results/`. Logs: `logs/commands.log`
(recorder), `qc/logs/pqc_evaluate.log` (driver) and `<outDir>/logs/pqc_inputs.log` when `pqc_inputs.py` runs on its own.

Analysis directory (`--outDir` of `pqc_evaluate.py`, `<runDir>/qc` under the wrapper):

| Path | Content |
|---|---|
| `inputs/samples.tsv` | canonical per-sample table (identity, metrics, chosen peak and bigWig, `depth_basis`, `frip_context`, `peak_context`) |
| `inputs/sampleSheet.draft.tsv` | inferred metadata to review and re-submit |
| `inputs/ingest_report.json` | layout, `input_route`, protocol, column mapping, `unmapped_columns`, `metrics_missing`, manifest record, metric-row merges, unmatched files, peak-count mismatches, dangling symlinks, warnings |
| `inputs/column_mapping.tsv` | how each source column was mapped to a canonical metric (`canonical`, `source_column`, `source`) |
| `scan/manifest.draft.tsv`, `scan/discovery.json` | only with `pqc_inputs.py --scanDir`: draft manifest and inventory for review (section 8 of input-layouts.md) |
| `assessment/assessment.json` | every rule result per sample (value, limit, grade, source, remedy), issues, unevaluated rules, peer and dataset findings |
| `assessment/verdicts.tsv` | one row per sample: verdict, basis, counts of FAIL/WARN, rules evaluated/applicable, main issue |
| `replicates/replicates.json` | per target and group: pairs, medians per bin set, bands, outliers, contrasts, verdict, notes; peak concordance and support curves |
| `replicates/replicate_groups.tsv`, `replicate_pairs.tsv`, `peak_pairs.tsv`, `chipr_groups.tsv`, `chipr_commands.json` | tabular views; ChIP-R status, counts and the exact commands per target and condition |
| `replicates/signal_profile.tsv` | per sample: Gini, top-1% share, signal in own peak bins, non-zero fraction |
| `replicates/signal_curves.tsv` | per sample: cumulative share of signal against the top-ranked fraction of bins (fingerprint-style, log-spaced) |
| `report/figures/signal_concentration.*` | IP vs control cumulative-signal curves per target, and Gini difference against own-peak share (section 5 of the report) |
| `replicates/pca_scores.tsv`, `corr.<target>.<binset>.<kind>.tsv` | PCA scores and correlation matrices (spearman, pearson_log2, pearson_raw) |
| `replicates/chipr/<target>.<condition>/<target>.<condition>_optimal.bed` | ChIP-R reproducible peaks per target and condition (reproducible-peaks skill; version 0.4.0 replaces the earlier merged-region support curve) |
| `replicates/figures/<target>.pca.*` | PCA per target (labels moved with adjustText; full sample names by default) |
| `replicates/figures/<target>.spearman.interactive.html` | interactive Spearman heatmap embedded in the report; tick boxes cluster rows and/or columns (values unchanged) |
| `replicates/figures/supplemental/<target>.spearman.*` | static Spearman heatmap in sample order (300 dpi PNG, vector PDF, 130-dpi web PNG) |
| `context/context.tsv`, `context.json`, `figures/` | chromatin-state composition and status per sample (only with `--stateBed`) |
| `<runDir>/QC_results/QC_report.html` (wrapper) or `report/report.html` (direct driver run) | self-contained interactive dashboard (open this first; sidebar, search box, tabs, scrollable tables, scorecards) |
| `QC_results/QC_report.md`, `summary.json`, `tables/`, `figures/` | deliverable layout of the wrapper (`--publishDir` of pqc_evaluate.py): Markdown summary, machine summary, TSV/JSON tables (`tables/replicates/` for the replicate analysis), static figures (`figures/replicates/`, `figures/context/`) |
| `report/report.md`, `summary.json`, `rule_results.tsv` | text report, machine summary, long-format rule results |
| `run_parameters.json`, `thresholds.used.json` | effective parameters, versions, and the exact rule table used |

Exit status of `pqc_evaluate.py`: 0 success; 2 invalid input or refusing to overwrite; 3 metadata review required.
Missing values are written as `NA`; NaN or infinite values in computed results are errors, never silently replaced. One exception since 0.3.0: an infinite value in a source Stats column (for example RSC = Inf on a library with almost no usable reads) is treated as missing for that sample and recorded as a warning in `inputs/ingest_report.json`.

Other notes: `inputs/samples.tsv` has `lab_id` and `mito_nondup_pct`; `replicates/bin_cache/*.npz` holds reused bin vectors (safe to delete); the figures carry a red footnote when groups of different conditions are drawn together or signal is sparse. Since 0.6.0 `QC_results/` is inside the run directory (before: next to it).
