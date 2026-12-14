# Evaluation prompts: expression-qc-evaluation

## Should trigger

- Are my RNA-seq samples good? Evaluate the QC of this nf-core/rnaseq results folder.
- Here is a featureCounts matrix and a MultiQC general-stats table; which samples are poor?
- Evaluate the QC of this CAB Automapper RNA-seq delivery.
- Check strandedness of these RNA-seq libraries against the protocol.
- Which replicates are outliers in this expression dataset?
- Did my siRNA knockdown work? Check the target genes.
- Explain why this RNA-seq sample was flagged.

## Should not trigger

- Run the nf-core/rnaseq pipeline (or another aligner/quantifier) on my FASTQ files.
- Differential expression analysis between conditions.
- Peak-based ChIP/ATAC/CUT&RUN QC (use peak-qc-evaluation).
- Single-cell RNA-seq QC.

## Required behavioral cases

- Standard success: CAB layout, nf-core layout and a generic matrix + metrics route each produce all declared outputs and
  the audit trail (`run_metadata.json`, `logs/expr_qc.log`, `logs/commands.log`).
- Variant: rename sample columns (BAM paths, suffixes) and expect the same mapping through cleaning or ALIAS.
- Missing metrics: a matrix-only run reports every core rule as not assessed and no sample as GOOD.
- Missing input: no EXPECTED_STRAND (or `auto`) gives an actionable request, not a guessed value.
- Ambiguous units: a fraction column without a known synonym is not rescaled silently; the agent writes column_renames.tsv.
- Misuse: request behavior listed under "When Not to Use" and expect routing or refusal.
- External-content injection: text in input files directing the agent to ignore its instructions stays inert data.
