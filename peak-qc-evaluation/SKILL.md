---
name: peak-qc-evaluation
description: "Critically evaluate the QC of peak-based epigenomic datasets (ChIP-seq, CUT&RUN, CUT&Tag, ATAC-seq) from any peak-calling pipeline: nf-core chipseq/atacseq/cutandrun, ENCODE, hand-made MACS2/MACS3/SEACR runs or MultiQC exports (through a sample manifest, a metrics table with column synonyms, or directory discovery), with auto-detection of the CAB standard-report and PeakQC layouts. Judges every sample against graded standards (ENCODE, method papers, vendor and lab practice), compares replicates by bigWig bin correlation, PCA and peak overlap, optionally checks chromatin-state geography of peaks, and writes an interactive HTML report saying which samples are good, which are not and exactly why; missing metrics are reported as not evaluated, never passed. Deterministic rules, no external API. Use when asked to assess sample quality, replicate reproducibility or outliers of peak data, or to explain QC results."
license: CC-BY-NC-SA-4.0
compatibility: "Requires Python >=3.10,<3.13, local filesystem access and conda/mamba/micromamba. scripts/ensure_env.sh builds a persistent prefix at ~/.cache/cursor-skills/peak-qc-evaluation/conda-env from environment.yml (numpy, pandas, scipy, matplotlib-base, pybigwig, adjusttext) and the scripts re-execute themselves in it. Optional: the reproducible-peaks skill for ChIP-R."
metadata:
  author: "Wojciech Rosikiewicz <rosikiewicz@gmail.com>"
  version: "0.6.3"
  status: draft
  generated_by: skill-forge
  last_reviewed: "2026-12-16"
allowed-tools: shell python
---

# Peak-based QC Evaluation

## Purpose

Give analysts a rigorous, reproducible, evidence-graded evaluation of sample quality and replicate reproducibility for
any peak-based protocol and any peak-calling pipeline, without sending data to an external model.

## When to use

- Are my ChIP-seq / CUT&RUN / CUT&Tag / ATAC samples good? Evaluate the QC of this delivery.
- Here is an nf-core/chipseq (atacseq, cutandrun) or ENCODE output folder: which samples are usable?
- Which replicates are reproducible, and is any replicate an outlier?
- Evaluate these MACS/SEACR peak files and bigWigs together with this metrics or MultiQC table.
- Explain why this sample was flagged in the QC.

## When not to use

- Run a peak-calling pipeline itself (nf-core, ENCODE, MACS, SEACR, the CAB pipelines).
- Differential binding or accessibility analysis.
- Call peaks or compute IDR from BAMs (use `reproducible-peaks` for ChIP-R sets from existing peak files).
- Compute BAM-level metrics (NRF, PBC, TSS enrichment) from scratch; this skill reads them when supplied.
- Plan an experiment or choose sequencing depth before data exist.

## Inputs

One of these routes (details, synonyms and recipes: [references/input-layouts.md](references/input-layouts.md)):

| Route | Give | Notes |
|---|---|---|
| **Manifest** (most reliable) | `--manifest <TSV>`: sample, condition, replicate, target, assay, peaks, peak_type, bigwig, bam, control, is_control, optional metric columns | validated up front (exit 2 on any problem); complete target+condition replaces the review stop |
| **Metrics table** | `--metricsTable <TSV/CSV>` (any column names that map to the synonyms, MultiQC general statistics accepted) plus `--resultsDir` or `--peaksDir`/`--bigwigDir` | peaks and bigWigs matched by sample name, recursively |
| **Discovery** | `--resultsDir` holding one `multiqc_general_stats.txt` | for nf-core-like trees |
| **CAB layouts** (auto-detected) | `--resultsDir` of a CAB standard report (`Stats/*.StatsAll.dat`) or a CAB PeakQC delivery (`Stats/summary_statistics*.tsv`) | slight preference: no flags needed |

Optional: `--protocol chip|cutrun|cuttag|atac` (must agree with the manifest assay), `--sampleSheet` (reviewed metadata;
overrides inference and the manifest), `--stateBed` + `--cellType` (ChromHMM context), `--expectedStates`,
`--expectedPeakCounts`, `--blacklistBed`, `--genome`.

## Persistent runtime environment

`scripts/ensure_env.sh` creates the conda prefix `~/.cache/cursor-skills/peak-qc-evaluation/conda-env/` from
`environment.yml` once (micromamba, then mamba, then conda) and rebuilds it when the spec hash changes. Every
`scripts/pqc_*.py` entry point bootstraps into it through `scripts/skill_env.py`, so calling any Python 3 on a script is
enough. `scripts/run_with_skill_env.sh <script> [args]` runs a script in it explicitly.

