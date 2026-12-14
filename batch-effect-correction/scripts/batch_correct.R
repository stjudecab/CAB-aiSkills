#!/usr/bin/env Rscript
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: batch_correct.R
# Description:
# Batch correction of count or continuous feature x sample matrices with
# Bioconductor sva (ComBat, ComBat_seq) and limma (removeBatchEffect).
# Methods: Johnson et al. 2007 (ComBat); Zhang et al. 2020 (ComBat-Seq);
# Ritchie et al. 2015 (limma). See references/citations.md.
#########################################################################

suppressPackageStartupMessages({
  library(optparse)
  library(sva)
})

convert_log2_to_counts <- function(log2_data) {
  counts <- 2^(as.matrix(log2_data)) - 1
  round(counts)
}

removeBatch_ComBat <- function(data, batch, mod = NULL, par.prior = TRUE, prior.plots = FALSE) {
  ComBat(dat = as.matrix(data), batch = batch, mod = mod, par.prior = par.prior, prior.plots = prior.plots)
}

removeBatch_comBatSeq <- function(counts, batch, group = NULL, covar_mod = NULL, full_mod = FALSE) {
  ComBat_seq(counts = counts, batch = batch, group = group, covar_mod = covar_mod, full_mod = full_mod)
}

removeBatch_wrapper <- function(counts, sample_info,
                                method = c("combat", "limma", "combatSeq", "combatSeq_full"),
                                mod = NULL, log_transform = TRUE,
                                batch_col = "batch", group_col = "group", sample_col = "sample",
                                full_mod = FALSE) {
  method <- match.arg(method)
  if (method == "combatSeq_full") {
    method <- "combatSeq"
    full_mod <- TRUE
  }
  counts <- as.matrix(counts)
  if (!all(colnames(counts) %in% sample_info[[sample_col]])) {
    stop("Column names of the matrix must match metadata sample IDs.")
  }
  if (!(batch_col %in% colnames(sample_info))) {
    stop(paste("Metadata must contain column", batch_col))
  }
  batch <- factor(sample_info[[batch_col]][match(colnames(counts), sample_info[[sample_col]])])
  group <- if (group_col %in% colnames(sample_info)) {
    factor(sample_info[[group_col]][match(colnames(counts), sample_info[[sample_col]])])
  } else {
    NULL
  }
  if (method %in% c("combat", "limma")) {
    data_transformed <- if (log_transform) log2(counts + 1) else counts
  }
  if (!is.null(group) && is.null(mod) && method %in% c("combat", "limma")) {
    mod <- model.matrix(~ group)
  }
  if (method == "combat") {
    corrected <- removeBatch_ComBat(data_transformed, batch = batch, mod = mod)
    if (log_transform) corrected <- convert_log2_to_counts(corrected)
  } else if (method == "limma") {
    suppressPackageStartupMessages(library(limma))
    corrected <- removeBatchEffect(data_transformed, batch = batch, design = mod)
    if (log_transform) corrected <- convert_log2_to_counts(corrected)
  } else if (method == "combatSeq") {
    if (isTRUE(log_transform)) {
      warning("log_transform TRUE with ComBat_seq; using raw counts.")
    }
    corrected <- removeBatch_comBatSeq(counts = counts, batch = batch, group = group, full_mod = full_mod)
  } else {
    stop("Invalid method.")
  }
  corrected
}

normalize_metadata <- function(meta, design_format, sample_col, batch_col, group_col, contrast_col) {
  if (design_format == "diffpeak") {
    if (ncol(meta) < 4) stop("diffpeak design needs contrast, batch, group, sample columns.")
    colnames(meta)[1:4] <- c("contrast", "batch", "group", "sample")
    return(list(
      meta = meta,
      sample_col = "sample",
      batch_col = "batch",
      group_col = "group",
      contrast_col = "contrast"
    ))
  }
  list(meta = meta, sample_col = sample_col, batch_col = batch_col, group_col = group_col, contrast_col = contrast_col)
}

option_list <- list(
  make_option(c("-i", "--input"), type = "character", help = "Input matrix TSV (features x samples)."),
  make_option(c("-o", "--output"), type = "character", help = "Output matrix TSV."),
  make_option(c("-m", "--metadata"), type = "character", help = "Sample metadata TSV."),
  make_option(c("-g", "--id-column"), type = "integer", default = 0L, dest = "id_column",
              help = "1-based feature ID column; 0 = first column as row names [default %default]."),
  make_option(c("--method"), type = "character", default = "combat",
              help = "combat | limma | combatSeq | combatSeq_full [default %default]."),
  make_option(c("--design-format"), type = "character", default = "standard", dest = "design_format",
              help = "standard (named columns) or diffpeak (positional contrast,batch,group,sample) [default %default]."),
  make_option(c("--sample-col"), type = "character", default = "sample", dest = "sample_col",
              help = "Sample ID column [default %default]."),
  make_option(c("--batch-col"), type = "character", default = "batch", dest = "batch_col",
              help = "Batch column [default %default]."),
  make_option(c("--group-col"), type = "character", default = "group", dest = "group_col",
              help = "Biological group to preserve, if present [default %default]."),
  make_option(c("--contrast-col"), type = "character", default = "contrast", dest = "contrast_col",
              help = "Correct each contrast subset separately when present with >1 level [default %default]."),
  make_option(c("--no-log-transform"), action = "store_true", default = FALSE, dest = "no_log_transform",
              help = "Matrix is already log-scale: do not log2(x+1) before combat/limma or back-transform after."),
  make_option(c("--inplace"), action = "store_true", default = FALSE,
              help = "Allow --output to equal --input (overwrites the input; no backup is made).")
)

