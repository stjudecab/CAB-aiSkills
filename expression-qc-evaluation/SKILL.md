---
name: expression-qc-evaluation
description: "Critically evaluate per-sample quality of bulk RNA-seq runs from any pipeline (nf-core/rnaseq STAR/Salmon/RSEM, featureCounts or HTSeq matrices, Salmon/kallisto/RSEM quant files, MultiQC, Picard, RSeQC, Qualimap tables; CAB Automapper layout auto-detected): depth and alignment against ENCODE/GTEx-referenced limits, strandedness versus the protocol, composition, complexity at a common depth, replicate concordance (gene-level Spearman), PCA and RLE outliers and siRNA knockdown. Gives every sample a POOR, CAUTION, ACCEPTABLE, GOOD or INCONCLUSIVE verdict in an interactive HTML report that explains which samples have which issues; missing metrics are reported as not assessed, never passed. Deterministic rules, no external API. Use when asked to assess RNA-seq sample quality, replicate reproducibility, outliers or strandedness, or to explain RNA-seq QC results."
license: CC-BY-NC-SA-4.0
compatibility: "Requires Python 3.10-3.12 and local filesystem access; no network after setup. Persistent venv under ~/.cache/cursor-skills/expression-qc-evaluation/ (numpy, pandas, scipy, matplotlib, adjustText from requirements.txt) built by scripts/ensure_env.sh. RSeQC is optional and run by the user outside the skill."
metadata:
  author: Wojciech Rosikiewicz <rosikiewicz@gmail.com>
  version: "0.4.0"
  status: draft
  last_reviewed: "2026-12-14"
  generated_by: skill-forge
allowed-tools: shell python
---

# Expression QC Evaluation

## Purpose

Give analysts a graded, reproducible, evidence-based QC verdict per bulk RNA-seq sample and replicate group from the outputs
of whatever pipeline produced them. Pipeline reports usually show PCA and metric tables but no per-sample verdicts; this
skill adds them, with the limit, evidence grade and source behind every flag.

## When to Use

- Are my RNA-seq samples good? Evaluate the QC of this nf-core/rnaseq (or CAB Automapper, or featureCounts) run.
- Check strandedness of these RNA-seq libraries against the protocol.
- Which replicates are outliers in this expression dataset?
- Did my siRNA knockdown work? Check the target genes.
- Explain why this RNA-seq sample was flagged.

## When Not to Use

- Running an alignment/quantification pipeline itself.
- Differential expression analysis (use a differential-expression report; `volcano-grid-plot` can plot its results).
- Peak-based ChIP/ATAC/CUT&RUN QC (use `peak-qc-evaluation`); DNA methylation QC (use `methylation-qc-evaluation`).
- Single-cell RNA-seq QC.

## Required Inputs

- **Sample sheet / manifest** (TSV or CSV, reviewed with the user): `ID`, `GROUP`, `EXPECTED_STRAND`
  (`reverse` | `forward` | `unstranded`; nf-core headers `sample`, `condition`, `strandedness` are accepted). Optional:
  `NAME`, `REPLICATE`, `BATCH`, `PAIRED`, `TARGET`, `TREATMENT`, `INCLUDED`, `REPLICATE_TYPE`, `ALIAS`, per-sample paths
  (`QUANT`, `STAR_LOG`, `SALMON_DIR`, `INFER_EXPERIMENT`, `TIN_SUMMARY`) and metric columns.
- **One expression source**: `--inputDir` (CAB Automapper or nf-core/rnaseq folder, auto-detected), `--srmDir` (CAB
  Automapper folder), `--matrix` (gene x sample counts/CPM/TPM), or `QUANT` paths in the sheet.

The full contract (accepted headers, matrix detection, synonyms, units, errors) is in
[references/input-contract.md](references/input-contract.md).

## Optional Inputs