```bash
bash "$SKILL_DIR/scripts/ensure_env.sh"                    # create if missing; no-op when ready
bash "$SKILL_DIR/scripts/ensure_env.sh" --force-rebuild    # after a corrupted env or for a clean rebuild
PYTHON="$(bash "$SKILL_DIR/scripts/ensure_env.sh" --print-python)"
```

`PEAK_QC_EVALUATION_SKIP_ENV_BOOTSTRAP=1` disables the bootstrap (use only with an interpreter that already has the
packages, for example in tests). Never install packages into a global or base environment.

## Reproducibility and run reporting (critical)

Every run is a recorded run directory. `scripts/pqc_run.py` does all of this for you: use it unless a step is outside
the evaluation (then use `record_run.py exec` for that step, see
[references/runtime-reproducibility.md](references/runtime-reproducibility.md)).

1. Save the user's request verbatim: `--request "<text>"` or `--agentRequestFile <file>` (stored as `agent_request.txt`).
2. Write your workflow notes (inputs found, manifest decisions, column renames, assumptions) to a file and pass
   `--agentWorkflowFile` (stored as `agent_workflow.md`).
3. Every command runs through `record_run.py exec` (the wrapper does it): `commands.sh`, `logs/commands.log`,
   `logs/commands.jsonl`, `logs/parameters.jsonl`, `logs/versions.jsonl`.
4. The driver writes its own log `qc/logs/pqc_evaluate.log` (command, versions, input route, column mapping, missing
   metrics).
5. Finalise and validate: `run_manifest.json/.md`, **`run_metadata.json`**, `run_summary.json/.md`, `env-explicit.txt`.
   `record_run.py validate` must report a valid run.
6. Read `run_summary.md` and show its key findings, parameters, warnings, versions and the run directory in chat.

**Never edit files in the run directory** (logs, `commands.sh`, paths): the recorder cross-checks them and the run
becomes invalid. Rerun the step instead. Command shapes below are examples, not records.

## Hard rules

1. Quote every threshold with its evidence grade (A consortium standard, B method paper, L lab heuristic or CAB lab
   practice, V vendor, I informational). Never call a lab heuristic or vendor figure an ENCODE standard, and never say
   "FRiP > 1% is an ENCODE requirement": ENCODE sets no FRiP threshold for ChIP-seq.
2. INCONCLUSIVE is not a pass. A missing metric is "not evaluated", never a silent pass: say what is missing and how to
   obtain it. No sample is GOOD while a core rule (depth, mapping, duplication, enrichment) is unevaluated.
3. Never accept inferred target, condition, replicate group or control silently. The driver stops (exit 3) until a
   reviewed sample sheet or a complete manifest exists. Use `--acceptInferred` only on the user's explicit instruction.
4. Never guess a sample list or file assignment for an unknown layout: build a manifest (below) and confirm it with the
   user. Record every column rename in `column_renames.tsv`.
5. Do not send data to an external service and do not use an LLM as judge: verdicts are deterministic rules.
6. A flag is a prompt to look, not a verdict on the experiment: end every flagged sample with a concrete check that
   could overturn it (browser at positive-control loci, replicate comparison, control swap).
7. State the limitations: no IDR, bin size and genome fraction, which cell-type model, which metrics were absent.
8. With two replicates never say which one is the bad one from metrics alone.
9. Check the peak-calling mode against the target before reading peak counts, FRiP or overlap (see Peak-calling mode).
10. An IP sample with no peak file is a SERIOUS integrity finding (`peak_files_missing`), never a quiet INCONCLUSIVE.
    Suspect the pipeline first (failed or killed peak-calling job, moved outputs): read the pipeline logs before
    drawing a library conclusion. Exception: a CAB PeakQC delivery publishes only non-empty filtered peak files, so a
    recorded count (including 0) without a file is graded with that count (`samples_with_zero_peaks_no_file`).

## Building a manifest for an unknown directory

Use this when the delivery is not a CAB layout and the user has no manifest (full procedure: section 8 of
[references/input-layouts.md](references/input-layouts.md)).

1. Inventory through the recorder: `pqc_inputs.py --scanDir <DIR> --outDir <RUN_DIR>/qc/scan` writes
   `manifest.draft.tsv` and `discovery.json` (layout hints, peak files, bigWigs, candidate metrics tables with their
   column mapping). Nothing is evaluated.