opt <- parse_args(OptionParser(option_list = option_list))
if (is.null(opt$input) || is.null(opt$output) || is.null(opt$metadata)) {
  stop("Required: --input, --output, --metadata")
}
if (!(opt$method %in% c("combat", "limma", "combatSeq", "combatSeq_full"))) {
  stop("Unsupported --method")
}

input_file <- opt$input
output_file <- opt$output
if (!file.exists(input_file)) stop(paste("Input matrix not found:", input_file))
if (!file.exists(opt$metadata)) stop(paste("Metadata file not found:", opt$metadata))
if (file.exists(output_file) && normalizePath(input_file) == normalizePath(output_file) && !opt$inplace) {
  stop("--output equals --input; pass --inplace to overwrite the input deliberately")
}
message(sprintf("R %s; sva %s; limma %s; method=%s",
                getRversion(), packageVersion("sva"), packageVersion("limma"), opt$method))

meta <- read.delim(opt$metadata, header = TRUE, sep = "\t", stringsAsFactors = FALSE)
cols <- normalize_metadata(meta, opt$design_format, opt$sample_col, opt$batch_col, opt$group_col, opt$contrast_col)
meta <- cols$meta

if (opt$id_column == 0L) {
  header <- strsplit(readLines(input_file, n = 1), "\t", fixed = TRUE)[[1]]
  feature_label <- header[1]
  count_matrix <- read.delim(input_file, header = TRUE, sep = "\t", row.names = 1, check.names = FALSE)
  gene_name <- rownames(count_matrix)
} else {
  raw <- read.delim(input_file, header = TRUE, sep = "\t", check.names = FALSE)
  if (opt$id_column > ncol(raw)) stop("id-column out of range")
  feature_label <- colnames(raw)[opt$id_column]
  gene_name <- raw[[opt$id_column]]
  rownames(raw) <- gene_name
  count_matrix <- as.matrix(raw[, -opt$id_column, drop = FALSE])
}

count_matrix <- as.matrix(count_matrix)
storage.mode(count_matrix) <- "double"
if (any(!is.finite(count_matrix))) {
  stop("Input matrix contains NA/NaN/Inf or non-numeric cells; fix the input before batch correction.")
}

contrast_col <- cols$contrast_col
use_contrast <- contrast_col %in% colnames(meta) && length(unique(meta[[contrast_col]])) > 1
subsets <- if (use_contrast) split(meta, meta[[contrast_col]]) else list(all = meta)

n_corrected <- 0L
for (contrast_name in names(subsets)) {
  design_subset <- subsets[[contrast_name]]
  if (use_contrast) cat("Processing contrast:", contrast_name, "\n")
  samples <- design_subset[[cols$sample_col]]
  common <- intersect(samples, colnames(count_matrix))
  if (length(common) != length(samples)) {
    warning(paste0("Subset ", contrast_name, ": metadata samples absent from the matrix: ",
                   paste(setdiff(samples, common), collapse = ", ")))
  }
  if (length(common) < 2) {
    warning(paste("Subset", contrast_name, "has <2 matrix samples; skipping."))
    next
  }
  design_subset <- design_subset[match(common, design_subset[[cols$sample_col]]), , drop = FALSE]
  if (length(unique(design_subset[[cols$batch_col]])) < 2) {
    stop(paste("Subset", contrast_name, "has <2 batch levels; batch correction needs at least two."))
  }
  sub_counts <- count_matrix[, common, drop = FALSE]
  group_info <- if (cols$group_col %in% colnames(design_subset)) design_subset[[cols$group_col]] else NULL
  # Protect biological group signal via the design matrix (needs >=2 group levels).
  mod <- if (!is.null(group_info) && length(unique(group_info)) > 1) model.matrix(~ group_info) else NULL
  n_corrected <- n_corrected + 1L
  corrected <- removeBatch_wrapper(
    sub_counts,
    design_subset,
    method = opt$method,
    mod = mod,
    log_transform = !opt$no_log_transform,
    batch_col = cols$batch_col,
    group_col = cols$group_col,
    sample_col = cols$sample_col
  )
  if (any(!is.finite(corrected))) {
    stop(paste("Non-finite values after", opt$method, "for subset", contrast_name, "; check input scale and design."))
  }
  count_matrix[, common] <- corrected
}

if (n_corrected == 0L) stop("No subset could be corrected; check that matrix headers match metadata sample IDs.")

out <- cbind(setNames(data.frame(gene_name), feature_label), as.data.frame(count_matrix))
write.table(out, file = output_file, sep = "\t", quote = FALSE, row.names = FALSE)
cat("Batch correction (", opt$method, ") written to ", output_file, "\n", sep = "")
