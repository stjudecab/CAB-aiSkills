# Expression QC rules

Rule table for bulk RNA-seq per-sample QC. Every limit is quoted with an evidence grade (per line when the lines come from different sources). Grade C lines are the CAB Automapper mapping-status criteria (rules marked layouts=[cab] apply only to the CAB layout or with --cabCriteria on); grade A lines are consortium standards (ENCODE, GTEx via the PanKbase bulk RNA-seq standards) retrieved 2026-11-18; V is community or pipeline-default practice; L is a lab-style default that needs local calibration.

Generated from `assets/rules.json` by `scripts/render_rules_reference.py`; edit the JSON, then re-run the script.

## Contents

- [Evidence grades](#evidence-grades)
- [Verdict policy](#verdict-policy)
- [Rules](#rules)
- [Sources and remedies](#sources-and-remedies)
- [References](#references)

## Evidence grades

- **A**: Published consortium data standard (ENCODE bulk RNA-seq standards; GTEx high-quality criteria as adopted by the PanKbase bulk RNA-seq standards), retrieved 2026-11-18.
- **C**: CAB pipeline criterion: the Automapper mapping-status criteria supplied by CAB (PASS/WARNING per metric). Produces WARN only.
- **B**: Peer-reviewed method or tool documentation; defines what to measure, not a hard pass/fail value.
- **V**: Vendor, community or pipeline-default practice (for example nf-core defaults, blog-level guidance); no consensus standard. Can never produce a FAIL on its own (capped at WARN).
- **L**: Lab-style default proposed with this rule table. Not calibrated against an external standard; review locally.
- **I**: Informational only. Reported and plotted, never changes a verdict.

## Verdict policy

- **POOR**: at least one FAIL on a rule with severity 'critical', or two or more FAILs of any severity
- **CAUTION**: exactly one non-critical FAIL, or three or more WARNs
- **ACCEPTABLE**: one or two WARNs and no FAIL
- **GOOD**: no WARN and no FAIL, and every core rule was evaluable
- **INCONCLUSIVE**: a core rule could not be evaluated (missing metric) and nothing evaluated so far is FAIL; the sample is never called GOOD on incomplete evidence

## Rules

| Id | Rule | Metric | WARN (grade) | FAIL (grade) | Critical (grade) | Severity | Core | Layouts |
|---|---|---|---|---|---|---|---|---|
| depth | Sequencing depth (aligned reads or mate-pairs) | `aligned_fragments` | 3e+07 (A) | 1e+07 (A) | - | major | yes | all |
| cab_reads_raw | Raw reads (CAB criterion) | `reads_raw` | 9e+07 (C) | - | - | minor | no | cab |
| cab_reads_mapped | Mapped reads (CAB criterion) | `aligned_reads` | 6e+07 (C) | - | - | minor | no | cab |
| mapping | Alignment rate | `mapped_pct` | 80 (V) | 60 (V) | 20 (A) | major | yes | all |
| duplication | Duplicate rate | `dup_pct` | 50 (C) | 90 (L) | - | minor | no | all |
| strand_fraction | Reads in the expected orientation (CAB criterion) | `expected_strand_pct` | 75 (C) | - | - | major | yes | all |
| strand_protocol | Observed strandedness matches the protocol | `strand_matches_protocol` | - | - | - | critical | yes | all |
| rrna | Ribosomal RNA fraction | `rrna_pct` | 15 (C) | 30 (A) | - | major | no | all |
| intergenic | Intergenic fraction | `intergenic_pct` | 15 (L) | 30 (A) | - | minor | no | all |
| exonic | Exonic fraction (coding + UTR) | `exonic_pct` | 35 (L) | 20 (L) | - | minor | no | all |
| detection | Gene detection at a common depth, relative to the run | `genes_detected_ratio` | 0.85 (L) | 0.7 (L) | - | minor | no | all |
| quantified | Quantified fraction relative to the run | `quantified_ratio` | 0.8 (L) | 0.6 (L) | - | minor | no | all |
| mito | Mitochondrial transcript fraction | `mito_pct` | 20 (V) | 40 (V) | - | minor | no | all |
| rle | Relative log expression (RLE) bias | `rle_median_abs` | 0.3 (L) | 0.6 (L) | - | minor | no | all |
| replicate | Replicate concordance (gene-level Spearman) | `replicate_spearman` | 0.9 (A) | 0.8 (A) | - | major | no | all |
| pca_outlier | PCA distance from the other group members | `pca_outlier_ratio` | 3 (L) | - | - | minor | no | all |
| rseqc_agreement | Pipeline-reported and RSeQC strandedness agree | `strand_source_disagreement` | 0.1 (L) | 0.3 (L) | - | major | no | all |
| protein_coding | Protein-coding fraction of counts | `protein_coding_pct` | - | - | - | minor | no | all |
| dominance | Gene dominance (top-10 genes share of counts) | `top10_gene_pct` | - | - | - | minor | no | all |
| tin | Transcript integrity (RSeQC TIN median) | `tin_median` | - | - | - | major | no | all |
| five_three_bias | 5'-3' coverage bias (Qualimap / Picard) | `five_three_bias` | - | - | - | minor | no | all |
| multi_mapped | Multi-mapped reads | `multi_mapped_pct` | - | - | - | minor | no | all |

## Sources and remedies

### depth: Sequencing depth (aligned reads or mate-pairs)

- Source (A): ENCODE bulk RNA-seq standards: 30 million aligned reads per replicate (older ENCODE projects aimed for 20 million) is the WARN line. GTEx high-quality criterion (PanKbase bulk RNA-seq standards): more than 10 million aligned reads or mate-pairs is the FAIL line; GTEx also recommends a minimum depth of 15 million reads. Reads are halved when the sample sheet states PAIRED=yes (mate-pairs); with PAIRED unknown the aligned read count is used.
- Decision aid: Top up sequencing of the same library if complexity is adequate (see detection and dominance); otherwise treat conclusions from this sample as low-power.

### cab_reads_raw: Raw reads (CAB criterion)

- Source (C): CAB Automapper criterion (C): READS_RAW >= 90 M passes, below 90 M gives WARNING. Applied only to the CAB Automapper layout (or with --cabCriteria on); other pipelines report reads in other units.
- Decision aid: Top up sequencing of the same library if complexity is adequate.

### cab_reads_mapped: Mapped reads (CAB criterion)

- Source (C): CAB Automapper criterion (C): READS_MAPPED >= 60 M passes, below 60 M gives WARNING (the report's read count, not halved for pairing). Applied only to the CAB Automapper layout (or with --cabCriteria on).
- Decision aid: Check alignment losses and top up sequencing if complexity is adequate.

### mapping: Alignment rate

- Source (V): Community guidance (V): more than 70% mapped is expected for eukaryotic genomes and below 60% needs a root-cause analysis; 80% matches the alignment line of the peak-qc-evaluation skill. GTEx high-quality criterion (A): read mapping rate above 0.2, used as the critical line.
- Decision aid: Check for contamination (other species, adapters, rRNA), reference choice and read trimming; FastQ-Screen can identify foreign reads.

### duplication: Duplicate rate

- Source (C): CAB Automapper criterion (C): DUPLICATION <= 50% passes, above 50% gives WARNING. The 90% FAIL line is a lab-style default (L); no consortium duplication cutoff was found. Bulk RNA-seq duplicates are inflated by highly expressed genes, so read this with gene detection and dominance.
- Decision aid: High duplication with few detected genes means low library complexity: re-prepare with more input. Deeper sequencing will not help.

### strand_fraction: Reads in the expected orientation (CAB criterion)

- Source (C): CAB Automapper criterion (C): REVERSE_STRANDED >= 75% passes for a reverse (dUTP) protocol, below 75% gives WARNING; the same percentage is applied to FORWARD_STRANDED for a forward protocol and the rule does not apply to unstranded protocols. Computed from the pipeline-reported strand percentages (Automapper REVERSE/FORWARD_STRANDED, RSeQC infer_experiment via MultiQC, Salmon lib_format_counts) or from RSeQC files when the pipeline reports none.
- Decision aid: Verify the library-prep record; a low percentage for a dUTP library suggests genomic DNA, a different protocol or a sample swap.

### strand_protocol: Observed strandedness matches the protocol

- Source (B): The observed strand is the orientation holding at least 60% of the strand-assigned reads (lab-style rule; nf-core calls a library stranded at 0.8 and unstranded when the two orientations are within 0.1, anything else undetermined). RSeQC documentation: the library type is the orientation that explains most reads. The expected value comes from the reviewed sample sheet and is never inferred from the data.
- Decision aid: A wrong strand setting changes which gene each read is assigned to; recheck the protocol record and re-run quantification with the correct setting.

### rrna: Ribosomal RNA fraction

- Source (C): CAB Automapper criterion (C): BASE_RIBOSOMAL <= 15% passes, above 15% gives WARNING. GTEx high-quality criterion (A): rRNA mapping rate below 0.3, used as the FAIL line. Community guides flag above 10% (V, not used as a line).
- Decision aid: Review the depletion or selection step; if high, check whether low-expressed genes drive discordance with the replicates.

### intergenic: Intergenic fraction

- Source (L): GTEx high-quality criterion (A): intergenic mapping rate below 0.3 is the FAIL line; the 15% WARN line is a lab-style default (L). A large intergenic fraction suggests genomic DNA contamination or an incomplete annotation.
- Decision aid: Check for gDNA contamination (DNase step) and the annotation used for the base-level breakdown.

### exonic: Exonic fraction (coding + UTR)

- Source (L): Lab-style default; ribo-depleted total RNA legitimately has a lower exonic fraction than poly(A) RNA, so read this next to the protocol.
- Decision aid: Compare with the other samples; a low exonic fraction with a high intronic fraction suggests pre-mRNA or gDNA signal.

### detection: Gene detection at a common depth, relative to the run

- Source (L): No published bulk threshold. Genes with at least five reads after downsampling every sample to the same depth (capped at 5 M fragments, fixed seed), divided by the run median, so the rule measures library complexity independently of depth and adapts to tissue.
- Decision aid: A low value means lower library complexity (degradation, low input or over-amplification); compare with duplication before acting.

### quantified: Quantified fraction relative to the run

- Source (L): Lab-style default: Counted fragments (sum of the count matrix) per aligned read, divided by the run median. Reads that align but are not assigned to genes (intronic, intergenic or multi-mapping loss) lower it. Judged relative to the run because the absolute value depends on read length and pairing. Needs a count matrix (not TPM/CPM) and aligned fragments.
- Decision aid: Check the intronic and intergenic fractions and the multi-mapping rate; a low ratio with normal mapping suggests pre-mRNA or genomic DNA signal.

### mito: Mitochondrial transcript fraction

- Source (V): Community practice (V, mainly single-cell): above 20% flags stressed or dying cells but can be biological. Capped at WARN by policy. Computed from MT-/mt- genes of the count matrix, or taken from a pipeline-reported mitochondrial percentage when the matrix has no gene symbols.
- Decision aid: Note as a potential confounder; high mitochondrial reads can be biological (metabolic tissues).

### rle: Relative log expression (RLE) bias

- Source (L): RLE plots (Gandolfo and Speed 2018) show per-sample deviation from the gene median; the median should sit near 0 after normalisation. The 0.3 and 0.6 log2 lines are lab-style defaults.
- Decision aid: Check composition bias (a few very highly expressed genes) and consider TMM normalisation in the downstream analysis.

### replicate: Replicate concordance (gene-level Spearman)

- Source (A): ENCODE bulk RNA-seq standards and GTEx (PanKbase): gene-level Spearman correlation above 0.9 between isogenic replicates and above 0.8 between anisogenic replicates. For isogenic replicates (the default) the 0.80 FAIL line is the anisogenic standard used as a floor; for REPLICATE_TYPE=anisogenic the WARN line is 0.80 and the FAIL line 0.65 (lab-style). With two replicates the atypical sample cannot be named.
- Decision aid: Inspect PCA and the library metrics of the group members before excluding any sample; with two replicates check known marker genes.

### pca_outlier: PCA distance from the other group members

- Source (L): Lab-style default: distance of a sample from the centroid of the other members of its group in PC1/PC2, divided by the mean distance of those members from their own centroid; defined only for groups of three or more.
- Decision aid: Review the sample's library metrics and the replicate correlations; a biological cause is possible.

### rseqc_agreement: Pipeline-reported and RSeQC strandedness agree

- Source (L): Lab-style default: absolute difference between the pipeline-reported and the RSeQC dominant strand fractions. Evaluated only when RSeQC infer_experiment results are supplied.
- Decision aid: Inspect the BAM and gene model used for RSeQC; the pipeline columns come from the pipeline's own assignment.

### protein_coding: Protein-coding fraction of counts

- Source (I): Informational: share of counts in protein-coding genes (biotype column of the matrix; not assessed without one). Expected values depend on poly(A) selection versus ribo-depletion, so no threshold is set.

### dominance: Gene dominance (top-10 genes share of counts)

- Source (I): Informational: a few genes taking a large share of counts distorts normalisation and lowers detection. No published threshold.

### tin: Transcript integrity (RSeQC TIN median)

- Source (I): Informational: RSeQC tin.py median TIN per sample, supplied from a user-run BAM analysis. No verified threshold; read it relative to the other samples.

### five_three_bias: 5'-3' coverage bias (Qualimap / Picard)

- Source (I): Informational: 5'-3' coverage bias reported by Qualimap rnaseq or Picard CollectRnaSeqMetrics (MEDIAN_5PRIME_TO_3PRIME_BIAS); values near 1 mean even coverage, low values a 3' bias typical of degraded RNA or 3'-selected libraries. No consensus threshold.

### multi_mapped: Multi-mapped reads

- Source (I): Informational: share of reads aligned to several loci (STAR Log.final.out or MultiQC). High values point to rRNA, repeats or a wrong reference; read it with the rRNA fraction.

### knockdown: Target-gene knockdown

- WARN above -1.0 log2, FAIL above -0.5 log2 (grade L).
- Source: Lab-style default on log2 CPM difference between the knockdown and control samples of the same treatment; the expected depth depends on the siRNA and timepoint.
- Decision aid: Check the siRNA lot, timepoint and transfection efficiency; a weak knockdown weakens the phenotype.

## References

- ENCODE Bulk RNA-seq Data Standards and Processing Pipeline <https://www.encodeproject.org/data-standards/rna-seq/long-rnas/>. 30 M aligned reads per replicate; gene-level Spearman > 0.9 isogenic and > 0.8 anisogenic.
- Wang L, Wang S, Li W. RSeQC: quality control of RNA-seq experiments. Bioinformatics 2012;28(16):2184-2185. doi:10.1093/bioinformatics/bts356 <https://doi.org/10.1093/bioinformatics/bts356>. Cited from knowledge; infer_experiment fractions and TIN come from this tool. Orientation labels for single-end reads differ between sources; check the manual.
- Gandolfo LC, Speed TP. RLE plots: visualizing unwanted variation in high dimensional data. PLoS ONE 2018;13:e0191629. doi:10.1371/journal.pone.0191629 <https://doi.org/10.1371/journal.pone.0191629>. Cited from knowledge; describes the RLE plot, sets no threshold.
- Conesa A et al. A survey of best practices for RNA-seq data analysis. Genome Biology 2016;17:13. doi:10.1186/s13059-016-0881-8 <https://doi.org/10.1186/s13059-016-0881-8>. Not retrieved in this session; no threshold in this table relies on it.
- PanKbase bulk RNA-seq data standards (adopted from the GTEx consortium) <https://data.pankbase.org/standards/bulk-rna-seq-data-standards/>. High-quality criteria: more than 10 M aligned reads or mate-pairs, mapping rate above 0.2, intergenic rate below 0.3, rRNA rate below 0.3; replicate Spearman above 0.9 isogenic and above 0.8 anisogenic; recommended minimum depth 15 M reads.
- nf-core/rnaseq usage: strandedness thresholds (Ewels PA et al. The nf-core framework for community-curated bioinformatics pipelines. Nat Biotechnol 2020;38:276-278. doi:10.1038/s41587-020-0439-x) <https://nf-co.re/rnaseq/dev/docs/usage>. Default stranded threshold 0.8 and unstranded threshold 0.1 (pipeline defaults, not a consortium standard).
- CAB Automapper mapping status criteria. Supplied by CAB (READS_RAW, READS_MAPPED, BASE_RIBOSOMAL, DUPLICATION, REVERSE_STRANDED); verified to reproduce the Automapper STATUS column on a CAB delivery.
- Okonechnikov K, Conesa A, Garcia-Alcalde F. Qualimap 2: advanced multi-sample quality control for high-throughput sequencing data. Bioinformatics 2016;32(2):292-294. doi:10.1093/bioinformatics/btv566 <https://doi.org/10.1093/bioinformatics/btv566>. Source of the 5'-3' bias and exonic/intronic/intergenic shares when supplied; no threshold relies on it.
- Broad Institute. Picard toolkit (CollectRnaSeqMetrics, MarkDuplicates) <https://broadinstitute.github.io/picard/>. PCT_*_BASES fractions, PERCENT_DUPLICATION and MEDIAN_5PRIME_TO_3PRIME_BIAS are read when supplied.
- Dobin A et al. STAR: ultrafast universal RNA-seq aligner. Bioinformatics 2013;29(1):15-21. doi:10.1093/bioinformatics/bts635 <https://doi.org/10.1093/bioinformatics/bts635>. Log.final.out fields (input reads, uniquely and multi-mapped reads) are read when supplied.
- Ewels P, Magnusson M, Lundin S, Kaller M. MultiQC: summarize analysis results for multiple tools and samples in a single report. Bioinformatics 2016;32(19):3047-3048. doi:10.1093/bioinformatics/btw354 <https://doi.org/10.1093/bioinformatics/btw354>. General-statistics and per-tool multiqc_*.txt tables are mapped by column synonyms.