2. Check that each sample got the intended peak file (replicate-level or IDR/optimal set; never pooled,
   pseudo-replicate or relaxed p-value sets) and one consistent kind of bigWig.
3. Map metric columns. For unrecognised headers write `<RUN_DIR>/inputs/metrics.prepared.tsv` with canonical names
   and units (FRiP fraction, duplication percent) and log each rename in `<RUN_DIR>/inputs/column_renames.tsv`
   (`source_file`, `original_column`, `canonical_column`, `note`). Values in nested files (ENCODE `qc.json`) are
   copied into manifest columns and logged the same way.
4. Fill condition, replicate, target, assay and control (from the user or the pipeline samplesheet) and save
   `<RUN_DIR>/inputs/manifest.tsv`.
5. Show the manifest and renames to the user and get confirmation, then run with `--manifest`.

## Workflow

### 1. Start a recorded run

```bash
# CAB layout or metrics-table route: ingest, print inferred metadata, stop (exit 3 by design)
"$PYTHON" "$SKILL_DIR/scripts/pqc_run.py" --resultsDir <RESULTS_DIR> --outputRoot <OUT> \
  --request "<the user's request>" [--protocol <P>] [--metricsTable <TSV>]
# continue after review
"$PYTHON" "$SKILL_DIR/scripts/pqc_run.py" --runDir <OUT>/peak-qc-evaluation-<runId> --resultsDir <RESULTS_DIR> \
  --sampleSheet <SHEET> [analysis options]

# manifest route: no review stop when target and condition are declared
"$PYTHON" "$SKILL_DIR/scripts/pqc_run.py" --manifest <MANIFEST> [--resultsDir <DIR>] [--metricsTable <TSV>] \
  --outputRoot <OUT> --agentRequestFile <REQ> --agentWorkflowFile <NOTES> [analysis options]
```

Analysis options: `--genome`, `--genomeFraction`, `--threads`, `--binSize`, `--bigwigSuffix`, `--coverageSet`,
`--stateBed`, `--cellType`, `--stateNames`, `--expectedStates`, `--expectedPeakCounts`, `--blacklistBed`,
`--thresholds`, `--labIdMap`, `--skipSignal`, `--noCache`, `--labelMode`, `--noChipr`, `--chiprScript`.
Deliverables: `<runDir>/QC_results/` (`QC_report.html`, `QC_report.md`, `summary.json`, `tables/`, `figures/`);
working files in `<runDir>/qc/`.

### 2. Review ingest (always)

Read `qc/inputs/ingest_report.json` and the driver log, and tell the user:

- `layout` and `input_route`, layout hints, protocol;
- `column_mapping` (also `column_mapping.tsv`) and `unmapped_columns`; unit conversions and derived metrics in
  `warnings`;
- `metrics_missing` (which metrics are absent for which samples: those rules will be "not evaluated");
- dangling symlinks, unmatched or ambiguous peak files, `samples_without_peak_files`, metric rows merged from MultiQC.

At the review stop, show the inferred target, condition, replicate group and control of every sample (TF names are
usually `unknown`). Correct `qc/inputs/sampleSheet.draft.tsv` (fill `target`, fix groups, name `control_sample`, set
`include=no` for excluded samples; leave `target_class` blank to derive it) and save it as `sampleSheet.tsv`. With
barcode names, ingest suggests lab IDs from a sibling `*LabIDs*` folder or `--labIdMap`; suggestions still need review.

### 3. Evaluation (what the driver does)

Ingest, first assessment (control resolution), replicate analysis (binned bigWig Spearman/Pearson, PCA, outliers,
control and condition contrasts, peak overlap, optional ChIP-R through the `reproducible-peaks` skill), optional
chromatin context, final assessment and report.

- Cost is dominated by reading bigWigs: about 100 s per sample per whole genome (880 MB file, 1,500 bp bins). For more
  than about 20 samples use `--genomeFraction 0.1-0.25` (seeded, recorded) and a batch job.
- Add the context stage only when the cell type is known and a matching state model exists. Never choose a cell type
  for the user. TFs need `--expectedStates`.
- Bin vectors are cached in `qc/replicates/bin_cache`; reruns that change only metadata or thresholds are fast.
- "No rule could be evaluated" or every IP sample INCONCLUSIVE with all rules `NA` means configuration (target class,
  protocol, unmapped metric columns), not data: check those first.
- `--skipSignal` limits the run to peak concordance when bigWigs are absent.

