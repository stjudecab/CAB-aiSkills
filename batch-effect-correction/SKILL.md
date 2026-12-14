---
name: batch-effect-correction
description: Remove technical batch effects from feature x sample matrices with ComBat, ComBat-Seq, or limma removeBatchEffect, using a Bioconductor R CLI (sva/limma) or a Python CLI (InMoose, with pyComBat fallback). Accepts a standard sample/batch/group metadata table or a positional contrast/batch/group/sample design and can correct each contrast separately. Use for RNA-seq or peak count matrices, merged quantification tables, or log-scale expression when the user asks to remove batch, run, lab, or processing-date effects before downstream QC, clustering, or visualization.
license: CC-BY-NC-SA-4.0
compatibility: Conda-family tool (micromamba, mamba, or conda) for the persistent environment at ~/.cache/cursor-skills/batch-effect-correction/conda-env/ (Python 3.11, pandas, numpy, patsy, InMoose 0.9.1; R >=4.4 with Bioconductor sva >=3.50, limma, optparse). First build needs network. Python-only use is possible with requirements.txt. Local filesystem only.
metadata:
  author: Wojciech Rosikiewicz <rosikiewicz@gmail.com>
  version: "0.3.0"
  status: draft
  generated_by: skill-forge
  last_reviewed: "2026-12-14"
allowed-tools: shell python
---

# Batch effect correction

## Purpose

Portable batch correction for any numeric feature x sample matrix: Bioconductor **ComBat / ComBat-Seq /
limma removeBatchEffect** (reference R implementation, `scripts/batch_correct.R`) and Python ports of
ComBat and ComBat-Seq from **InMoose** (`scripts/batch_correct.py`). On the bundled example, Python
ComBat-Seq output is identical to R `sva::ComBat_seq`.

## When to Use

- Correct sequencing run, lab, instrument, or processing-date batches on a merged count or expression matrix.
- Apply ComBat-Seq to **raw counts** (RNA-seq genes, ChIP/ATAC/CUT&RUN peak counts).
- Apply ComBat or limma to **log-scale** data (log2 counts, log2(TPM+1), microarray-like values).
- Replace a pipeline's internal batch-correction step with explicit, logged inputs and outputs.

## When Not to Use

- Batch is **fully confounded** with the biological effect (each condition in its own batch): no method can
  separate them; say so and stop, or use only the reduced methods with a written caveat
  ([references/method-selection.md](references/method-selection.md)). Never use `combatSeq_full` / `--full-mod` here.
- Batch is already a covariate in the downstream differential model (DESeq2, edgeR, limma): avoid double correction.
- Single-batch data (at least two batch levels are required).
- Differential testing itself: this skill only adjusts the matrix.

## Required Inputs

- **Matrix** (TSV): features as rows, samples as columns, first column = feature IDs ([references/metadata-format.md](references/metadata-format.md)).
- **Metadata** (TSV): at least sample ID and batch; optional `group` (biology to preserve) and `contrast`.
- **Data scale**: raw counts or log-scale. Ask if unclear; it decides the method.

## Optional Inputs

- **Backend**: `r` (default for publication-grade results) or `python`.
- **Method**: R `combat`, `limma`, `combatSeq`, `combatSeq_full`; Python `combat`, `combat_seq` (`--full-mod` = `combatSeq_full`).
- **Design format**: `standard` (named columns, default) or `diffpeak` (positional columns contrast, batch, group, sample).
- **Column names**: `--sample-col`, `--batch-col`, `--group-col`, `--contrast-col`.

## Persistent runtime environment (CRITICAL)

Build once, then reuse (do not create environments per run):

```bash
bash scripts/ensure_env.sh                    # creates/reuses ~/.cache/cursor-skills/batch-effect-correction/conda-env/
PY="$(bash scripts/ensure_env.sh --print-python)"
bash scripts/run_with_skill_env.sh Rscript scripts/batch_correct.R --help
bash scripts/ensure_env.sh --force-rebuild    # only when environment.yml changed or the cache is broken
```

`scripts/batch_correct.py` calls `skill_env.bootstrap()` and re-executes itself with the cached interpreter.
Set `BATCH_EFFECT_CORRECTION_SKIP_ENV_BOOTSTRAP=1` only for tests or a pre-provisioned interpreter.

## Workflow

1. **Validate inputs.** Matrix headers must match metadata sample IDs exactly; at least two batches;
   inspect whether batch and group are confounded (cross-tabulate batch x group).
2. **Choose method and backend** with [references/method-selection.md](references/method-selection.md):
   counts -> `combatSeq` (R) / `combat_seq` (Python); log-scale -> `combat` or `limma` (R only).
3. **Set up the run record** (before any command; see
   [references/runtime-reproducibility.md](references/runtime-reproducibility.md)):
   create `agentResults/`, save the verbatim prompt to a request file, then
   `"$PY" scripts/record_run.py init --outputRoot agentResults --skillDir <skillDir> --requestFile <file> --requestCapture verbatim`.
   Write inspection notes, confounding check, method choice, and the exact CLI into `<runDir>/agent_workflow.md`.
4. **Run the correction through the recorder** (`record_run.py exec ... --category workflow --parameter ... --`):

   R (reference):
   ```bash
   bash scripts/run_with_skill_env.sh Rscript scripts/batch_correct.R \
     -i counts.tsv -m metadata.tsv -o "$RUN_DIR/counts.batch_corrected.tsv" --method combatSeq
   ```
   Positional contrast/batch/group/sample design, corrected per contrast:
   ```bash
   bash scripts/run_with_skill_env.sh Rscript scripts/batch_correct.R \
     -i counts.tsv -m design.tsv --design-format diffpeak -o "$RUN_DIR/counts.corrected.tsv" --method combatSeq
   ```
   Python (InMoose):
   ```bash
   "$PY" scripts/batch_correct.py -i log_expr.tsv -m metadata.tsv -o "$RUN_DIR/log_expr.corrected.tsv" \
     --method combat --data-scale log
   "$PY" scripts/batch_correct.py -i counts.tsv -m metadata.tsv -o "$RUN_DIR/counts.corrected.tsv" \
     --method combat_seq --data-scale counts
   ```
   `batch_correct.py` writes `<runDir>/logs/batch_correct.log` (directory from `--outputDir`, default: parent of `-o`).
