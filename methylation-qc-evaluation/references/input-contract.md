# Input contract: any methylation pipeline

How `scripts/mqc.py` reads QC evidence, which files and columns it understands, and how an agent turns an unknown
results directory into a reviewed manifest.

## Contents

- 1. Layouts and detection
- 2. Manifest (generic route)
- 3. Metrics tables and column synonyms
- 4. `column_renames.tsv`
- 5. Report files that are parsed
- 6. Per-CpG table formats
- 7. Missing metrics
- 8. Agent steps: build a manifest from an unknown directory
- 9. Records of what was read

## 1. Layouts and detection

| Layout | How it is chosen | Inputs |
|---|---|---|
| `twistbfx` (CAB TwistBFX-style delivery) | `--deliveryDir D --sampleSheet S`, and `D` (or `D/STATS`) holds `metadata_summary_table[.extended].tsv` | summary table, `spikeIn_control_metrics.tsv`, `METHYLATION/Coverage_bdgProc[_onTarget]/`, `STATS/MBias/`, `STATS/PICARD/`, ... found by fixed paths |
| `manifest` (any pipeline) | `--manifest M` (optional `--deliveryDir BASE` for relative paths) | the files named in the manifest, plus `--metricsTable` files and `--columnRenames` |

`--metricsTable` and `--columnRenames` also work with the TwistBFX layout; table values then override delivered values
(every override is logged). A directory without the TwistBFX summary table given with `--sampleSheet` stops with exit
status 2 and the advice to build a manifest. The detected layout is the first line of `logs/mqc.log`, the first dataset
finding of the report and `provenance["input layout"]` in `summary.json`.

## 2. Manifest (generic route)

One TSV row per sample. Column names are case-insensitive; spaces and punctuation are ignored.

**Required**

| Column (accepted spellings) | Values |
|---|---|
| `sample` (`ID`, `sample_id`) | unique sample ID; metrics tables must use the same ID |
| `group` (`replicate_group`, `condition`) | replicate group; do not mix protocols in one group |
| `protocol` (`chemistry`, `conversion_chemistry`) | `bs` (also `bisulfite`, `WGBS`, `RRBS`, `PBAT`, `BS-seq`), `emseq` (`EM-seq`, `enzymatic`), `taps`, `5base` (`5-base`, `Illumina 5-base`) |
| `library_type` (`scope`, `design`) | `wgs` (`whole-genome`, `genome-wide`, `WG`, `WGEM`) or `targeted` (`capture`, `panel`, `amplicon`, `TWIST`) |

`RRBS` as a library type is refused on purpose: decide with the analyst whether to judge it as `targeted` with
`--refCpgCount` (reduced representation is not genome-wide).

**Optional sheet columns**: `replicate` (informational), `name`, `role` (`sample` or `control_library`), `included`, `paired`,
`expected_cpg_min`, `expected_cpg_max`, `ch_methylation_expected`, `inverted` (meanings as in the sample sheet of SKILL.md).