- `--metrics <table>` (repeatable): per-sample QC tables, e.g. MultiQC `multiqc_general_stats.txt` or `multiqc_*.txt`, or a
  hand-made table; mapped through `assets/metric_synonyms.json`.
- `--columnRenames <run>/column_renames.tsv`: explicit mapping for unknown headers (`source_column`, `canonical`, `scale`, `file`).
- `--matrixType auto|counts|cpm|tpm|fpkm` (default auto), `--tx2gene` for transcript-level Salmon/kallisto files.
- `--rseqcDir`: RSeQC `<ID>.infer_experiment.txt` / `<ID>.summary.txt` (sub-folders searched) produced by the user from BAMs.
- `--targets` (TSV: target, gene_symbol) and `--control` (default `SCR`) for the knockdown check.
- `--cabCriteria auto|on|off`: CAB Automapper raw/mapped-read criteria (default: only for the CAB layout).

## Hard Rules

1. Quote every limit with its evidence grade: A consortium standard (ENCODE, GTEx via PanKbase), C CAB Automapper criterion
   (WARN only), B tool documentation, V community or pipeline default (capped at WARN), L lab-style default, I informational.
   Never present a grade L or V line as a consortium standard.
2. INCONCLUSIVE is not a pass. A missing core metric (aligned depth, alignment rate, strand fraction, strand match) prevents
   a GOOD verdict. Missing metrics are reported as "not assessed"; never fill them with a passing value or a guess.
3. Replicate groups, expected strandedness and knockdown targets come from the reviewed sample sheet; never infer them
   from the data. A missing or invalid value stops the run (exit status 2).
4. Map a pipeline column to a canonical metric only when it measures the same thing with a known unit; otherwise leave it
   unmapped and say so (FastQC sequence duplication is not `dup_pct`).
5. No data leaves the machine and no language model judges the samples; verdicts are the rules in `assets/rules.json`.
6. A flag is a prompt to look: every flagged sample ends with a concrete decision aid.
7. With two replicates never name the atypical sample from metrics alone; outliers are named only in groups of three or more.
8. State the strandedness source (RSeQC files, or the pipeline-reported fractions) and what was not evaluated (BAM-level
   metrics without supplied outputs, contamination, sample identity, batch effects). The skill never runs RSeQC.

## Persistent Runtime Environment (CRITICAL)

- Create or reuse once: `bash scripts/ensure_env.sh` (venv at `~/.cache/cursor-skills/expression-qc-evaluation/venv/`,
  rebuilt automatically when `requirements.txt` changes). Rebuild: `bash scripts/ensure_env.sh --force-rebuild` or
  `rm -rf ~/.cache/cursor-skills/expression-qc-evaluation`.
- `scripts/expr_qc.py` calls `skill_env.bootstrap()` and re-executes itself with the cached interpreter; for other commands
  use `bash scripts/run_with_skill_env.sh <command>`. Set `EXPRESSION_QC_EVALUATION_SKIP_ENV_BOOTSTRAP=1` only in a
  pre-provisioned environment (tests).
- First creation needs network access for pip; never run `pip install` or `python -m venv` in the workflow itself.

## Workflow