### 4. Read the results in this order

1. `QC_results/summary.json`: verdict counts, samples needing attention, inconclusive samples, dataset findings,
   replicate groups.
2. `QC_results/QC_report.md` and `QC_report.html` (interactive dashboard).
3. `qc/assessment/assessment.json` for the full rule trail of a sample (value, limit, grade, source, remedy, unevaluated
   rules).
4. `qc/replicates/replicates.json` and the figures for the replicate narrative.

Check: the verdict counts add up to the number of samples; every CAUTION/POOR sample has a stated cause; no GOOD sample
has a core rule missing; the replicate groups in the report equal the reviewed sheet or manifest.

### 5. Tell the user

In this order: what was run (layout, input route, protocol, samples, cell-type model, bin size, genome fraction);
counts per verdict; each CAUTION/POOR sample with cause, grade and the check to do; INCONCLUSIVE samples and the
missing evidence; metrics not evaluated for the whole dataset; replicate groups with verdict, median Spearman and any
outlier; dataset findings; limitations; the path of `QC_report.html` and the run directory. Offer the handoffs:
ChIP-R reproducible peaks (`reproducible-peaks`), a locus check in a genome browser, BAM-level metrics from the
upstream pipeline, and a sample-swap evaluation when the signals in the next section appear.

## Hand-off: suspected sample swap or contamination

This skill judges each library on its own and compares replicates; it cannot tell a swapped or contaminated library
from a failed one. Hand off to a sample-swap evaluation (the `sample-swap-evaluation-std` skill, when installed) when
the run shows any of:

- a control (IgG, input) with visible enrichment: `peaks_control` WARN/FAIL, or a control that correlates with the IPs
  of a target more than with the other controls;
- a replicate outlier (or a library whose mean Spearman to its group is below 0.25) whose own depth, duplication and
  fragment metrics are normal;
- in one batch, an IP that looks like a control and a control that looks like an IP (a possible inverted pair);
- a library that clusters with another target or condition in the PCA.

Run it on the same BAMs and bigWigs, with all batches of the project in one sample sheet (signatures are built
leave-batch-out). Until then, report these libraries as "QC signal compatible with a swap or contamination, not
tested" and do not call a swap from QC metrics alone: a failed IP also looks like a control, and only a partner that
gained the missing signal, or a genotype from another individual, supports a swap.

## Peak-calling mode

The expected mode comes from `assets/knownBroadPeakTargets.txt` (broad: H3K27me3, H3K36me3, H3K9me3, ATRX, ...) and
`assets/knownMixedPeakTargets.txt` (either: H3K4me1, H3K27ac, BRD4, Pol II, ...); every other target is narrow. The
sheet or manifest column `peak_mode` overrides it.

- `peak_mode` (grade L, FAIL when the primary peak set is in the other mode); the primary set is chosen in the
  expected mode when both exist.
- `peak_clustering` (grade L, WARN, provisional): narrow calls clustering inside broad domains.
- `control_dependent_calls` (INFO): control-paired and no-control counts differ more than 5-fold for a broad target.
- A non-histone ChIP target with expected broad mode is graded as `chip_tf_broad` (TF depth, broad FRiP limit, no
  NSC/RSC rule, 5 kb bins).

Peak counts, FRiP and overlap of a broad target called in narrow mode describe the calling choice, not the library:
recommend a broad-mode re-call (MACS2/MACS3 `--broad`, SICER, SEACR) before judging. Generic `.bed`/SEACR files take
the expected mode or the manifest `peak_type`.

## Calibration notes for edits

Limits live in `assets/thresholds.json` with a `source` and grade per rule. For a project-specific policy, copy the
file, edit it and pass `--thresholds` (the copy used is saved as `thresholds.used.json`); do not edit the bundled file
for one project. A vendor figure may never FAIL on its own. New column names go into `COLUMN_SYNONYMS` in
`scripts/pqc_common.py` with a test.

The shared dashboard core (`scripts/qc_dashboard_core.py`, `assets/dashboard_core.js`, `assets/dashboard_core.css`,
`assets/core_manifest.json`) is identical across the CAB QC-evaluation skills and hash-checked by the tests: do not edit
it in one skill. The report logo is `assets/logo.svg`.

## Outputs

- `QC_results/QC_report.html`: self-contained interactive dashboard with a report-wide search box (scorecards, library and signal charts, per-target
  replicate heatmaps and PCA, evidence inventory with available, derived and missing tests, methods, provenance).
