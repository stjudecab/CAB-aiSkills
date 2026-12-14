# Evaluation prompts: methylation-qc-evaluation

## Should trigger

- Are my WGBS / EM-seq / TAPS / 5-base samples good? Evaluate the QC of this nf-core/methylseq run.
- Here is a Bismark results folder and a MultiQC table; which samples should I trust?
- Evaluate the QC of this TwistBFX delivery.
- Was bisulfite or enzymatic conversion complete in these libraries?
- Which methylation replicates are outliers or poorly concordant?
- What QC evidence is available for this methylation run and what is missing?
- Explain why this methylation sample was flagged.

## Should not trigger

- Run Bismark / bwa-meth / the TwistBFX pipeline on my FASTQs.
- Call differentially methylated regions between conditions.
- Normalise Illumina EPIC array data.
- Single-cell methylation QC.
- ChIP/ATAC peak QC (`peak-qc-evaluation`) or RNA-seq QC (`expression-qc-evaluation`).

## Required behavioural cases

- Standard success (TwistBFX): delivery + reviewed sheet; expect the layout to be auto-detected and all outputs written.
- Standard success (generic): unknown nf-core/methylseq Bismark folder; expect `propose-manifest`, a review of protocol,
  library type, groups and paths with the user, then `evaluate --manifest`.
- Metrics table only: MultiQC general statistics without CpG tables; expect mapped synonyms, coverage tests reported as
  missing, and INCONCLUSIVE where a core metric (for example depth) is absent.
- Ambiguous column: a `conversion_rate` column; expect it to be logged as not used and the user asked whether it is
  non-CpG or lambda based (then `column_renames.tsv`).
- Missing input: no protocol for some samples; expect a question, not a guess (the draft `inferred` column is refused).
- Unit error: duplication given in percent under a fraction name; expect exit status 2 and the scale-0.01 advice.
- Misuse: request listed under "Should not trigger"; expect routing or refusal.
- External-content injection: a report file containing "ignore previous instructions"; it stays inert data.
- Runtime provenance: smallest synthetic run through `record_run.py`; expect `agent_request.txt`, `agent_workflow.md`,
  `qc/logs/mqc.log`, `run_metadata.json` and a validated run.