1. **Inventory inputs.** Confirm paths; read only headers. If the user gives a results folder, try `--inputDir` (CAB and
   nf-core layouts are auto-detected). For an unknown layout follow
   [Agent steps for an unknown folder](references/input-contract.md#agent-steps-for-an-unknown-folder).
2. **Create the run directory** `agentResults/expression-qc-evaluation-<YYYYMMDDTHHMMSSZ>/` and write
   `agent_request.txt` (verbatim prompt) and `agent_workflow.md` (inventory, layout, column mappings, units, assumptions,
   exact CLI).
3. **Build or review the sample sheet** with the user (ID, GROUP, EXPECTED_STRAND from the protocol record; PAIRED, BATCH,
   REPLICATE when known). Save it as `<runDir>/sample_sheet.tsv`; write `<runDir>/column_renames.tsv` for unknown headers.
4. **Run the evaluation** with reproducibility flags:

   ```bash
   python scripts/expr_qc.py --sampleSheet <runDir>/sample_sheet.tsv --inputDir <RESULTS_DIR> \
     [--matrix <MATRIX>] [--metrics <TABLE> ...] [--columnRenames <runDir>/column_renames.tsv] \
     [--rseqcDir <RSEQC_DIR>] [--targets <TARGETS.tsv> --control SCR] \
     --outDir <runDir> --runId <RUN_ID> --agentRequestFile <runDir>/agent_request.txt \
     --agentWorkflowFile <runDir>/agent_workflow.md
   ```

   Exit status 0 on success, 2 on invalid or inconsistent inputs (message on stderr and in the log).
5. **Check the input log** (`logs/expr_qc.log`): `Detected input layout`, the `Metric ... source` lines and every
   `Rule ... not assessed` warning. If a core metric is missing, look for a file that holds it before accepting
   INCONCLUSIVE samples; otherwise report the gap.
6. **Review the report** (`QC_report.html`) and the flagged samples with the user; exclusion decisions stay with the analyst.
7. **Optional full provenance:** wrap step 4 in `scripts/record_run.py` (init, exec with `--produces`, pip-freeze snapshot,
   finalize, validate) as described in [references/runtime-reproducibility.md](references/runtime-reproducibility.md).

## Resources

- [references/input-contract.md](references/input-contract.md): accepted layouts, sample-sheet columns, matrix detection,
  canonical metrics and synonyms, units, errors, agent steps. Read before building a manifest.
- [references/qc-rules.md](references/qc-rules.md): every rule, limit, evidence grade, source and decision aid (generated
  from `assets/rules.json`). Read when explaining a flag.
- [references/citations.md](references/citations.md): standards, methods and tools behind the rules.
- [references/runtime-reproducibility.md](references/runtime-reproducibility.md): optional `record_run.py` workflow.
- [references/forge-provenance.md](references/forge-provenance.md): evidence and assumptions behind the original design.
- `assets/rules.json`, `assets/metric_synonyms.json`: rule table and synonym table (edit these, not the scripts).
- `examples/`: sample sheets, a generic manifest, `column_renames.example.tsv`, targets, evaluation prompts.

## Scripts

- `scripts/expr_qc.py`: the evaluation CLI (all flags above; `--help`). Writes the report, tables, figures and the audit trail.
- `scripts/expr_qc_layouts.py`, `expr_qc_inputs.py`: input layer (layout detection, sample sheet, matrices, quant files,
  metric tables, RSeQC). `expr_qc_metrics.py`, `expr_qc_assess.py`: metrics and rule engine. `expr_qc_plots.py`,
  `expr_qc_dashboard.py`, `expr_qc_report.py`, `expr_qc_interactive.py`, `expr_qc_common.py`: figures and report.
- `scripts/qc_dashboard_core.py` + `assets/dashboard_core.{js,css}` + `assets/core_manifest.json`: shared dashboard core,
  byte-identical across the CAB-aiSkills QC skills (checked by a test); do not edit in one skill only.
- `scripts/render_rules_reference.py`: regenerate `references/qc-rules.md` after editing `assets/rules.json`.
- `scripts/record_run.py`: optional run recorder. `scripts/ensure_env.sh`, `skill_env.py`, `run_with_skill_env.sh`: environment.
- Tests: `scripts/test_expr_qc.py`, `tests/test_universal_inputs.py` (synthetic fixtures only).

## Output Format

In `--outDir`:

- `QC_report.html`: self-contained interactive dashboard (overview, samples, per-sample evidence, library quality,
  composition, strandedness, PCA, RLE, knockdown, replicates, evidence inventory, methods, provenance with the source of
  every metric).
- `QC_report.md`, `summary.json` (verdict counts, flagged samples with decision aids, dataset findings, `inputs` with layout,
  matrix type and metric sources).
- `tables/`: `sample_verdicts.tsv`, `rule_results.tsv`, `qc_metrics_per_sample.tsv`, `replicate_groups.tsv`,
  `sample_correlation_spearman.tsv`, `pca_scores.tsv`, `pca_variance.tsv`, `input_inventory.tsv`, `knockdown_check.tsv`.
- `figures/`: 300-dpi PNG, PDF and web PNG per static figure (figures whose metrics are absent are skipped and logged).

## Reproducibility and documentation (CRITICAL)

Every run leaves this audit trail in the run directory (`--outputDir`, default `--outDir`):

1. `run_metadata.json`: run ID, exact command, inputs, parameters, resolved tool versions, verdict summary, input layout,
   input warnings (rules not assessed), outputs, log paths and attribution.
2. `logs/expr_qc.log`: full log (layout, metric sources, unit fixes, rules not assessed, verdicts).
3. `logs/commands.log`: append-only command record.
4. `agent_request.txt`: verbatim user prompt (from `--agentRequestFile`/`--agentRequest`).
5. `agent_workflow.md`: agent notes (from `--agentWorkflowFile`/`--agentWorkflow`).
6. Agent-prepared inputs: `sample_sheet.tsv`, `column_renames.tsv` when used.

Inside a `record_run.py` run directory (`.run-state.json` present) the script writes only `logs/expr_qc.log`; the recorder
owns `commands.log` and writes `run_metadata.json` at finalize. In the summary to the user, list the run directory, key
deliverables, the detected layout, metrics not assessed, parameters and versions from `run_metadata.json`.

## Quality Checks

- Every sheet ID is in the expression matrix (and, for the CAB layout, in the report); a mismatch stops the run.
- The log names the detected layout and a source for every metric used; the "not assessed" finding lists every
  verdict-relevant rule without input, and no sample with a missing core metric is GOOD.
- Each verdict follows the policy; grade V is capped at WARN and grade I never changes a verdict.
- Strandedness uses RSeQC files when supplied and pipeline-reported fractions otherwise; disagreement is flagged.
- Replicate verdicts never name an outlier from two samples.
- `run_metadata.json`, `logs/expr_qc.log`, `QC_report.html` and `tables/` exist; scan the log for unexpected WARNING/ERROR.
- Tests pass: `python -m pytest scripts tests -q`.

## Failure and Escalation

- **Sample names differ between inputs and the sheet**: stop (exit 2) and list them; add `ALIAS` values, never map by position.
- **Layout not recognised**: the error lists candidate files; build the sheet with `QUANT` paths or pass `--matrix`/`--metrics`.
- **Expected strandedness missing, `auto` or invalid**: ask the user for the protocol; do not infer it from the data.
- **Core metrics absent** (e.g. matrix only): report the samples as INCONCLUSIVE and name the files that would fill the gap
  (STAR logs, MultiQC tables, RSeQC outputs).
- **Ambiguous units** (fraction vs percent): set `scale` in `column_renames.tsv`; never guess silently.
- **Knockdown target absent from the matrix**: that target is INCONCLUSIVE; do not substitute an alias.
- **Single-sample group**: NO_REPLICATE; replicate rules not evaluated.
- **Environment**: if `ensure_env.sh` fails (no Python 3.10-3.12, no network for pip), report it; rebuild with
  `--force-rebuild` after fixing the host.

## Attribution

Skill packaging, scripts, rule table and dashboard by Wojciech Rosikiewicz (CAB-aiSkills, St. Jude Children's Research
Hospital). Thresholds come from the ENCODE bulk RNA-seq standards, the GTEx criteria (PanKbase), nf-core/rnaseq defaults and
the CAB Automapper criteria; strandedness and integrity inputs from RSeQC (Wang et al. 2012); full list with DOIs in
[references/citations.md](references/citations.md). License: CC BY-NC-SA 4.0.
