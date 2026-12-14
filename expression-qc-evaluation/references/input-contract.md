# Input contract

How `scripts/expr_qc.py` reads bulk RNA-seq outputs from any pipeline. The code is in `scripts/expr_qc_inputs.py` (sample
sheet, CAB report, RSeQC) and `scripts/expr_qc_layouts.py` (layouts, matrices, metric tables); the column synonyms are in
`assets/metric_synonyms.json`.

## Contents

- [Routes and priority](#routes-and-priority)
- [Sample sheet (manifest)](#sample-sheet-manifest)
- [Layout auto-detection](#layout-auto-detection)
- [Expression matrix](#expression-matrix)
- [Per-sample quantification files](#per-sample-quantification-files)
- [Metric tables and canonical metrics](#metric-tables-and-canonical-metrics)
- [column_renames.tsv](#column_renamestsv)
- [Per-sample logs and RSeQC files](#per-sample-logs-and-rseqc-files)
- [Missing metrics](#missing-metrics)
- [Errors that stop the run](#errors-that-stop-the-run)
- [Agent steps for an unknown folder](#agent-steps-for-an-unknown-folder)
- [Unit caveats](#unit-caveats)

## Routes and priority

A run always needs a reviewed sample sheet (`--sampleSheet`) plus one source of expression values:

| Route | Flags | Layout label |
|---|---|---|
| CAB Automapper standard RNA-seq delivery | `--srmDir <dir>` or `--inputDir <dir>` | `cab` |
| nf-core/rnaseq results folder | `--inputDir <results>` | `nfcore` |
| Explicit matrix | `--matrix <file>` (+ optional `--metrics`) | `manifest` |
| Per-sample quantification files | `QUANT` column in the sample sheet (+ optional `--tx2gene`) | `manifest` |

Explicit flags can be combined with `--inputDir` and win over discovered files. When several sources give the same metric
for the same sample, the first in this order wins: `--metrics` tables (in the order given), metric columns typed into the
sample sheet, per-sample STAR/Salmon logs, the CAB report, then MultiQC tables discovered in `--inputDir`. Every metric's
source (file and column) is logged, written to `tables/input_inventory.tsv` and stored in `summary.json` (`inputs`).

## Sample sheet (manifest)

TSV or CSV, one row per sample (technical runs collapsed). Headers are matched case-insensitively after normalisation
(`%` becomes `pct`, other symbols `_`).

| Column | Required | Accepted headers | Values |
|---|---|---|---|
| `ID` | yes | id, sample, sample_id, sample_name | Sample name as used in the pipeline outputs |
| `GROUP` | yes | group, condition, replicate_group, sample_group | Replicate group (biological replicates share it) |
| `EXPECTED_STRAND` | yes | expected_strand, strandedness, strand, library_strandedness | `reverse`, `forward`, `unstranded` (aliases below) |
| `NAME` | no | name, label, display_name | Unique display label (default ID) |
| `REPLICATE` | no | replicate, rep | Replicate label (shown, not used by rules) |
| `BATCH` | no | batch | Batch; a finding is raised when all flagged samples share one batch |
| `PAIRED` | no | paired, paired_end, read_layout, layout | `yes`/`no`/`unknown` (PE/SE, true/false, paired/single accepted) |
| `TARGET`, `TREATMENT` | no | target, treatment | Knockdown target (control label `--control`) and treatment |
| `INCLUDED` | no | included, include | `yes` (default) or `no` (evaluated but marked excluded) |
| `REPLICATE_TYPE` | no | replicate_type | `isogenic` (default) or `anisogenic` |
| `ALIAS` | no | alias, aliases, pipeline_id | `;`-separated names used for this sample in pipeline outputs |
| `QUANT` | no | quant, quant_file, quant_dir, counts_file | Per-sample quantification file or folder |
| `STAR_LOG` | no | star_log, log_final_out | STAR `Log.final.out` |
| `SALMON_DIR` | no | salmon_dir | Salmon output folder (metrics only) |
| `INFER_EXPERIMENT` | no | infer_experiment, rseqc_infer | RSeQC `infer_experiment.py` output |
| `TIN_SUMMARY` | no | tin_summary, tin | RSeQC `tin.py` summary |

Relative paths are read from the sheet's folder. `fastq_1`/`fastq_2` (nf-core) are ignored. Any other column is treated as
a metric column and mapped through the synonym table (for example a `total_reads` column typed by hand).

Expected-strand aliases: `reverse` = rev, ISR, SR, fr-firststrand, firststrand, RF, 2, dUTP; `forward` = fwd, ISF, SF,
fr-secondstrand, FR, 1; `unstranded` = none, IU, U, 0, fr-unstranded. HTSeq `yes`/`no` mean forward/unstranded. `auto` is
rejected: it is a pipeline setting, not a protocol record.

Sample names in matrices and tables are matched to `ID` exactly, then through `ALIAS`, then after stripping folders and
pipeline suffixes (`.bam`, `.sorted`, `Aligned.sortedByCoord.out`, `.markdup`, `.genes.results`, `_counts`, ...). Two input
names mapping to the same sample stop the run.

## Layout auto-detection

`--inputDir` is scanned up to five levels deep (Nextflow `work/` and hidden folders skipped):

1. **CAB Automapper**: exactly one `*.report` and one `*_RSEM_gene_count*.txt` at the top level. The report's first
   markdown table with a `SAMPLE` column gives the metrics; report and count-table sample names must agree. The CAB
   raw/mapped-read criteria (`cab_*` rules) are applied (override with `--cabCriteria`).
2. **nf-core/rnaseq**: a merged gene matrix (`salmon.merged.gene_counts.tsv`, `rsem.merged.gene_counts.tsv`, other
   `*.merged.gene_counts.tsv`, then length-scaled or `*_tpm.tsv`) and/or a `multiqc_data/` folder. MultiQC tables read, in
   order: `multiqc_general_stats.txt`, `multiqc_star.txt`, `multiqc_salmon.txt`, `multiqc_rseqc_infer_experiment.txt`,
   `multiqc_rseqc_read_distribution.txt`, `multiqc_picard_RnaSeqMetrics.txt`, `multiqc_picard_dups.txt`,
   `multiqc_qualimap_rnaseq*.txt`, `multiqc_samtools_flagstat.txt`, `multiqc_samtools_stats.txt`, `multiqc_sortmerna.txt`.
   The `multiqc_data` folder of the matrix's aligner is preferred; an `<aligner>/rseqc/` folder is searched for RSeQC files.
3. **Anything else**: the run stops and lists candidate files; build a sample sheet with `QUANT` paths or pass `--matrix`
   and `--metrics` (see [Agent steps](#agent-steps-for-an-unknown-folder)).

## Expression matrix

Gene x sample table, TSV or CSV; `#` lines (featureCounts program header) are skipped.

- Gene id column: gene_id, Geneid, gene, id, ensembl_gene_id, name, target_id (else the first column).
- Symbol column (optional): gene_name, geneSymbol, gene_symbol, symbol, external_gene_name. Without one, gene ids are used:
  the mitochondrial share falls back to a pipeline-reported value and knockdown targets must be given as ids.
- Biotype column (optional): gene_biotype, gene_type, biotype. Without one the protein-coding share is not assessed.
- Dropped annotation columns: Chr, Start, End, Strand, Length, effective_length, transcript_id(s), annotationLevel.
- Every other column must be numeric (a non-numeric column stops the run). Duplicated gene ids are summed (logged).

Value type (`--matrixType auto|counts|cpm|tpm|fpkm`, default auto):

| Detected | Rule | Consequence |
|---|---|---|
| counts | all values integers, or non-integer with varying column sums (estimated counts) | everything assessed |
| cpm | `cpm` in the file name (or forced) | library size, detection at a common depth and quantified fraction not assessed |
| tpm | `tpm` in the name, or every column sums to 1e6 | as CPM, plus composition shares (mitochondrial, biotype, top genes) not assessed |
| fpkm | `fpkm`/`rpkm` in the name | rescaled to TPM |
| rejected | negative values, or small non-integer values with tiny sums (log scale), or missing values | run stops |

Correlations, PCA and RLE use log2(CPM + 1) of the matrix (log2(TPM + 1) for TPM input).

## Per-sample quantification files

The `QUANT` column may point to files or folders; they are merged into one count matrix (genes absent from a sample are 0,
logged when gene sets differ by more than 10%).

| Format | Recognised by | Value used |
|---|---|---|
| Salmon gene level | `quant.genes.sf` | NumReads |
| Salmon transcript level | `quant.sf` | NumReads summed by gene; needs `--tx2gene` |
| kallisto | `abundance.tsv` (target_id, est_counts) | est_counts summed by gene; needs `--tx2gene` |
| RSEM | `*.genes.results` (gene_id, expected_count) | expected_count |
| RSEM isoforms | gene_id + transcript_id + expected_count | expected_count summed by gene_id |
| HTSeq-count | two columns, no header | counts; `__no_feature` and other `__` rows dropped |
| featureCounts (one sample) | `#` header or `Geneid` first column | last column |
| STAR `ReadsPerGene.out.tab` | file name | rejected: build a matrix with the strand-matched column |

A folder is searched for `quant.genes.sf`, `quant.sf`, `abundance.tsv`, `*.genes.results`. `--tx2gene` is a two- or
three-column table (transcript, gene[, symbol]), header optional. A Salmon folder also supplies mapping and strand metrics
(`aux_info/meta_info.json`, `lib_format_counts.json`).

## Metric tables and canonical metrics

`--metrics` accepts any per-sample table (TSV/CSV) with a sample column (Sample, sample_id, id, name, else a first column
whose values match the sheet). Rows not in the sheet (for example FastQC per-read-file rows `S1_1`, `S1_2`) are ignored.
Headers are normalised, a MultiQC general-statistics prefix (`<Tool>_mqc-generalstats-<tool>-`) is removed, and the synonym
table maps them to canonical metrics. The first synonym present wins; `sum` entries add columns (STAR unique + multi).

| Canonical metric | Unit | Used by | Example source columns |
|---|---|---|---|
| `reads_raw` | count | `cab_reads_raw` | READS_RAW, total_reads (STAR), Number of input reads, num_processed (Salmon), raw_total_sequences |
| `aligned_reads` | count (mates separate) | `cab_reads_mapped`; depth fallback (halved when PAIRED=yes) | READS_MAPPED, reads_mapped, mapped_passed, Mapped Reads |
| `aligned_fragments` | count (pairs for PE) | `depth` (core) | num_mapped (Salmon), uniquely_mapped + multimapped (STAR) |
| `mapped_pct` | % | `mapping` (core) | MAPPED (%), percent_mapped, overall_alignment_rate, Mapping Rate (fraction), uniquely_mapped_percent + multimapped_percent |
| `unique_mapped_pct` | % | display; `mapping` fallback (lower bound) | uniquely_mapped_percent, Uniquely mapped reads % |
| `multi_mapped_pct` | % | `multi_mapped` (informational) | multimapped_percent, % of reads mapped to multiple loci |
| `dup_pct` | % | `duplication` | DUPLICATION (%), PERCENT_DUPLICATION (Picard fraction), Duplicate Rate of Mapped |
| `reverse_stranded_pct`, `forward_stranded_pct` | % | `strand_fraction`, `strand_protocol` (core) | REVERSE/FORWARD_STRANDED (%), pe_antisense/pe_sense (RSeQC via MultiQC), Salmon lib_format_counts |
| `strandedness_observed` | label | `strand_protocol` when no fractions | inferred_strandedness |
| `coding_pct`, `utr_pct` | % | `exonic` (sum) | BASE_CODING/UTR (%), cds_exons_tag_pct, 5'+3' utr_exons_tag_pct, PCT_CODING/UTR_BASES |
| `exonic_pct` | % | `exonic` | exonic_pct, Exonic Rate, PCT_MRNA_BASES |
| `intron_pct` | % | display | BASE_INTRON (%), introns_tag_pct, Intronic Rate, PCT_INTRONIC_BASES |
| `intergenic_pct` | % | `intergenic` | BASE_INTERGENIC (%), other_intergenic_tag_pct, Intergenic Rate, PCT_INTERGENIC_BASES |
| `rrna_pct` | % | `rrna` | BASE_RIBOSOMAL (%), rRNA Rate, PCT_RIBOSOMAL_BASES, rrna_pct |
| `mito_pct_reported` | % | `mito` when the matrix has no MT- symbols | mito_pct, percent_mito |
| `five_three_bias` | ratio | `five_three_bias` (informational) | 5_3_bias (Qualimap), MEDIAN_5PRIME_TO_3PRIME_BIAS (Picard) |
| `genes_detected_reported` | count | display | Genes Detected |
| `report_status` | label | CAB STATUS cross-check | STATUS |

Gene detection at a common depth, quantified fraction, mitochondrial, biotype and top-gene shares, RLE, replicate Spearman,
PCA outlier ratio and knockdown are computed by the skill from the matrix, not read from tables.

Units: synonyms marked `fraction` (Picard `PCT_*`, `PERCENT_DUPLICATION`, RNA-SeQC `* Rate`, RSeQC `pe_sense`) are multiplied
by 100 when every value is <= 1; values above 1 are read as percentages (warning). In MultiQC general statistics the unit of
such columns is ambiguous, so they are skipped there; the per-tool `multiqc_*.txt` table is used instead. A percentage
outside 0-100 after scaling stops the run. Values such as `93.1%` or `1,234` are parsed.

## column_renames.tsv

For headers the synonym table does not know (write it into the run directory and pass `--columnRenames`):

```text
source_column	canonical	scale	file
dup frac	dup_pct	fraction	my_metrics.csv
Pct rRNA reads	rrna_pct	1	*
```

`canonical` must be a name from the table above; `scale` is a number or `fraction` (= x100, applied unconditionally);
`file` is a file-name glob (default `*`). Renames are applied before the synonyms and win over them. An unknown canonical
name stops the run. See `examples/column_renames.example.tsv`.

## Per-sample logs and RSeQC files

- `STAR_LOG`: `Number of input reads`, `Uniquely mapped reads number/%`, `Number of reads mapped to multiple loci`, `% of
  reads mapped to multiple loci` give `reads_raw`, `aligned_fragments`, `mapped_pct`, `unique_mapped_pct`, `multi_mapped_pct`.
- `SALMON_DIR` (or a `QUANT` Salmon folder): `num_processed`, `num_mapped`, `percent_mapped`; strand fractions from
  `lib_format_counts.json` (`*SF` forward, `*SR` reverse).
- RSeQC: `--rseqcDir` (sub-folders searched) or the `INFER_EXPERIMENT`/`TIN_SUMMARY` columns; files are named
  `<ID>.infer_experiment.txt` and `<ID>.summary.txt`. RSeQC strandedness replaces the pipeline-reported value per sample
  and the two are compared (`rseqc_agreement`). The skill never runs RSeQC.

## Missing metrics

A metric that no input provides stays missing. The rule that needs it is reported as NA ("not evaluated") for that sample;
a missing **core** metric (aligned depth, alignment rate, strand fraction, strand match) makes the sample INCONCLUSIVE at
best, never GOOD. The run logs a WARNING per rule not assessed, adds a "not assessed" dataset finding (rule, metric, samples
affected) and records the gaps in `run_metadata.json` (`summary.input_warnings`). Nothing is filled with a passing default.
The only derived fallbacks are conservative: aligned reads halved for PAIRED=yes, exonic = coding + UTR, and the uniquely
mapped percentage as a lower bound of the alignment rate (logged).

## Errors that stop the run

Exit status 2 with the message on stderr and in `logs/expr_qc.log`:

| Problem | Message points to |
|---|---|
| Sheet lacks ID, GROUP or EXPECTED_STRAND | accepted header names and the headers found |
| Duplicate IDs, empty GROUP, invalid PAIRED/INCLUDED/REPLICATE_TYPE | the offending values |
| EXPECTED_STRAND `auto` or unknown | the accepted values and aliases |
| Sheet path missing on disk | sample, column and path |
| Sheet ID absent from the matrix | IDs and the first matrix columns (add ALIAS) |
| CAB report and count table name mismatch | names only in one of them |
| No expression matrix / unknown layout | candidate files and the flags to use |
| Non-numeric, negative, log-scale or incomplete matrix | the column or the transformation |
| Transcript-level quant without `--tx2gene` | the flag to add |
| Metrics table with no matching sample, percentage outside 0-100 | the table, column and sample |
| Unknown canonical name or bad scale in `column_renames.tsv` | the row and the valid names |

## Agent steps for an unknown folder

1. List the folder (`find <dir> -maxdepth 4 -type f | head -200`) and look for: a gene x sample matrix (counts preferred
   over TPM), per-sample quantification files, MultiQC `multiqc_data/`, STAR `Log.final.out`, Salmon folders, RSeQC
   `*.infer_experiment.txt`. Try `--inputDir` first; it recognises CAB and nf-core layouts.
2. Read only headers (`head -3`) to identify sample names, gene id/symbol columns and metric columns.
3. Write `<runDir>/sample_sheet.tsv`: ID (as in the outputs, or with ALIAS), GROUP and EXPECTED_STRAND **from the user or the
   library-prep record** (never inferred from data), plus PAIRED, BATCH, REPLICATE when known and `QUANT`/`STAR_LOG`/
   `SALMON_DIR`/`INFER_EXPERIMENT` paths when per-sample files are used.
4. Map metric headers: check them against the canonical table above; for unknown ones write `<runDir>/column_renames.tsv`
   with explicit units. Do not map a measure to a canonical metric with a different meaning (FastQC sequence duplication is
   not `dup_pct`; Picard `PCT_CORRECT_STRAND_READS` is not a strand fraction).
5. Record every decision (files chosen, mappings, units, assumptions) in `<runDir>/agent_workflow.md`.
6. Run `expr_qc.py` and read the log lines `Detected input layout`, `Metric ... source` and `Rule ... not assessed`; if a
   core metric is missing, look for a file that holds it before reporting INCONCLUSIVE samples.

## Unit caveats

- Read counts: STAR and Salmon count read pairs for paired-end data, samtools and the CAB report count mates separately.
  `aligned_fragments` (pairs) is used directly; `aligned_reads` is halved only when PAIRED=yes. With PAIRED unknown the depth
  rule may be lenient by up to two-fold (a finding says so).
- Alignment rate: Salmon `percent_mapped` is a transcriptome mapping rate and is usually lower than a genome alignment
  rate; the source column is shown on the Provenance page.
- Composition: Picard and the CAB report give base-level shares, RSeQC `read_distribution` gives tag-level shares and
  RNA-SeQC read-level rates; they are comparable within a run, not exactly across tools.
- `reads_raw` units differ between tools; it is used only by the CAB criterion (`cab_reads_raw`), which is off for other
  layouts by default.
