# Citations and attribution

This file lists the standards, methods and tools that this skill encodes, calls or reads, and says how each is used.
The skill does not bundle or redistribute third-party code. The rule thresholds in `assets/thresholds.json` cite these
sources by name in their `source` field.

## Contents

- [Data standards (encoded as rules)](#data-standards-encoded-as-rules)
- [Method papers (encoded as rules or definitions)](#method-papers-encoded-as-rules-or-definitions)
- [Tools called or read](#tools-called-or-read)
- [Reference data used at run time](#reference-data-used-at-run-time)
- [Lab practice](#lab-practice)
- [How to cite this skill](#how-to-cite-this-skill)

## Data standards (encoded as rules)

| Source | Used for |
|---|---|
| ENCODE Project. ChIP-seq data standards, transcription factor and histone pages. https://www.encodeproject.org/chip-seq/transcription_factor/ , https://www.encodeproject.org/chip-seq/histone/ (retrieved 2026-11-04) | grade-A depth, NRF, PBC1, PBC2 limits for ChIP-seq; the statement that ENCODE sets no FRiP threshold for ChIP-seq |
| ENCODE Project. ATAC-seq data standards. https://www.encodeproject.org/atac-seq/ (retrieved 2026-11-04) | grade-A ATAC depth, alignment rate, NRF/PBC, FRiP, TSS enrichment and peak-count references |
| Landt SG, Marinov GK, Kundaje A, et al. ChIP-seq guidelines and practices of the ENCODE and modENCODE consortia. *Genome Res.* 2012;22:1813-1831. doi:10.1101/gr.136184.111 | NSC/RSC cut-offs (NSC < 1.05, RSC < 0.8), library complexity definitions, replicate and control practice |

## Method papers (encoded as rules or definitions)

| Source | Used for |
|---|---|
| Kharchenko PV, Tolstorukov MY, Park PJ. Design and analysis of ChIP-seq experiments for DNA-binding proteins. *Nat Biotechnol.* 2008;26:1351-1359. doi:10.1038/nbt.1508 | NSC and RSC definitions (read from the input; not computed) |
| Li Q, Brown JB, Huang H, Bickel PJ. Measuring reproducibility of high-throughput experiments. *Ann Appl Stat.* 2011;5:1752-1779. doi:10.1214/11-AOAS466 | IDR, cited only to state what this skill does not compute |
| Newell R, Pienaar R, Balderson B, et al. ChIP-R: Assembling reproducible sets of ChIP-seq and ATAC-seq peaks from multiple replicates. *Genomics.* 2021;113:1855-1866. doi:10.1016/j.ygeno.2021.04.026 (preprint: *bioRxiv* 2020, doi:10.1101/2020.11.24.396960; the citation used by the `reproducible-peaks` skill) | reproducible peaks per target and condition, run through the `reproducible-peaks` skill (optional) |
| Skene PJ, Henikoff JG, Henikoff S. Targeted in situ genome-wide profiling with high efficiency for low cell numbers. *Nat Protoc.* 2018;13:1006-1019. doi:10.1038/nprot.2018.015 | CUT&RUN depth reference (grade B/L) |
| Kaya-Okur HS, Wu SJ, Codomo CA, et al. CUT&Tag for efficient epigenomic profiling of small samples and single cells. *Nat Commun.* 2019;10:1930. doi:10.1038/s41467-019-09982-5 | CUT&Tag duplication caveat |
| Teytelman L, Thurtle DM, Rine J, van Oudenaarden A. Highly expressed loci are vulnerable to misleading ChIP localization of multiple unrelated proteins. *PNAS.* 2013;110:18602-18607. doi:10.1073/pnas.1316064110 | hyper-ChIPable region caveat in the interpretation guide |
| Amemiya HM, Kundaje A, Boyle AP. The ENCODE blacklist: identification of problematic regions of the genome. *Sci Rep.* 2019;9:9354. doi:10.1038/s41598-019-45839-z | optional `--blacklistBed` filtering and blacklist-filtered peak conventions |

## Tools called or read

| Tool | Used for |
|---|---|
| pyBigWig (Ryan D, deepTools team). https://github.com/deeptools/pyBigWig | reading bigWig signal for bin correlation, PCA and signal concentration (runtime dependency) |
| Ramírez F, Ryan DP, Grüning B, et al. deepTools2: a next generation web server for deep-sequencing data analysis. *Nucleic Acids Res.* 2016;44:W160-W165. doi:10.1093/nar/gkw257 | not run; the bin correlation is compared with `multiBigwigSummary` + `plotCorrelation` in the calibration notes, and bigWigs are often made with `bamCoverage` |
| Zhang Y, Liu T, Meyer CA, et al. Model-based analysis of ChIP-Seq (MACS). *Genome Biol.* 2008;9:R137. doi:10.1186/gb-2008-9-9-r137 | not run; MACS2/MACS3 narrowPeak/broadPeak file conventions are parsed (score column, summit/xls exclusion) |
| Meers MP, Tenenbaum D, Henikoff S. Peak calling by Sparse Enrichment Analysis for CUT&RUN chromatin profiling. *Epigenetics Chromatin.* 2019;12:42. doi:10.1186/s13072-019-0287-4 | not run; SEACR stringent/relaxed BED outputs are recognised and parsed |
| Zang C, Schones DE, Zeng C, et al. A clustering approach for identification of enriched domains from histone modification ChIP-Seq data. *Bioinformatics.* 2009;25:1952-1958. doi:10.1093/bioinformatics/btp340 | not run; SICER broad-domain BED outputs of the CAB layouts are parsed |
| Ewels P, Magnusson M, Lundin S, Käller M. MultiQC: summarize analysis results for multiple tools and samples in a single report. *Bioinformatics.* 2016;32:3047-3048. doi:10.1093/bioinformatics/btw354 | not run; `multiqc_general_stats.txt` is read as a metrics table |
| Ewels PA, Peltzer A, Fillinger S, et al. The nf-core framework for community-curated bioinformatics pipelines. *Nat Biotechnol.* 2020;38:276-278. doi:10.1038/s41587-020-0439-x | not run; nf-core chipseq/atacseq/cutandrun output layouts are documented as input recipes |
| numpy, pandas, scipy, matplotlib, adjustText | computation, tables, figures and PCA label placement (runtime dependencies; versions in `environment.yml`) |

## Reference data used at run time

| Source | Used for |
|---|---|
| Ernst J, Kellis M. ChromHMM: automating chromatin-state discovery and characterization. *Nat Methods.* 2012;9:215-216. doi:10.1038/nmeth.1906 | state BED format and state groups for the optional context stage |
| Roadmap Epigenomics Consortium. Integrative analysis of 111 reference human epigenomes. *Nature.* 2015;518:317-330. doi:10.1038/nature14248 | 15-state model labels named automatically; the user supplies the state BED |

## Lab practice

Rules graded L that are described as "CAB lab practice" come from the decision rules and replicate validations used by
the Center for Applied Bioinformatics at St. Jude Children's Research Hospital for its own deliveries: peak-count
floors, CUT&RUN/CUT&Tag redo and top-off rules, control peak limits, Spearman bands, outlier rules and the
broad/mixed target lists. They are heuristics, not published standards, and each one is labelled as such in the
report.

## How to cite this skill

Rosikiewicz W. peak-qc-evaluation: an Agent Skill for evidence-graded QC of peak-based epigenomic data. CAB-aiSkills,
St. Jude Children's Research Hospital, 2026. https://github.com/stjudecab/CAB-aiSkills (CC BY-NC-SA 4.0). Please also
cite the standards and tools above that your run relied on (at least ENCODE/Landt 2012, and ChIP-R when reproducible
peaks were produced).
