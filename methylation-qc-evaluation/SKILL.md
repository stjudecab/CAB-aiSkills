---
name: methylation-qc-evaluation
description: "Critically evaluate per-sample quality of DNA methylation sequencing (bisulfite WGBS/RRBS/capture, EM-seq, TAPS, Illumina 5-base; whole-genome or targeted) from any pipeline: nf-core/methylseq (Bismark or bwa-meth), Bismark reports, MethylDackel, Biscuit, MultiQC or Picard/Qualimap metrics via a reviewed manifest, with auto-detection of CAB TwistBFX-style deliveries. Judges yield, mapping, duplication, depth, conversion (non-CpG and lambda/pUC19 controls), M-bias, CpG coverage, methylation distribution, replicate concordance and on-target metrics against graded thresholds (ENCODE WGBS, NEB, TAPS, Illumina DRAGEN, CAB), lists which QC evidence exists, is derived or is missing, and gives each sample a POOR, CAUTION, ACCEPTABLE, GOOD or INCONCLUSIVE verdict in an interactive HTML report. Deterministic rules, no external API. Use when asked whether methylation samples are good, whether conversion worked, which replicates are discordant, or why a sample was flagged."
license: CC-BY-NC-SA-4.0
compatibility: "Python 3.10-3.12 with numpy, pandas, matplotlib and pytest in a persistent venv (bash scripts/ensure_env.sh; cache ~/.cache/cursor-skills/methylation-qc-evaluation/venv/; environment.yml is an equivalent Conda spec). Local filesystem only; no network after setup. MethylDackel, Bismark, Picard and samtools are optional and only named as gap-filling commands, never run."
metadata:
  author: Wojciech Rosikiewicz <rosikiewicz@gmail.com>
  version: "0.5.0"
  status: draft
  generated_by: skill-forge
  last_reviewed: "2026-12-14"
allowed-tools: shell python
---

# Methylation QC Evaluation

## Purpose

Give analysts a graded, reproducible, evidence-based QC verdict per methylation sample and replicate group, plus an
inventory of which QC evidence exists, was derived, or is missing, whatever pipeline produced the data.

## When to Use

- Are my WGBS / EM-seq / TAPS / 5-base samples good? Evaluate the QC of this methylation run (nf-core/methylseq, Bismark,
  MethylDackel, Biscuit, MultiQC table, CAB TwistBFX delivery).
- Was bisulfite or enzymatic conversion complete in these libraries?
- Which methylation replicates are outliers or poorly concordant?
- What QC evidence is available for this run and what is missing?
- Explain why this methylation sample was flagged.

## When Not to Use

- Running an aligner or methylation pipeline (Bismark, bwa-meth, TwistBFX): use your pipeline, then evaluate its outputs here.
- Differential methylation, DMR calling, Illumina methylation arrays, single-cell methylation QC.
- Peak-based ChIP/ATAC/CUT&RUN QC (use `peak-qc-evaluation`) or RNA-seq QC (use `expression-qc-evaluation`).

## Required Inputs

One of two layouts ([references/input-contract.md](references/input-contract.md)):

- **CAB TwistBFX-style delivery** (auto-detected): `--deliveryDir` holding `STATS/metadata_summary_table[.extended].tsv`
  plus a reviewed `--sampleSheet` (TSV: `ID`, `GROUP`, `PROTOCOL` bs|emseq|taps|5base, `SCOPE` wgs|targeted).
- **Any other pipeline**: a reviewed `--manifest` (TSV): `sample`, `group`, `protocol`, `library_type` (wgs|targeted), optional
  `replicate`, and per-sample file columns (`cpg`, `bismark_report`, `dedup_report`, `splitting_report`, `mbias`,
  `mbias_log`, `qualimap`, `picard_dup`, `picard_align`, `picard_wgs`, `picard_hs`, ...). Example:
  `examples/manifest.example.tsv`.
- `assets/rules.json` (bundled rule table).