**File columns** (one path per cell; `;` separates several files of one kind; relative paths resolve against
`--deliveryDir` or else the manifest's folder):

| Column (accepted spellings) | File |
|---|---|
| `cpg` (`cpg_table`, `cpg_bedgraph`, `cpg_cov`, `cpg_report`, `bismark_cov`, `methylation_calls`) | one per-CpG table (section 6) |
| `cpg_format` | optional override: `bedgraph`, `bismark_cov`, `cpg_report`, `biscuit_bed` |
| `bismark_report` (`alignment_report`) | Bismark `*_PE_report.txt` / `*_SE_report.txt` |
| `dedup_report` (`deduplication_report`) | Bismark `*.deduplication_report.txt` |
| `splitting_report` (`methylation_extractor_report`) | Bismark `*_splitting_report.txt` |
| `mbias` (`mbias_table`) | MethylDackel M-bias table (`Strand Read Position nMethylated nUnmethylated`) or Bismark `*.M-bias.txt` |
| `mbias_log` | MethylDackel log with `Parsed inclusion options: --OT a,b,c,d ...` |
| `qualimap` (`genome_results`) | Qualimap bamqc `genome_results.txt` |
| `picard_dup` (`markdup_metrics`) | Picard MarkDuplicates metrics |
| `picard_align` (`alignment_summary_metrics`) | Picard CollectAlignmentSummaryMetrics |
| `picard_wgs` (`wgs_metrics`) | Picard CollectWgsMetrics |
| `picard_hs` (`hs_metrics`) | Picard CollectHsMetrics (targeted designs) |
| `picard_insert` (`insert_size_metrics`), `picard_gc` (`gc_bias_summary_metrics`) | Picard insert size / GC bias summary |
| `chg`, `chh` | MethylDackel CHG / CHH bedGraphs (chrom, start, end, pct, nM, nU); `evaluate` sums nuclear calls into CHG / CHH methylation (section 3) |
| `bam`, `trimming`, `fastqc`, `vcf` | presence only (inventory) |

Other columns are ignored and named in the log. The run stops (exit status 2, every problem listed) when a required
column is missing, a protocol or library type is not recognised, an ID repeats, a path does not exist, a sample has more
than one CpG table, a CpG table has no per-site counts, or the draft `inferred` column is still present.

Example: [../examples/manifest.example.tsv](../examples/manifest.example.tsv).

## 3. Metrics tables and column synonyms

`--metricsTable` (repeatable) takes a TSV (or `.csv`) with one row per sample: your own export, MultiQC
`multiqc_general_stats.txt`, `multiqc_bismark_alignment.txt`, `multiqc_bismark_dedup.txt`, `multiqc_bismark_methextract.txt`,
a pipeline summary sheet. The sample column is the first of `sample`, `sample_id`, `sample_name`, `id`, `library`,
`library_id`. Rows whose sample is not in the manifest are ignored (logged); a sample in two rows stops the run (MultiQC
can list read 1 and read 2 separately; prepare one row per sample under `<runDir>/prepared/`).

Column names are normalised (MultiQC prefix `..._mqc-generalstats-<tool>-` dropped, lower case, punctuation to `_`) and
looked up first with, then without, the tool prefix. Columns of read-level tools (FastQC, cutadapt, fastp, Trim Galore,
preseq) never fill alignment metrics.

| Canonical metric | Unit | Feeds (rule) | Recognised names (normalised; examples) |
|---|---|---|---|
| `number_of_raw_reads` | count | raw reads; trimming retention | `total_reads`, `raw_reads`, `bismark_total_reads`, `sequence_pairs_analysed` |
| `number_of_reads_after_trimming` | count | trimming retention | `reads_after_trimming`, `trimmed_reads` |
| `raw_mapping_rate` | % | `mapping_rate` (core) | `mapping_rate`, `mapping_efficiency`, `percent_aligned`, `bismark_percent_aligned`, `percentage_aligned`; `pct_pf_reads_aligned` (fraction, x100) |
| `properly_paired_reads` | % | `properly_paired` | `properly_paired_pct`, `percent_properly_paired` |
| `analysis_ready_retention` | % | `retention` | `retention_pct`, `dedup_reads_percent` |
| `duplication_rate` | fraction 0-1 | `duplication` | `duplication_rate`, `percent_duplication` (Picard, a fraction); `duplication_pct`, `percent_duplicated`, `dup_reads_percent` (percent, x0.01) |
| `mapped_to_chrM_prc` | % | `chrM` | `chrm_pct`, `percent_chrm`, `mito_pct` |
| `sequencing_depth` | X | `depth` (core, wgs) | `mean_coverage`, `mean_depth`, `qualimap_mean_coverage`, `mean_coveragedata` |
| `methylation_percentage_CpG_nuclear` | % | `cpg_global` | `methylation_percentage_cpg_nuclear` (else filled from `_CpG_all`, labelled "all contigs") |
| `methylation_percentage_CpG_all` | % | global CpG (all contigs) | `cpg_methylation_pct`, `percent_cpg_meth`, `bismark_percent_cpg_meth`, `c_methylated_in_cpg_context` |
| `methylation_percentage_nonCpG` | % | `conversion_noncpg` (bs, emseq) / `background_noncpg` (taps, 5base) (core) | `noncpg_methylation_pct`, `ch_methylation_pct`; `noncpg_conversion_pct` (100 - value) |
| `methylation_percentage_CHG`, `..._CHH` | % | CHG / CHH (informational); non-CpG fallback | `percent_chg_meth`, `percent_chh_meth`, `chg_methylation_pct`, `chh_methylation_pct` |
| `average_insert_size`, `median_insert_size` | bp | informational | `mean_insert_size`, `insert_size_median` |
| `spike_lambda_methylation_pct` | % | `ctrl_unmeth_kit` (with `--controlProfile`/`--controls`) | `lambda_methylation_pct`; `lambda_conversion_pct` (100 - value) |
| `spike_puc19_methylation_pct` | % | `ctrl_meth` (with expectations; TAPS / 5-base conversion) | `puc19_methylation_pct` |
| `target_on_rate` | fraction | `target_on_rate` | `pct_selected_bases`; `on_target_pct`, `percent_on_target` (x0.01) |
| `mean_target_coverage` | X | `target_depth` (core, targeted) | `mean_target_coverage`, `on_bait_sequencing_depth` |
| `pct_target_bases_20x` | fraction | `target_pct_20x` | `pct_target_bases_20x` |
| `cpg_coverage_min10x`, `cpg_coverage_min30x` | fraction of panel CpGs | `target_cpg_10x` (targeted) | `panel_cpg_ge10x_frac`, `panel_cpg_ge30x_frac` |
| `reported_cpg_mean_cov` | X | shown when no CpG table is read | `mean_cpg_depth`, `mean_cpg_coverage` |
| `reported_cpg_ge10_frac` | fraction | shown, never judged (tool-defined denominator) | `cpg_ge10x_frac`; `pct_cpg_ge10x` (x0.01) |

The complete synonym list is `SYNONYMS` in `scripts/mqc_generic.py`. Names with two meanings are never mapped and are
logged: `conversion_rate`, `conversion_efficiency` (declare non-CpG or lambda based), FastQC `percent_duplicates`
(sequence, not alignment duplication), cutadapt `percent_trimmed`.

Units are checked after scaling: percentages must lie in 0-100, fractions in 0-1, counts and depths >= 0; infinite
values stop the run. A percent column under a fraction name (for example `duplication_rate = 12.5`) stops the run with
the advice to map it with scale 0.01.

When only CHG and CHH percentages exist (no counts), `methylation_percentage_nonCpG` is the higher of the two (a
conservative stand-in for the count-weighted value; logged).

**CHG / CHH from bedGraphs** (`--contextConversion auto`, the default): when a sample has both a `chg` and a `chh`
bedGraph (manifest columns, or `METHYLATION/Coverage_bdg/<sample>_CHG|CHH.bedGraph.gz` in a TwistBFX-style delivery),
`evaluate` streams each file (through `pigz -dc` when available) and sums the methylated and unmethylated calls of nuclear
contigs; chrM and contigs named like controls (`spike`, `technical`, `lambda`, `puc19`, `phix`) are left out and counted in
the log. Results:

- `chg_pct`, `chh_pct` = 100 x methylated / (methylated + unmethylated), filled only when no metrics table gives them;
- `noncpg_pct` = count-weighted CHG+CHH, filled **only when no input gives a non-CpG value**, so the conversion rule is never
  judged on two definitions; when a delivered value exists and differs by more than 0.5 percentage points, a dataset finding
  names the samples;
- inventory `context_conversion` = DERIVED (DERIVED_FAILED for a sample whose file cannot be read; MISSING_RUNNABLE with
  `--contextConversion off`); every derived value is listed in `tables/input_sources.tsv` as `derived: <file>`.

Cost: a WGS CHH bedGraph has billions of rows (about 20-30 min of CPU per 45x WGS sample, CHG + CHH, with
pigz; 10 such samples took 29 min with `--threads 8`). `--threads N` reads N files in parallel;
results are cached in `<outDir>/derived/context_cache.json` by file size and mtime, so reruns into the same output directory
are instant. `--chroms` limits the sums but every file is still read in full.

## 4. `column_renames.tsv`

Written by the agent into the run directory when a column is not recognised or needs a unit change. Explicit renames
win over synonyms.

| Column | Required | Meaning |
|---|---|---|
| `original` | yes | header as in the table (exact or normalised match) |
| `canonical` | yes | a canonical metric from section 3, or `ignore` |
| `scale` | no | multiplier (default 1; 0.01 turns percent into a fraction, 100 the reverse) |
| `offset` | no | added after scaling (with scale -1 and offset 100, a conversion % becomes a methylation %) |
| `file` | no | basename of the metrics table the rename applies to (default: all tables) |

Example: [../examples/column_renames.example.tsv](../examples/column_renames.example.tsv). An unknown canonical name stops
the run with the list of allowed names.

## 5. Report files that are parsed

| Kind | Values taken |
|---|---|
| Bismark alignment report | raw reads (`Sequence pairs analysed in total` / `Sequences analysed in total`), `Mapping efficiency`, context methylation (count-weighted non-CpG from the `Total methylated/unmethylated C's` lines) |
| Bismark deduplication report | duplicate fraction (`duplicated alignments removed ... (x%)`), share kept (`deduplicated leftover sequences ... (x% of total)`) |
| Bismark splitting report | context methylation after deduplication; `Ignoring first/last N bp of Read 1/2` sets the retained M-bias positions |
| Bismark M-bias.txt | CpG sections for read 1 and 2 (strands pooled, shown as `ALL R1` / `ALL R2`) |
| MethylDackel M-bias table + log | per-strand curves; applied (`Parsed`) inclusion options set the retained positions; `Suggested` options are not used |
| Qualimap `genome_results.txt` | `mean coverageData`, insert size, duplication rate when > 0; the mapped-read % is not used (Qualimap usually runs on mapped-only BAMs) |
| Picard MarkDuplicates | `PERCENT_DUPLICATION` (fraction) |
| Picard AlignmentSummaryMetrics | `PCT_PF_READS_ALIGNED` of the `PAIR` (or `UNPAIRED`) row, as % |
| Picard WgsMetrics | `MEAN_COVERAGE` |
| Picard HsMetrics, InsertSizeMetrics, GcBiasSummaryMetrics | on-target fraction, target coverage, target bases at 20X; median insert size; AT/GC dropout |

Precedence (later wins, overrides logged): Qualimap < Picard alignment / WGS < Bismark alignment report < Picard /
Bismark deduplication < Bismark splitting report < metrics tables in the order given.

## 6. Per-CpG table formats

| Format | Columns | Typical source |
|---|---|---|
| `bedgraph` | chrom, start (0-based), end, %, methylated, unmethylated (optional `track` line) | MethylDackel `extract`, TwistBFX processed tables, nf-core/methylseq bwa-meth |
| `bismark_cov` | chrom, start (1-based), end, %, methylated, unmethylated | Bismark `bismark2bedGraph` / nf-core/methylseq Bismark `*.cov.gz` |
| `cpg_report` | chrom, position (1-based), strand, methylated, unmethylated, context, trinucleotide | Bismark `coverage2cytosine` `*.CpG_report.txt(.gz)` |
| `biscuit_bed` | chrom, start (0-based), end, beta (0-1), coverage | Biscuit `vcf2bed -t cg` (methylated = round(beta x coverage)) |

The format is detected from the file name (`CpG_report`, `.cov`) or the first data line; a 4-column bedGraph (no counts)
is refused. Coordinates are converted to 0-based starts, sites without coverage are dropped, and the strand mode
(`merged` two-base rows vs `both` per-strand rows, which doubles the reference CpG count) is detected from the first
table unless `--cpgStrandMode` is given. Use one format for all samples of a run so replicate concordance compares the
same sites.

## 7. Missing metrics

Nothing is invented. A metric that no source provides is NaN: its rule is reported as NA "Metric not available", the
sample page lists it under "not evaluated", the evidence inventory marks the test missing with the command or input
that fills it, and `logs/mqc.log` lists per sample which key metrics were not provided (also a dataset finding). A
missing core metric (depth for WGS or target depth for targeted designs, mapping rate, non-CpG conversion) gives
INCONCLUSIVE, never GOOD. Optional evidence (controls, M-bias, trimming, proper pairs) is evaluated only when present.

## 8. Agent steps: build a manifest from an unknown directory

1. Create the run directory (`agentResults/methylation-qc-evaluation-<runId>/`) and write `agent_request.txt`.
2. Inventory read-only: list the tree (`find <DIR> -maxdepth 4 -type f | head -500`), note the pipeline (nf-core/methylseq
   `bismark/` or `methyldackel/` folders, Bismark reports, MultiQC `multiqc_data/`, Biscuit beds) and the sample IDs.
3. Draft: `python scripts/mqc.py propose-manifest --deliveryDir <DIR> --out <RUN_DIR>/manifest.tsv`. It scans file names,
   guesses sample, group and protocol, writes absolute paths and an `inferred` column, and logs candidate MultiQC tables.
4. Review with the user: protocol per sample, library type (wgs/targeted), replicate groups, controls design, and that
   every path belongs to the right sample (one CpG table per sample; delete duplicates such as both a `.cov` and a
   `CpG_report`). Never fill protocol or library type from file names without confirmation. Delete the `inferred` column.
5. Metrics tables: open the header of each candidate (`head -3`), check one row per sample and that sample IDs match the
   manifest (else write `<RUN_DIR>/prepared/<name>.tsv` with matching IDs). Run `inventory` once and read the log for
   "not recognised" and "not used" columns; map the real metrics in `<RUN_DIR>/column_renames.tsv` with the right scale.
6. Record in `agent_workflow.md`: the inventory, the column mapping (copy `column_renames.tsv`), prepared files, open
   decisions, and the exact `evaluate` command.
7. Run `inventory`, then `evaluate` with `--manifest`, the `--metricsTable` files, `--columnRenames`, `--genome` (or
   `--refCpgCount`) and the control expectations the user confirmed.

## 9. Records of what was read

| File | Content |
|---|---|
| `logs/mqc.log` | layout, per-table mapping summary, unmatched rows, ignored and ambiguous columns, overrides, missing metrics |
| `tables/input_sources.tsv` | sample, canonical metric, value, source file and column |
| `tables/input_mapping.tsv` | every metrics-table column: canonical target, scale, offset, how (`rename`, `synonym`, `ambiguous`, `unmapped`) |
| `summary.json` | `input_notes`, `provenance` (layout, SHA-256 of manifest, sheet and tables, CpG formats, strand mode) |
