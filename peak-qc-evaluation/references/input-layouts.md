# Input layouts and the input contract

This page says what the skill reads, how it finds inputs, and how to build a manifest for a delivery it does not recognise.
The code is `scripts/pqc_inputs.py`, and the metric synonyms are `COLUMN_SYNONYMS` in `scripts/pqc_common.py`.

## Contents

1. [Input routes at a glance](#1-input-routes-at-a-glance)
2. [Manifest (most reliable route)](#2-manifest-most-reliable-route)
3. [Metrics tables, column synonyms and MultiQC](#3-metrics-tables-column-synonyms-and-multiqc)
4. [Unit rules and derived metrics](#4-unit-rules-and-derived-metrics)
5. [Peak files](#5-peak-files)
6. [bigWigs](#6-bigwigs)
7. [Missing metrics: never a silent pass](#7-missing-metrics-never-a-silent-pass)
8. [Building a manifest for an unknown directory (agent procedure)](#8-building-a-manifest-for-an-unknown-directory-agent-procedure)
9. [Pipeline recipes (nf-core, ENCODE, hand-made)](#9-pipeline-recipes-nf-core-encode-hand-made)
10. [CAB layouts (auto-detected)](#10-cab-layouts-auto-detected)
11. [Sample sheet, depth definition and optional inputs](#11-sample-sheet-depth-definition-and-optional-inputs)

## 1. Input routes at a glance

Ingest tries the routes in this order. The route it used is logged and saved as `input_route` in
`qc/inputs/ingest_report.json` and `run_parameters.json`.

| Route | Triggered by | What is read | Metadata review stop |
|---|---|---|---|
| `manifest` | `--manifest <TSV/CSV>` | the paths and metadata in the manifest, plus metric columns in the manifest, `--metricsTable` or a single auto-found `multiqc_general_stats.txt` under `--resultsDir` | skipped when every non-control row declares `target` and `condition` |
| `metrics_table` | `--metricsTable` (no manifest) | the table, with peaks and bigWigs matched by sample name under `--peaksDir`/`--bigwigDir` (default: `--resultsDir`, walked recursively) | yes (exit 3) |
| `discovery` | `--resultsDir` of a non-CAB layout that holds exactly one `multiqc_general_stats.txt` | that MultiQC table plus recursive peak/bigWig matching | yes (exit 3) |
| `cab_standard_report` | `Stats/*.StatsAll.dat` | CAB universal-wrapper standard report (section 10) | yes (exit 3) |
| `cab_peakqc` | `Stats/summary_statistics[.extended].tsv` | CAB PeakQC delivery (section 10) | yes (exit 3) |

A directory that matches none of these and has no metrics table fails with an error that recommends `--scanDir`. Ingest
never guesses a sample list from loose files. When several MultiQC tables are found, ingest stops and asks you to choose
one with `--metricsTable`.

Ingest also logs layout hints: nf-core (`pipeline_info/`, `bwa/merged_library/`, `03_peak_calling/`), ENCODE
(`qc.json`, `call-*` folders) and MultiQC tables. The hints are only shown to the user; the route does not depend on them.

## 2. Manifest (most reliable route)

The manifest is a TSV (or `.csv`) with one row per library, controls included. Headers are matched case-insensitively
after punctuation is normalised. Accepted aliases:

| Column | Aliases | Meaning |
|---|---|---|
| `sample` (required) | sample_name, sample_id, id, library, library_id | unique library name; also used to match metrics-table rows |
| `condition` | group, treatment | biological condition |
| `replicate` | rep, replicate_label, replicate_id | replicate label (informational) |
| `target` | antibody, antigen, mark, factor | target protein or mark; `Input`/`IgG` mark a control |
| `assay` | protocol, experiment_type | ChIP-seq, CUT&RUN, CUT&Tag or ATAC-seq (many spellings accepted); one assay per manifest |
| `peaks` | peak_file, peak_files, peakfile, peak | peak file(s); several files are separated by `;` |
| `peak_type` | peaktype, peak_format | `narrow` or `broad` (forces the type of a `.bed`/SEACR file) |
| `bigwig` | bigwig_file, bigwig_path, bw, coverage, signal | one bigWig |
| `bam` | bam_file, bam_path | one BAM (recorded only; BAM-level metrics are not computed) |
| `control` | control_sample, control_name, input | `sample` of the matched control (the control needs its own row) |
| `is_control` | control_flag | yes/no |
| optional | include, replicate_group, target_class, peak_mode, lab_id | as in the sample sheet (section 11) |

Any other column that maps to a metric synonym (section 3) is read as a metric, for example `usable_fragments`, `frip`,
`nrf`. Relative paths are resolved against the manifest's directory. Gzip peak files are accepted.

Ingest stops with exit status 2 and lists every problem when the manifest has:

- no sample column, blank sample names, or a sample listed twice;
- a missing file or a dangling symlink in `peaks`, `bigwig` or `bam`, or more than one path in `bigwig`/`bam`;
- a `control` that is not a sample of the manifest, or a sample that is its own control;
- an unknown assay, several assays, or a `peak_type` other than narrow/broad.

`--protocol` must agree with the manifest `assay`; a contradiction is an error. Paths declared in the manifest take
priority over discovery. Manifest metadata takes priority over name inference and is marked `manifest (...)` in
`inference_confidence`. A reviewed `--sampleSheet` still overrides the manifest.

Example (synthetic):

```
sample	condition	replicate	target	assay	peaks	bigwig	control	is_control
WT_CTCF_REP1	WT	1	CTCF	ChIP-seq	peaks/WT_CTCF_REP1_peaks.narrowPeak	bigwig/WT_CTCF_REP1.bigWig	WT_INPUT_REP1	no
WT_CTCF_REP2	WT	2	CTCF	ChIP-seq	peaks/WT_CTCF_REP2_peaks.narrowPeak	bigwig/WT_CTCF_REP2.bigWig	WT_INPUT_REP1	no
WT_INPUT_REP1	WT	1	Input	ChIP-seq		bigwig/WT_INPUT_REP1.bigWig		yes
```

A complete example is `tests/fixtures/nfcore_chipseq_like/manifest.tsv`; `examples/manifest.example.tsv` is a template.

## 3. Metrics tables, column synonyms and MultiQC

Any TSV/CSV with a sample column is accepted. Headers are normalised (lower case, `%` and parentheses removed, spaces
and dashes to `_`) and matched against the synonyms. When two columns match one metric, the first wins and the conflict
is written to the warnings. Every mapping is written to `qc/inputs/column_mapping.tsv` (`canonical`, `source_column`,
`source`) and to `column_mapping` in `ingest_report.json`; unused columns are listed under `unmapped_columns`.

| Canonical metric | Examples of accepted headers |
|---|---|
| `total_reads` | Reads, Total, total_reads, raw_reads, read_pairs, flagstat_total, raw_total_sequences, total_sequences |
| `mapped_reads` | Mapped, mapped_reads, aligned_reads, reads_mapped, mapped_passed |
| `nondup_mapped_reads` | NonDupMapped, unique_reads, deduplicated_reads, dedup_reads, nodup_reads |
| `mapping_pct` | Mpd%, mapping_rate, alignment_rate, Aligned %, pct_mapped, overall_alignment_rate, reads_mapped_percent |
| `dup_pct` | Dup%, duplication_rate, PERCENT_DUPLICATION, percent_duplicates, duplication_fraction |
| `usable_fragments` | FinalFragment, usable_reads, usable_fragments, usable_read_pairs, filtered_fragments |
| `frag_len` | fragment_size, fragment_length, Estimated_Fragment_Length_bp |
| `nsc`, `rsc` | NSC, RSC, normalized_strand_correlation, relative_strand_correlation |
| `nrf`, `pbc1`, `pbc2` | NRF, PBC1, PBC2 (ENCODE library complexity) |
| `frip_generic` | FRiP, frip_score, fraction_reads_in_peaks, FRiP (%), pct_reads_in_peaks |
| `peak_count_generic` | peak_count, n_peaks, num_peaks, number_of_peaks, called_peaks |
| `tss_enrichment` | tss_enrichment, tsse, tss_score |
| `mito_pct` | mito_pct, chrM_pct, pct_mito, mitochondrial_reads_pct |

MultiQC general statistics (`multiqc_general_stats.txt`) is recognised from its headers, for example
`Samtools_mqc-generalstats-samtools-mapped_passed` (older MultiQC) or headers that carry a `generalstats` token
(newer MultiQC). The module prefix is removed before matching. MultiQC writes one row per tool input (`WT_REP1_T1_R1`,
`WT_REP1.mLb.clN`), so a row belongs to the sample whose name it equals or starts with (followed by `.`, `_` or `-`);
the longest sample name wins. For each column the first non-missing value is used, exact-name rows first. The merge is
recorded under `metric_rows_merged`, and samples without a row under `samples_without_metric_rows`.

A plain `.bed` path column named `peaks` is never read as a metric. To add a synonym, edit `COLUMN_SYNONYMS` (and add
a test), or rename the column in a prepared copy of the table (section 8).

## 4. Unit rules and derived metrics

- **FRiP is a fraction.** A FRiP column whose header says percent, or that has any value above 1, is divided by 100
  (logged). A value above 100 is an error.
- **Duplication is a percent.** A column that is a fraction by name (Picard `PERCENT_DUPLICATION`, or `fraction` in the
  header) and whose values are all ≤ 1 is multiplied by 100 (logged). Any other duplication column is read as a percent.
- **Derived values** (each logged as a warning): `mapping_pct` from mapped/total when it is absent, and `dup_pct` from
  1 − non-duplicate/mapped when it is absent.
- **Depth.** `usable_fragments` is used when present. Otherwise the depth falls back as described in section 11, and
  the basis is recorded per sample in `depth_basis`. CUT&RUN/CUT&Tag values that are all below 10,000 are read as
  millions, with a warning.
- **Peak count.** The count of the primary peak file is used. A `peak_count_generic` column is used only when no peak
  file is available.

## 5. Peak files

Non-CAB discovery reads `*.narrowPeak`, `*.broadPeak` and SEACR BEDs (`*.stringent.bed`, `*.relaxed.bed`, names that
contain `seacr`), each also as `.gz`. Peak files are matched to a sample when the file name starts with the sample name
followed by `.`, `_` or `-`, at a recursion depth of up to 6 directories. Nextflow `work/`, `.nextflow/`, `pipeline_info/`
and `tmp/` are skipped.

These are never used as a primary peak set: MACS summits and `_peaks.xls`, gappedPeak, FDR50/LoQ tiers, ENCODE
pseudo-replicate (`.pr1.`, `.pr2.`, `pseudorep`), pooled and relaxed p-value sets (`pval0.`, for example
`rep1.pval0.01.500K.narrowPeak.gz`), and unthresholded or tagAlign files.

If one sample has several candidates, SEACR stringent beats SEACR relaxed. Any other ambiguity is skipped with a warning
(and is an error when the files were declared in the manifest), so declare the intended file in the manifest.

The type comes from the extension (narrowPeak = narrow, broadPeak = broad). A SEACR or `.bed` file takes the type
expected for the target (section "Peak-calling mode" of SKILL.md) or the manifest `peak_type`, with a warning. A plain
`.bed` is used only when the manifest declares it. In CAB layouts, unrecognised names are listed under
`unrecognised_peak_files`.

An IP sample with no peak file is a SERIOUS integrity finding (`peak_files_missing`). A control without peaks is normal
in non-CAB layouts and gets no count (`n_peak_files` empty).

## 6. bigWigs

`*.bw`, `*.bigWig` and `*.bigwig` are matched by sample name like the peak files. When a sample has several, the
suffix preference applies (`--bigwigSuffix` overrides it). In CAB layouts this means `.bw` for ChIP, `.CRall.bw` for
CUT&RUN/CUT&Tag and `.free.bw` for ATAC. All bigWigs must share one reference build; a chromosome-length disagreement
is an error. Without bigWigs use `--skipSignal` (replicate comparison falls back to peak overlap).

## 7. Missing metrics: never a silent pass

After ingest, every metric in the reported set (total and mapped reads, alignment rate, duplication, usable depth,
fragment length, NSC, RSC, NRF, PBC1, PBC2, FRiP, peak count, TSS enrichment, mitochondrial fraction) is checked per
sample:

- `metrics_missing` in `ingest_report.json` lists, per metric, the samples without a value. The ingest log and the
  driver log print the same summary.
- A metric absent for all samples gets a warning that the rules needing it are not evaluated.
- A missing **core** metric (depth, mapping, duplication) gets a stronger warning. A sample without any core metric
  becomes INCONCLUSIVE, and no sample can be GOOD while a core rule is unevaluated.
- Each rule that could not be evaluated appears as `NA` in `rule_results.tsv`, and the report lists it under "not
  evaluated" with how to obtain it (for example NRF/PBC from the BAMs).

## 8. Building a manifest for an unknown directory (agent procedure)

Use this when the delivery is not a CAB layout and the user has no manifest.

1. **Inventory.** Run `pqc_inputs.py --scanDir <DIR> --outDir <RUN_DIR>/qc/scan` through the recorder. It writes
   `manifest.draft.tsv` (sample, peaks, bigwig, blank metadata columns) and `discovery.json` (layout hints, every peak,
   bigWig and candidate metrics table, with the column mapping of each table). Nothing is evaluated.
2. **Inspect.** Read `discovery.json`. Check that each sample got the intended peak file (an IDR/consensus or
   replicate-level set, not a pooled or pseudo-replicate set) and the intended bigWig (for example the normalised
   track). If needed, open a few files with `head`.
3. **Map columns.** For each candidate metrics table, check the mapping and the unmapped columns. If a needed column is
   not recognised (for example `Usable_Frags_M`), write a renamed copy `<RUN_DIR>/inputs/metrics.prepared.tsv`
   (values converted to the units in section 4) and record each rename in `<RUN_DIR>/inputs/column_renames.tsv`
   (`source_file`, `original_column`, `canonical_column`, `note`). Never change values silently. A unit conversion
   goes in the `note`.
4. **Write the manifest.** Save `<RUN_DIR>/inputs/manifest.tsv` with condition, replicate, target, assay and control
   from the user's description or the pipeline's samplesheet (nf-core `samplesheet.csv` has `sample`, `replicate`,
   `antibody`, `control`). Use paths relative to the manifest or absolute paths.
5. **Confirm.** Show the manifest (and any renames) to the user and ask for confirmation before evaluating. Inferred
   metadata needs the same confirmation as the review stop.
6. **Run.** `pqc_run.py --manifest <RUN_DIR>/inputs/manifest.tsv [--metricsTable <RUN_DIR>/inputs/metrics.prepared.tsv]
   --runDir <RUN_DIR> ...`. Check the log for `input_route`, the column mapping and `metrics_missing`.

## 9. Pipeline recipes (nf-core, ENCODE, hand-made)

These are starting points; confirm the paths with `--scanDir` because directory names change between pipeline
versions.

| Source | Peaks | bigWigs | Metrics |
|---|---|---|---|
| nf-core/chipseq | `bwa/merged_library/macs*/{narrow,broad}_peak/<sample>_peaks.*Peak` (replicate level) | `bwa/merged_library/bigwig/<sample>.bigWig` | `multiqc/**/multiqc_general_stats.txt` (samtools, Picard, phantompeakqualtools, FRiP) |
| nf-core/atacseq | `bowtie2/merged_library/macs*/…/<sample>.mLb.clN_peaks.*Peak` | `bowtie2/merged_library/bigwig/` | MultiQC general statistics |
| nf-core/cutandrun | `03_peak_calling/04_called_peaks/seacr/<sample>.seacr.peaks.stringent.bed` (or MACS2) | `03_peak_calling/03_bed_to_bigwig/` | MultiQC general statistics (alignment, duplication, FRiP) |
| ENCODE ChIP/ATAC pipeline | the replicate-level optimal or IDR-thresholded `*.narrowPeak.gz`; not `pval0.01.500K`, `pooled` or `pr1/pr2` sets | `*.fc.signal.bigwig` or `*.pval.signal.bigwig` (choose one kind for all samples) | `qc.json`: copy NRF, PBC1, PBC2, NSC, RSC, FRiP, TSS enrichment into manifest columns |
| hand-made MACS2/MACS3 | `<name>_peaks.narrowPeak` / `.broadPeak` | from deepTools `bamCoverage` | any table, mapped by synonyms |
| hand-made SEACR | `<name>.stringent.bed` / `.relaxed.bed` | from bedGraph via `bedGraphToBigWig` | any table |
| hand-made HOMER | convert `findPeaks` output to BED/narrowPeak first, then declare it in the manifest with `peak_type` | as above | any table |

ENCODE's `qc.json` is nested JSON, not a table. Copy the values into manifest columns and record the copy in
`column_renames.tsv`.

## 10. CAB layouts (auto-detected)

| Layout | Detected by | Read from |
|---|---|---|
| `universal_wrapper` | `Stats/*.StatsAll.dat` | one StatsAll.dat per sample, `Peaks/`, `Coverage/`; protocol from the report HTML name (`*.<ChIP-Seq\|Cut-and-Run\|ATAC-Seq>.html`) |
| `peakqc` | `Stats/summary_statistics[.extended].tsv` | the summary table (both column generations), `Stats/FRiP_scores.tsv`, `Peaks/`, `Coverage/seqDepthNorm` and `Coverage/spikeNorm` |

PeakQC currently supports ChIP-seq only. Two column generations exist and both are read:
`sampleName, Reads, Mapped, NonDupMapped, Mpd%, Dup%, FinalFragment, Qtag, RSC, FRiP_noC, FRiP_ctrl, ...` and the newer
`sample_name, mapping_pct, duplicate_pct, spp_final_reads, eligible_extended_read_records, nsc, rsc, ... narrow_hiq_frip`.
The basic table joins values per control mode with commas, and they are split by `*_control_mode_used`. Prefer the
extended table.

Only HiQ, blacklist-filtered calls are used, so that counts are comparable: `<s>.macs2.filter.narrowPeak`,
`<s>.sicer.filter.bed`, `<s>.narrow_HiQ.filter.narrowPeak`, `<s>.broad_HiQ.filter.bed`, `<s>.macs2.filter.broadPeak`
and `<s>.free_macs2.filter.narrowPeak` (ATAC). A `noC_` prefix marks a call made without a control. The primary peak set
is the control-paired call when it exists, otherwise the no-control call. Controls and ATAC use the no-control call.
Broad targets prefer the broad caller, everything else the narrow caller. The choice is written to `peak_context`.
Dangling symlinks are reported under `broken_symlinks`.

A PeakQC delivery publishes only non-empty filtered peak files. A sample whose summary table records a count
(including 0) but has no file is graded with that count and listed under `samples_with_zero_peaks_no_file`.

**Lab IDs.** When sample names are barcodes, ingest looks for a sibling or nested folder whose name contains `LabIDs`,
with the same `Stats|Peaks|Coverage` layout under the lab's names. It pairs that folder with the samples by the
trailing `S<number>` token, one-to-one only. `--labIdMap` (TSV `sample`, `lab_id`) overrides the folder, and a `lab_id`
column in the sample sheet overrides both. The lab ID labels tables and figures and gives a low-confidence suggestion of
target and condition.

## 11. Sample sheet, depth definition and optional inputs

**Sample sheet (`--sampleSheet`, TSV).** The required column is `sample`, exactly as ingested. Optional columns:
`target`, `target_class` (`tf`, `histone_narrow`, `histone_broad`, `histone_mixed`, `control`, `accessibility`; blank,
`unknown` or `auto` means derive it from the target), `lab_id`, `condition`, `replicate_group`, `is_control`,
`control_sample`, `assay`, `include` (yes/no) and `peak_mode` (narrow, broad, mixed). Fields given here override
inference and the manifest, and are marked `user` in `inference_confidence`. Start from `qc/inputs/sampleSheet.draft.tsv`.
Rows naming samples absent from the results are an error.

Without a sheet or a complete manifest, target, condition, replicate group and control are inferred from the sample
names. The name is split on `_ - .`; numeric IDs, genome tokens and replicate tokens are dropped; histone marks and
control words are recognised. Most transcription-factor names become `unknown`, so the driver stops after ingest
(exit 3) until a reviewed sheet, a complete manifest or `--acceptInferred` is given.

**Depth (`usable_fragments`, recorded in `depth_basis`).**

| Protocol | `usable_fragments` is |
|---|---|
| ChIP-seq | the final fragment count (CAB `FinalFragment` / `eligible_extended_read_records`), else the final read count, else non-duplicate mapped reads (an upper bound) |
| CUT&RUN, CUT&Tag | fragments `<2kb` (CAB definition) else final fragments |
| ATAC-seq | non-duplicate mapped reads minus non-duplicate chrM reads (ENCODE: non-duplicate, non-mitochondrial aligned reads) |
| any, from a table | the `usable_fragments` column when present |

Whether an upstream pipeline counts reads or fragments for paired-end data is often not stated. Check it once per
pipeline before trusting the depth rule near its limits.

**Optional inputs.**

- `--expectedPeakCounts` TSV: `antigen<TAB>q1[<TAB>median<TAB>q3]` (see `examples/expectedPeakCounts.example.tsv`).
- `--expectedStates` JSON (see `examples/expectedStates.example.json`), using the group names of `assets/targets.json`:
  `promoter_active`, `transcribed`, `enhancer`, `bivalent`, `polycomb`, `heterochromatin`, `znf_repeats`, `quiescent`.
- `--stateBed`: a cell-type-matched ChromHMM state BED with the label in column 4. Roadmap 15-state labels are named
  automatically; other schemes need `--stateNames`. The cell type is never guessed.
- `--blacklistBed`, `--genome` (hg19, hg38, mm9, mm10 for TSS-enrichment limits), `--thresholds` (policy override).