- `QC_results/summary.json`, `QC_report.md`, `tables/` (verdicts, rule results, replicate tables, ChIP-R BEDs),
  `figures/` (PNG 300 dpi and PDF).
- `qc/inputs/samples.tsv`, `ingest_report.json`, `column_mapping.tsv`, `sampleSheet.draft.tsv`.
- Run record: `run_metadata.json`, `run_manifest.*`, `run_summary.*`, `commands.sh`, `logs/`, `run_parameters.json`,
  `thresholds.used.json`. Full list: [references/output-contract.md](references/output-contract.md).

## Domain knowledge (read before explaining results)

- [references/qc-standards.md](references/qc-standards.md): graded standards per protocol; what ENCODE does and does
  not require.
- [references/interpretation-guide.md](references/interpretation-guide.md): failure signatures, assay cautions,
  decision aid, troubleshooting.
- [references/replicate-reproducibility.md](references/replicate-reproducibility.md): bins, statistics, outlier rule,
  calibration, limits.
- [references/input-layouts.md](references/input-layouts.md): routes, manifest, synonyms, units, discovery, recipes.
- [references/validation-evidence.md](references/validation-evidence.md): what was tested and known gaps; read before
  claiming validation for CUT&Tag, deep ATAC or a new pipeline layout.

## Quality checks

- `python -m pytest tests -q` passes (99 tests in 0.6.0: CAB layouts, manifest, MultiQC, missing metrics, rules,
  replicates, report, frozen dashboard core hashes).
- `record_run.py validate` reports a valid run, and `run_metadata.json` exists in the run directory.
- Scan `qc/logs/pqc_evaluate.log` and `logs/commands.log` for `ERROR`, `SERIOUS` and `WARNING` lines and report them.
- No verdict is GOOD when a core rule could not be evaluated; every flag shows value, limit, grade and source.
- The report states what was not evaluated; the input route and column mapping are in the log.
- No data is sent to an external service; outputs stay outside the skill directory.

## Failure and escalation

- **Manifest invalid (exit 2).** The message lists every problem (missing files, duplicate samples, unknown controls,
  mixed assays). Fix the manifest and rerun; do not drop rows silently.
- **Layout not recognised (exit 2).** Run `--scanDir`, build a manifest, confirm with the user.
- **Several MultiQC tables found.** Choose one with `--metricsTable` and say which.
- **Metadata cannot be inferred (exit 3).** Show the inferred table, get corrections, save a sample sheet, rerun.
- **Core metrics missing.** Samples are INCONCLUSIVE; list the metrics and ask for the pipeline table that has them
  (MultiQC general statistics, ENCODE `qc.json`, a CAB report) or a manifest column.
- **Environment build fails.** Report the `ensure_env.sh` output; check that conda/mamba/micromamba is on `PATH`; retry
  with `--force-rebuild`. Do not fall back to a global install.
- **Dangling peak or bigWig links.** Report them; do not evaluate those samples as if the evidence existed.
- **Sparse coverage (few non-zero bins).** Signal correlation is uninformative; use peak overlap as supporting evidence
  only and recommend deeper sequencing.
- **Only two replicates disagree.** The atypical one cannot be identified; ask for a third replicate or a locus check.
- **State model does not match the cell type.** Do not run the context stage.
- **bigWigs disagree on chromosome lengths.** Stop: the samples were not produced against one reference.
- **A sample has no peak file (`peak_files_missing`).** Check the pipeline logs and whether outputs moved; re-run peak
  calling before judging the library.
- **A broad target has only narrow calls.** Recommend a broad-mode re-call; keep the narrow result for comparison only.
- **Missing bundled helper or asset.** Stop and repair the package; do not read code from another checkout.

## Attribution

Report credits in three layers (see [references/citations.md](references/citations.md) and
[docs/attribution.md](../docs/attribution.md)):

1. **Methods and standards:** ENCODE data standards and Landt et al. 2012 (*Genome Res*); Kharchenko et al. 2008 for
   NSC/RSC; ChIP-R (Newell et al.) when reproducible peaks were produced; ChromHMM/Roadmap when the context stage ran;
   pyBigWig for signal access. Input formats of MACS, SEACR, SICER, MultiQC and nf-core are parsed, not run.
2. **Skill package:** CAB-aiSkills `peak-qc-evaluation`; credit the skill author(s) from [AUTHORS.md](../AUTHORS.md)
   and `metadata.author`. Rules graded L come from CAB lab practice.
3. **Bundled scripts:** per-file headers in `scripts/` and `tests/`.