## Optional Inputs

- `--metricsTable` (repeatable): one-row-per-sample TSV/CSV (own export or MultiQC general stats); columns are mapped by a
  synonym table (Bismark, MultiQC, Picard, Qualimap and generic names) to canonical metrics.
- `--columnRenames`: `column_renames.tsv` (original, canonical, scale, offset, file) for columns the synonyms miss.
- `--controls` TSV or `--controlProfile` (`neb_emseq`, `bacterial_unmethylated`, `zymo_graded`): which controls are
  methylated or unmethylated. Without them controls are shown, not judged.
- `--genome` (hg19|hg38|mm10|mm39) or `--refCpgCount N`: absolute CpG baseline; `--cpgStrandMode`, `--chroms`, `--minCov` (10),
  `--skipCpg`, `--runName`.
- `--contextConversion` (`auto` | `off`, default `auto`): derive CHG / CHH methylation per sample from delivered CHG and
  CHH bedGraphs (TwistBFX `METHYLATION/Coverage_bdg/`, manifest `chg_file`/`chh_file`) when no report gives them; also
  fills the non-CpG conversion proxy when it is missing. `--threads N` (1) reads several bedGraphs at once.

Sheet/manifest options: `NAME`, `ROLE` (`sample` | `control_library`), `INCLUDED`, `PAIRED`, `EXPECTED_CPG_MIN/MAX` (default
30-70%), `CH_METHYLATION_EXPECTED` (`yes` switches off the non-CpG proxy), `INVERTED` (`yes` for percent-unmodified calls).

## Hard Rules

1. Quote every limit with its evidence grade: A consortium standard (ENCODE WGBS), B kit/method documentation (NEB EM-seq,
   TAPS paper, Illumina DRAGEN 5-base, Ziller 2015), C CAB standard (97% non-CpG conversion; typical values of the
   TwistBFX column reference), V community practice (capped at WARN), L lab default awaiting review, I informational.
   Never present a V or L line as a consortium standard.
2. INCONCLUSIVE is not a pass. A core rule (depth or target depth, mapping rate, non-CpG conversion or background) whose metric is missing
   prevents GOOD. A metric no input provides is reported as not assessed, never filled with a default.
3. PROTOCOL and SCOPE come from the reviewed sheet or manifest; missing or unknown values stop the run (exit 2).
   `propose-sheet` / `propose-manifest` write drafts with an `INFERRED` column that the run refuses until a human removes it.
4. Control expectations are never guessed: they come from `--controls` or `--controlProfile`. phiX is never a conversion control.
5. Bisulfite / EM-seq: conversion is judged on non-CpG cytosines against the CAB standard (>= 97% conversion, i.e. non-CpG
   methylation <= 3%); below it is a critical FAIL (grade C). Lambda-type kit controls use the stricter `ctrl_unmeth_kit` lines.
   TAPS / 5-base convert modified cytosines, so non-CpG cytosines are never conversion targets: the same 3% line is applied as
   a false-positive background (`background_noncpg`), never reported as conversion. Their conversion is judged only on a
   CpG-methylated control with declared expectations (`ctrl_meth`); without one the inventory lists `modc_conversion` as
   missing and the verdict is capped at ACCEPTABLE.
6. Never claim a test was run that was not: the evidence inventory labels every test per sample AVAILABLE, DERIVED,
   DERIVED_FAILED, MISSING_RUNNABLE, MISSING_NEEDS_INPUT, NOT_APPLICABLE or AVAILABLE_NOT_PARSED.
7. Never name the atypical replicate from two samples; no outlier is named from fewer than three.
8. A flag is a prompt to look: every flagged sample ends with a decision aid. No data leaves the machine; no language model
   judges the samples.
9. CpG coverage fractions state their baseline ('1'): reference genome CpGs (doubled for strand-split tables), the panel CpG
   count, `--refCpgCount`, or, as a relative fallback, the CpGs seen in the run (shown, not judged). Tool-reported CpG
   fractions from a metrics table are shown, not judged.
