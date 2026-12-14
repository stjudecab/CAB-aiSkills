# Citations

External standards, methods and tools whose outputs or thresholds this skill encodes (Layer 3 attribution, see the
repository `docs/attribution.md`). The skill's own code is by Wojciech Rosikiewicz (CAB-aiSkills); cite the skill as in the
README **Citation** section and the works below for the methods behind each rule.

## Contents

- [Standards behind the thresholds](#standards-behind-the-thresholds)
- [Methods computed by the skill](#methods-computed-by-the-skill)
- [Tools whose outputs are read](#tools-whose-outputs-are-read)
- [Software used at run time](#software-used-at-run-time)

## Standards behind the thresholds

- ENCODE Consortium. Bulk RNA-seq data standards and processing pipeline (long RNAs).
  <https://www.encodeproject.org/data-standards/rna-seq/long-rnas/>. Depth (30 M aligned reads per replicate) and replicate
  gene-level Spearman (> 0.9 isogenic, > 0.8 anisogenic); grade A lines.
- GTEx high-quality RNA-seq criteria as adopted by the PanKbase bulk RNA-seq data standards.
  <https://data.pankbase.org/standards/bulk-rna-seq-data-standards/>. More than 10 M aligned reads or pairs, mapping rate
  above 0.2, intergenic and rRNA rates below 0.3; grade A lines.
- nf-core/rnaseq strandedness thresholds (stranded at 0.8, unstranded within 0.1), <https://nf-co.re/rnaseq/>; Ewels PA,
  Peltzer A, Fillinger S, et al. The nf-core framework for community-curated bioinformatics pipelines. Nat Biotechnol
  2020;38:276-278. doi:10.1038/s41587-020-0439-x. Grade V context for the strand rules.
- CAB Automapper mapping-status criteria (St. Jude Center for Applied Bioinformatics, unpublished lab criteria): raw reads
  >= 90 M, mapped reads >= 60 M, rRNA <= 15%, duplication <= 50%, expected-strand reads >= 75%; grade C (WARN only).

## Methods computed by the skill

- Relative log expression: Gandolfo LC, Speed TP. RLE plots: visualizing unwanted variation in high dimensional data. PLoS
  ONE 2018;13(2):e0191629. doi:10.1371/journal.pone.0191629.
- RNA-seq QC practice (context, no threshold relies on it): Conesa A, Madrigal P, Tarazona S, et al. A survey of best
  practices for RNA-seq data analysis. Genome Biol 2016;17:13. doi:10.1186/s13059-016-0881-8.
- Gene-level Spearman replicate concordance follows the ENCODE standard above; PCA, downsampled gene detection and the
  leave-one-out PCA outlier ratio are standard computations implemented in this skill.

## Tools whose outputs are read

- RSeQC (`infer_experiment.py`, `tin.py`, `read_distribution.py`): Wang L, Wang S, Li W. RSeQC: quality control of RNA-seq
  experiments. Bioinformatics 2012;28(16):2184-2185. doi:10.1093/bioinformatics/bts356. TIN: Wang L, Nie J, Sicotte H, et al.
  Measure transcript integrity using RNA-seq data. BMC Bioinformatics 2016;17:58. doi:10.1186/s12859-016-0922-z.
- MultiQC: Ewels P, Magnusson M, Lundin S, Kaller M. MultiQC: summarize analysis results for multiple tools and samples in
  a single report. Bioinformatics 2016;32(19):3047-3048. doi:10.1093/bioinformatics/btw354.
- STAR: Dobin A, Davis CA, Schlesinger F, et al. STAR: ultrafast universal RNA-seq aligner. Bioinformatics 2013;29(1):15-21.
  doi:10.1093/bioinformatics/bts635.
- Salmon: Patro R, Duggal G, Love MI, Irizarry RA, Kingsford C. Salmon provides fast and bias-aware quantification of
  transcript expression. Nat Methods 2017;14:417-419. doi:10.1038/nmeth.4197.
- kallisto: Bray NL, Pimentel H, Melsted P, Pachter L. Near-optimal probabilistic RNA-seq quantification. Nat Biotechnol
  2016;34:525-527. doi:10.1038/nbt.3519.
- RSEM: Li B, Dewey CN. RSEM: accurate transcript quantification from RNA-Seq data with or without a reference genome. BMC
  Bioinformatics 2011;12:323. doi:10.1186/1471-2105-12-323.
- featureCounts: Liao Y, Smyth GK, Shi W. featureCounts: an efficient general purpose program for assigning sequence reads
  to genomic features. Bioinformatics 2014;30(7):923-930. doi:10.1093/bioinformatics/btt656.
- HTSeq: Anders S, Pyl PT, Huber W. HTSeq: a Python framework to work with high-throughput sequencing data. Bioinformatics
  2015;31(2):166-169. doi:10.1093/bioinformatics/btu638.
- Picard toolkit (CollectRnaSeqMetrics, MarkDuplicates), Broad Institute. <https://broadinstitute.github.io/picard/>.
- Qualimap 2: Okonechnikov K, Conesa A, Garcia-Alcalde F. Qualimap 2: advanced multi-sample quality control for
  high-throughput sequencing data. Bioinformatics 2016;32(2):292-294. doi:10.1093/bioinformatics/btv566.
- RNA-SeQC 2 (metric names such as `Mapping Rate`, `Exonic Rate`, `rRNA Rate`): Graubert A, Aguet F, Ravi A, Ardlie KG,
  Getz G. RNA-SeQC 2: efficient RNA-seq quality control and quantification for large cohorts. Bioinformatics
  2021;37(18):3048-3050. doi:10.1093/bioinformatics/btab135.
- nf-core/rnaseq (results layout): see the nf-core reference above; Patel H, Ewels P, Peltzer A, et al. nf-core/rnaseq.
  Zenodo. doi:10.5281/zenodo.1400710.

## Software used at run time

numpy, pandas, SciPy (hierarchical clustering order), Matplotlib and adjustText (static figures). The colour palette follows
Okabe M, Ito K. Color Universal Design (CUD): how to make figures and presentations that are friendly to colorblind people
(2008), <https://jfly.uni-koeln.de/color/>.
