# Batch correction method selection

Method names follow common RNA-seq / epigenomics practice and the `batchCorrection` vocabulary used by several
differential-peak pipelines (`combat`, `limma`, `combatSeq`, `combatSeq_full`).

## Methods (R / Bioconductor: `scripts/batch_correct.R`)

| Method | Package / function | Data expectation | Biology preserved via |
|--------|--------------------|------------------|------------------------|
| **combat** | [sva](https://bioconductor.org/packages/sva/) `ComBat` | Counts (log2(x+1) internally, back-transformed) or log-scale with `--no-log-transform` | `group` -> design matrix `mod` |
| **limma** | [limma](https://bioconductor.org/packages/limma/) `removeBatchEffect` | Same as combat | `group` -> `design` |
| **combatSeq** | sva `ComBat_seq(full_mod = FALSE)` | **Raw integer counts** | Not modelled (batch-only model) |
| **combatSeq_full** | sva `ComBat_seq(group, full_mod = TRUE)` | Raw counts | `group` in the model; **unsafe if batch and group are confounded** |

Citations: [citations.md](citations.md).

### Which one (R)

- **Raw counts** before count-based DE (edgeR/DESeq2-style) or count-based visualization: **combatSeq**; use
  **combatSeq_full** only with a balanced design (every group present in at least two batches).
- **Log-scale continuous data**: **combat** (empirical Bayes shrinkage, better with small batches) or **limma**
  (plain linear adjustment, fast, no shrinkage).
- **Batch confounded with condition**: no method can separate them. Do not use `combatSeq_full`; the reduced methods
  will also remove part of the biology. Tell the user and prefer fixing the design.
- **Per-contrast correction**: when metadata has a `contrast` column with more than one level, each contrast's samples
  are corrected separately; each subset needs >=2 batches (and >=2 samples per group for group-aware methods).

## Methods (Python: `scripts/batch_correct.py`)

| Flag | Backend | Use case |
|------|---------|----------|
| `--method combat` | InMoose `pycombat_norm` (fallback: pyComBat `combat.pycombat`) | Log-scale data; `--data-scale counts` applies log2(x+1) then back-transforms and rounds |
| `--method combat_seq` | InMoose `pycombat_seq` | Raw counts; `--full-mod` adds `group` to the model (= R `combatSeq_full`) |

Python ComBat and ComBat-Seq are ports of the **same** empirical Bayes models, not different algorithms. On the bundled
synthetic example `combat_seq` (with and without `--full-mod`) reproduces R `ComBat_seq` exactly. limma is R-only. For
publication-critical work prefer the R backend and record package versions.

## Pre-correction vs in-model adjustment

For differential testing, including batch as a covariate in DESeq2 / edgeR / limma / PyDESeq2 is usually preferable to
testing on a pre-corrected matrix. Corrected matrices are best for visualization, clustering, and QC. Do not apply both
without a stated reason.

## Merging inputs

Merge multi-study or multi-run tables into one matrix **before** correction (outside this skill), then point the skill
at the merged matrix.