10. `ROLE=control_library` samples are judged on control rules only and left out of CpG cohorts and replicate comparisons.
11. Malformed manifests, unknown canonical names, out-of-range values (a percentage under a fraction name) and duplicate
    sample rows stop the run with an actionable message; ambiguous columns (`conversion_rate`, FastQC duplication) are
    logged and never mapped.

## Workflow

1. **Environment**: `bash scripts/ensure_env.sh` once (later runs reuse the cache; Python CLIs re-exec into it via
   `scripts/skill_env.py`; or call `bash scripts/run_with_skill_env.sh scripts/mqc.py ...`).
2. **Run directory**: create `agentResults/methylation-qc-evaluation-<YYYYMMDDTHHMMSSZ>/`; write the verbatim prompt to
   `agent_request.txt`; start `agent_workflow.md`. With the recorder: `record_run.py init` (see Reproducibility).
3. **Detect the layout**: a TwistBFX-style delivery has `STATS/metadata_summary_table*.tsv`. Then draft and review a sample
   sheet: `python scripts/mqc.py propose-sheet --deliveryDir <DIR> --out <RUN_DIR>/sampleSheet.tsv`.
4. **Any other layout: build a manifest** ([input-contract.md section 8](references/input-contract.md#8-agent-steps-build-a-manifest-from-an-unknown-directory)):
   1. list the tree read-only and identify the pipeline and sample IDs;
   2. `python scripts/mqc.py propose-manifest --deliveryDir <DIR> --out <RUN_DIR>/manifest.tsv` (draft from file names;
      candidate MultiQC tables are logged);
   3. confirm protocol, library type, groups, controls design and one CpG table per sample with the user; delete `inferred`;
   4. check metrics-table headers and sample IDs (write `<RUN_DIR>/prepared/*.tsv` if IDs differ); map unrecognised QC columns
      in `<RUN_DIR>/column_renames.tsv` with the right scale;
   5. record the inventory, mapping and decisions in `agent_workflow.md`.
5. **Inventory** (no judging): `python scripts/mqc.py inventory (--deliveryDir D --sampleSheet S | --manifest M ...) --out <RUN_DIR>/qc/evidence_inventory.tsv`;
   read the log for unmapped columns and missing metrics before evaluating.
6. **Evaluate**:

   ```bash
   python scripts/mqc.py evaluate --manifest <RUN_DIR>/manifest.tsv [--metricsTable <T> ...] [--columnRenames <RUN_DIR>/column_renames.tsv] \
     --rules assets/rules.json --outDir <RUN_DIR>/qc [--genome hg38 | --refCpgCount N] [--controlProfile neb_emseq | --controls <TSV>] [--runName <LABEL>]
   python scripts/mqc.py evaluate --deliveryDir <DELIVERY> --sampleSheet <SHEET> --rules assets/rules.json --outDir <RUN_DIR>/qc ...
   ```

   Exit 0 on success, 2 on invalid inputs. CpG tables are read once and cached in `qc/derived/`; allow ~1-2 min and a few
   GB of memory per 30M-CpG sample (`--chroms chr1` for a quick look). CHG / CHH bedGraphs are streamed once (about 20-30 min
   of CPU per 45x whole-genome sample, under 1 GB per worker; 10 samples took 29 min with 8 threads) and cached in `qc/derived/context_cache.json`; `--threads N` reads N at
   once, `--contextConversion off` skips them. On a batch scheduler request `--threads` cores and the total memory (about
   7 GB was observed for ~200 samples, 13 GB for 10 whole-genome samples); split very large cohorts into batches.
   To rerun into a new folder (for example after a skill update) without rereading the tables, copy the previous run's
   `qc/derived/` into the new `--outDir` first: caches are keyed by input path, size, mtime and parameters and are reused
   only when all match (10 WGS samples: 17 s instead of 46 min).
7. **Verify**: exit 0; `qc/QC_report.html`, `qc/summary.json`, `qc/tables/*.tsv` and `qc/logs/mqc.log` exist; scan the log for
   WARNING/ERROR (missing metrics are expected warnings and must be reported); with the recorder, `finalize` and `validate`.
8. **Report**: run directory, layout, column mapping, verdict counts, flagged samples with reasons, missing evidence,
   parameters, versions. Exclusion decisions stay with the analyst.

## Scripts

| Script | Purpose |
|---|---|
| `scripts/mqc.py` | CLI: `propose-sheet`, `propose-manifest`, `inventory`, `evaluate`; logs to `<outDir>/logs/mqc.log` and `logs/commands.log` |
| `scripts/mqc_generic.py` | manifest, metrics-table synonyms, Bismark/Qualimap/Picard/MethylDackel parsers, CpG table formats |
| `scripts/mqc_inputs.py` | sample sheet, layout detection, TwistBFX readers, evidence inventory |
| `scripts/mqc_metrics.py`, `mqc_assess.py`, `mqc_reference.py` | metrics, rule engine and verdicts, CpG baselines |
| `scripts/mqc_plots.py`, `mqc_report.py`, `mqc_dashboard.py`, `qc_dashboard_core.py` | figures, tables, HTML dashboard (shared core, do not edit in one skill only) |
| `scripts/mqc_refcount.py` | count CpGs of a FASTA / BED panel (builds `assets/reference_cpg_counts.json`) |
| `scripts/record_run.py` | run recorder (request, commands, parameters, versions, `run_metadata.json`) |
| `scripts/ensure_env.sh`, `skill_env.py`, `run_with_skill_env.sh` | persistent venv helpers |
| `scripts/check_dashboard.js` | optional jsdom check of the report (needs node + jsdom) |

## Output Format

Under `--outDir`: `QC_report.html` (self-contained dashboard with the CAB aiSkills logo: overview, samples, sample evidence,
library and coverage, conversion and controls, M-bias, replicates, evidence inventory, methods and thresholds,
provenance), `QC_report.md`, `summary.json`, `tables/` (sample_metrics, sample_verdicts, rule_results, replicate_groups,
replicate_pairs, evidence_inventory, controls, input_sources, input_mapping), `figures/` (300-dpi PNG + PDF), `derived/`
(CpG cache, `context_cache.json`), `logs/mqc.log`, `logs/commands.log`. Rules at a glance: [references/qc-rules.md](references/qc-rules.md).

## Persistent Runtime Environment

| Item | Value |
|---|---|
| Cache | `~/.cache/cursor-skills/methylation-qc-evaluation/venv/` |
| Spec | `requirements.txt` (pinned; `environment.yml` equivalent) |
| Setup / rebuild | `bash scripts/ensure_env.sh` / `bash scripts/ensure_env.sh --force-rebuild` or `rm -rf ~/.cache/cursor-skills/methylation-qc-evaluation` |
| Tests | set `METHYLATION_QC_EVALUATION_SKIP_ENV_BOOTSTRAP=1` to use an already provisioned interpreter |

## Reproducibility and documentation (CRITICAL)

Every run leaves under the run directory:

1. `agent_request.txt` (verbatim prompt) and `agent_workflow.md` (inventory, column mapping, manifest decisions, exact CLI);
2. agent-prepared inputs when used: `manifest.tsv`, `column_renames.tsv`, `prepared/*`;
3. `qc/logs/mqc.log` (script log: layout, mapping, overrides, missing metrics) and `qc/logs/commands.log`;
4. `run_metadata.json`, written by `scripts/record_run.py finalize` (with `logs/commands.log`, `run_manifest.*`,
   `run_summary.*`), following [references/runtime-reproducibility.md](references/runtime-reproducibility.md): `init` before
   the first command, every command through `exec`, a `pip freeze --all` snapshot, `finalize`, then `validate`.

Command shapes in this file are examples; only commands captured by the recorder establish what was done.

## Attribution

Report separately: (1) the threshold sources and the tools that produced the inputs (ENCODE WGBS, NEB, Liu et al. 2019,
Illumina DRAGEN, Ziller et al. 2015; Bismark, MethylDackel, Biscuit, Picard, Qualimap, MultiQC as applicable;
[references/citations.md](references/citations.md)); (2) the CAB-aiSkills `methylation-qc-evaluation` skill (AUTHORS.md /
`metadata.author`) for the workflow and evaluator. Never credit the skill author for the standards or tools.

## Quality Checks

- Every sample of the sheet/manifest is found (TwistBFX summary table or manifest files); a mismatch stops the run.
- The detected layout and the metric mapping are in `logs/mqc.log`, `tables/input_sources.tsv` and `tables/input_mapping.tsv`;
  unmapped or ambiguous columns were reviewed.
- Missing core evidence yields INCONCLUSIVE, never GOOD; missing metrics are named in the report and log.
- Every limit has an evidence grade; grade V is capped at WARN and grade I never changes a verdict.
- Controls are judged only against user-given expectations; phiX is never a conversion control.
- TAPS / 5-base reports never call the non-CpG level "conversion"; their conversion comes from a methylated control or is listed as unverified.
- Unjudged controls far (>= 20 points) from the other samples' median are named as an informational finding, never a verdict.
- Replicate verdicts never name the bad replicate from two samples.
- `run_metadata.json`, `qc/logs/mqc.log` and the deliverables exist; no unexplained WARNING/ERROR in the log.
- `python -m pytest tests scripts/test_mqc.py -q` passes in the skill environment.

## Failure and Escalation

- **`no STATS/metadata_summary_table... this is not a CAB TwistBFX-style delivery`**: build a manifest (Workflow step 4).
- **`manifest lacks required column(s)` / `not recognised` / `does not exist` / `INFERRED`**: fix the manifest as listed; ask the
  user for protocol or library type, never guess.
- **`... is outside 0-1 (a fraction 0-1 is expected ...)`**: the column holds percent; map it with scale 0.01 in `column_renames.tsv`.
- **`occur in more than one row`**: prepare a one-row-per-sample table under `prepared/`.
- **`cannot read per-CpG counts`**: give a table with methylated/unmethylated counts (MethylDackel bedGraph, Bismark `.cov`
  or `CpG_report`, Biscuit CpG bed) or set `cpg_format`.
- **No control expectations**: controls are shown, not judged; ask which controls the kit used. For TAPS / 5-base this also
  leaves conversion unverified (verdicts capped at ACCEPTABLE): ask which spike-in is CpG-methylated (for example M.SssI-treated
  lambda or pUC19) and pass it with `--controls`.
- **Lambda methylated and pUC19 unmethylated**: dataset finding; confirm the control design, do not swap labels.
- **CpG table unreadable**: inventory shows DERIVED_FAILED; verdicts use the remaining evidence.
- **CHG / CHH bedGraph unreadable** (corrupt gzip, no rows): `context_conversion` is DERIVED_FAILED for that sample and
  a finding names the file; rerun with `--contextConversion off` to skip it.
- **`delivered non-CpG ... differs from CHG+CHH bedGraphs`**: the two sources disagree by more than 0.5 points; check which
  contigs the delivery's value excludes before trusting either.
- **`Need Python 3.10-3.12 on PATH`** (ensure_env.sh): install one or set `METHYLATION_QC_EVALUATION_PYTHON=/path/to/python3.x`.
- **pip install fails during setup** (no network or proxy): build `environment.yml` with micromamba/conda into the cache path
  instead, or run on a host with package access.
- **Matplotlib cache not writable**: set `MPLCONFIGDIR` to a writable folder.
- **The recorder cannot write a required file**: mark the run incomplete; do not report it as reproducible.