5. **Record versions and environment**: a `provenance` command capturing R/sva/limma or InMoose versions,
   `record-version` for each, and an `environment` command writing `conda list --explicit -p <prefix>`.
6. **QC (recommended)**: PCA or sample correlation on top-variable features before vs after; batch should no
   longer dominate PC1/PC2 while groups stay separable. Report if biology collapses.
7. **Finalize and validate**: `record_run.py finalize --summaryFile ...` (writes `run_metadata.json`,
   `run_manifest.*`, `run_summary.*`), then `record_run.py validate`. Display the key parts of `run_summary.md`.

## Scripts

- `scripts/batch_correct.R`: Bioconductor reference; flags `-i/-o/-m`, `--method combat|limma|combatSeq|combatSeq_full`,
  `--design-format`, column flags, `--no-log-transform` (input already log-scale), `--inplace`. `combat`/`limma` on counts
  log2(x+1)-transform internally and back-transform to rounded counts. Writes only `-o`.
- `scripts/batch_correct.py`: Python ComBat (`inmoose.pycombat_norm`, fallback `combat.pycombat`) and ComBat-Seq
  (`inmoose.pycombat_seq`); flags `--method`, `--data-scale log|counts`, `--full-mod`, `--par-prior/--no-par-prior`,
  `--round-counts/--no-round-counts`, column flags, `--outputDir`. Writes `-o` and `logs/batch_correct.log`.
- `scripts/record_run.py`: run recorder (`init`, `exec`, `record-parameter`, `record-version`, `record-action`, `finalize`, `validate`).
- `scripts/ensure_env.sh`, `scripts/skill_env.py`, `scripts/run_with_skill_env.sh`: persistent environment helpers.

## Output Format

- Corrected matrix (TSV): same features, samples, column order, and feature ID header as the input. Count methods
  write non-negative integers; `combat`/`limma` with `--no-log-transform` (R) or `--data-scale log` (Python) stay on the input scale.
- Samples absent from metadata are passed through unchanged (logged as a warning in R).

## Reproducibility and documentation (CRITICAL)

Each run directory `agentResults/batch-effect-correction-<runId>/` must contain:

1. `run_metadata.json` (repository-standard summary, written by `record_run.py finalize`),
2. `run_manifest.json` / `run_manifest.md`, `run_summary.json` / `run_summary.md`, `commands.sh`,
3. `logs/commands.log`, `logs/commands.jsonl`, `logs/parameters.jsonl`, per-step `logs/*.stdout.log` / `*.stderr.log`,
   and `logs/batch_correct.log` for Python runs,
4. `agent_request.txt` (verbatim prompt) and `agent_workflow.md`,
5. the corrected matrix and the resolved environment snapshot.

In the user summary list the run directory, corrected matrix, method, design columns, confounding assessment, and
R/sva/limma or InMoose versions from `run_metadata.json`.

## Quality Checks

- Output has the same features and samples as the input; no NaN/Inf (both scripts fail fast on non-finite values).
- At least two batch levels in every corrected subset; confounding assessed and reported.
- Count outputs are non-negative integers.
- `run_metadata.json`, `logs/commands.log`, and the script/step logs exist; `record_run.py validate` passes.
- No WARNING/ERROR lines in the logs unless explained (a confounding warning must be reported to the user).

## Failure and Escalation

- `No Python ComBat implementation found` / `ComBat-Seq in Python requires InMoose`: run `bash scripts/ensure_env.sh`, or use the R backend.
- `package 'sva' was installed before R 4.0.0` or `could not find function "ComBat_seq"`: an old sva build was solved;
  `bash scripts/ensure_env.sh --force-rebuild` (environment.yml pins `bioconductor-sva>=3.50`).
- `Need >=2 matrix samples listed in metadata` / `No subset could be corrected`: matrix headers and metadata sample IDs differ; fix names.
- `Need >=2 batch levels`: only one batch present in the (sub)set; correction is not applicable.
- `combat_seq needs raw non-negative integer counts`: input is normalized or log-scale; use `combat` with `--data-scale log`.
- Confounded batch and group (warning in the Python log, or visible in the cross-tab): stop and explain; never use the full model.
- Environment creation killed (exit 137/143): see the message from `ensure_env.sh` (more memory, mamba/micromamba, libmamba solver).

## Resources

- [references/method-selection.md](references/method-selection.md): which method for which data and design.
- [references/metadata-format.md](references/metadata-format.md): matrix and metadata layouts.
- [references/runtime-reproducibility.md](references/runtime-reproducibility.md): full `record_run.py` contract.
- [references/citations.md](references/citations.md): method and software citations.
- `examples/`: synthetic counts (60 features x 8 samples, two runs x two groups), metadata, positional design, summary template.

## Attribution

Report the **method** (ComBat: Johnson et al. 2007; ComBat-Seq: Zhang et al. 2020; limma: Ritchie et al. 2015; sva
package: Leek et al. 2012; Python ports: InMoose / pyComBat) separately from the **skill package** (CAB-aiSkills
`batch-effect-correction`, author in `metadata.author` and the repository AUTHORS.md). Do not present the skill author as
the inventor of the methods. Details: [references/citations.md](references/citations.md).
