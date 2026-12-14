# Citations and layered attribution

## Contents

- Layer 1 — skill package
- Layer 2 — bundled scripts
- Layer 3 — statistical methods
- Layer 3 — genomic annotations and definitions
- Layer 3 — tools whose outputs are parsed
- Layer 3 — benchmark design inspiration
- Layer 3 — runtime libraries
- Copy-paste methods text

Follow the repository three-layer policy: [../../docs/attribution.md](../../docs/attribution.md).
The same references (with DOIs) are printed in every report under Methods & definitions -> References
(`scripts/mbench_texts.py`).

## Layer 1 — skill package

CAB-aiSkills `methylation-benchmark` skill — skill author **Wojciech Rosikiewicz** (see
[../../AUTHORS.md](../../AUTHORS.md) and `metadata.author` in [SKILL.md](../SKILL.md)). This credits the
workflow, projection, statistics implementation, figures and report only, not the methods below.

## Layer 2 — bundled scripts

- `scripts/mbench*.py`, `scripts/test_mbench.py`, `scripts/check_dashboard.js`, `assets/dashboard_bench.*`
  — Copyright Wojciech Rosikiewicz && St Jude (see the header of `scripts/mbench.py`).
- `assets/dashboard_core.css` — shared CAB-aiSkills dashboard stylesheet (verbatim copy, see `assets/core_manifest.json`).
- `scripts/record_run.py`, `scripts/skill_env.py`, `scripts/ensure_env.sh`, `scripts/run_with_skill_env.sh` — CAB-aiSkills helpers.

## Layer 3 — statistical methods

| Method | Citation | Key |
|---|---|---|
| Lin's concordance correlation coefficient (CCC) | Lin LI-K. A concordance correlation coefficient to evaluate reproducibility. *Biometrics* 1989;45:255-268. [doi:10.2307/2532051](https://doi.org/10.2307/2532051) | `lin1989` |
| Bland-Altman agreement analysis (binned variant, F07) | Bland JM, Altman DG. Statistical methods for assessing agreement between two methods of clinical measurement. *Lancet* 1986;1(8476):307-310. [doi:10.1016/S0140-6736(86)90837-8](https://doi.org/10.1016/S0140-6736(86)90837-8) | `blandaltman1986` |
| Two-proportion z-test (binomial discordance, F08) | Fleiss JL, Levin B, Paik MC. *Statistical Methods for Rates and Proportions*. 3rd ed. Wiley; 2003. | `fleiss2003` |
| Gini coefficient / Lorenz curve (coverage evenness) | Gini C. *Variabilità e mutabilità*. 1912. Lorenz MO. Methods of measuring the concentration of wealth. *Publ Am Stat Assoc* 1905;9:209-219. [doi:10.2307/2276207](https://doi.org/10.2307/2276207) | `gini1912`, `lorenz1905` |
| M-bias | Hansen KD, Langmead B, Irizarry RA. BSmooth: from whole genome bisulfite sequencing reads to differentially methylated regions. *Genome Biol* 2012;13:R83. [doi:10.1186/gb-2012-13-10-r83](https://doi.org/10.1186/gb-2012-13-10-r83) | `hansen2012` |
| Replicate concordance threshold (Pearson >= 0.8 at >= 10x) | ENCODE Whole-Genome Bisulfite Sequencing data standards. <https://www.encodeproject.org/data-standards/wgbs/> | `encode_wgbs` |
| Scale-regions gene-body metaprofile layout | Ramírez F, Ryan DP, Grüning B, et al. deepTools2: a next generation web server for deep-sequencing data analysis. *Nucleic Acids Res* 2016;44:W160-W165. [doi:10.1093/nar/gkw257](https://doi.org/10.1093/nar/gkw257) | `deeptools2` |
| Colour-blind-safe palette (figures) | Okabe M, Ito K. Color Universal Design (CUD): how to make figures and presentations that are friendly to colorblind people. 2008. <https://jfly.uni-koeln.de/color/> | `okabeito2008` |

## Layer 3 — genomic annotations and definitions

| Resource / definition | Citation |
|---|---|
| CpG islands | Gardiner-Garden M, Frommer M. CpG islands in vertebrate genomes. *J Mol Biol* 1987;196:261-282. [doi:10.1016/0022-2836(87)90689-9](https://doi.org/10.1016/0022-2836(87)90689-9); UCSC `cpgIslandExt` track |
| CpG island shores | Irizarry RA, Ladd-Acosta C, Wen B, et al. *Nat Genet* 2009;41:178-186. [doi:10.1038/ng.298](https://doi.org/10.1038/ng.298) |
| CpG island shelves / open sea | Bibikova M, Barnes B, Tsan C, et al. *Genomics* 2011;98:288-295. [doi:10.1016/j.ygeno.2011.07.007](https://doi.org/10.1016/j.ygeno.2011.07.007) |
| Gene structure | Frankish A, Carbonell-Sala S, Diekhans M, et al. GENCODE 2023. *Nucleic Acids Res* 2023;51:D942-D949. [doi:10.1093/nar/gkac1072](https://doi.org/10.1093/nar/gkac1072) |
| Repeats | Smit AFA, Hubley R, Green P. RepeatMasker Open-4.0. 2013-2015. <http://www.repeatmasker.org> (UCSC `rmsk`) |
| cCREs | ENCODE Project Consortium, Moore JE, Purcaro MJ, et al. *Nature* 2020;583:699-710. [doi:10.1038/s41586-020-2493-4](https://doi.org/10.1038/s41586-020-2493-4) (SCREEN V3) |
| Singleton CpGs (+-10 bp) and context-resolved evaluation | Liu Y, Rosikiewicz W, Pan Z, et al. *Genome Biol* 2021;22:295. [doi:10.1186/s13059-021-02510-z](https://doi.org/10.1186/s13059-021-02510-z) |

Annotation download URLs: [annotations.md](annotations.md).

## Layer 3 — tools whose outputs are parsed

The skill reads, but does not run, the outputs of these tools (adapters in `scripts/mbench_ingest.py`).

| Tool / pipeline | Citation | Read for |
|---|---|---|
| Bismark | Krueger F, Andrews SR. *Bioinformatics* 2011;27:1571-1572. [doi:10.1093/bioinformatics/btr167](https://doi.org/10.1093/bioinformatics/btr167) | `bismark_cov` coverage files; Bismark outputs inside nf-core/methylseq |
| MethylDackel | Ryan DP. <https://github.com/dpryan79/MethylDackel> | `bedgraph` CpG tables, M-bias in TwistBFX-style and nf-core/methylseq deliveries |
| bwa-meth | Pedersen BS, Eyring K, De S, Yang IV, Schwartz DA. Fast and accurate alignment of long bisulfite-seq reads. arXiv:1401.1129 (2014). <https://arxiv.org/abs/1401.1129> | aligner of TwistBFX-style deliveries (context only) |
| nf-core/methylseq | Ewels P, Hüther P, Spix N, et al. nf-core/methylseq. Zenodo. [doi:10.5281/zenodo.1343417](https://doi.org/10.5281/zenodo.1343417); Ewels PA, Peltzer A, Fillinger S, et al. *Nat Biotechnol* 2020;38:276-278. [doi:10.1038/s41587-020-0439-x](https://doi.org/10.1038/s41587-020-0439-x) | `nfcore_methylseq` adapter (rastair, MethylDackel or Bismark calls; samtools stats, Picard and Trim Galore metrics) |
| rastair | Etzioni Z, Zhao L, Hertleif P, Schuster-Böckler B. Rastair: an integrated variant and methylation caller. bioRxiv 2026. doi:10.64898/2026.03.19.712983 | TAPS calls and M-bias in nf-core/methylseq |
| TwistBFX-style delivery | Delivery layout of the TwistBFX methylation workflow (bwa-meth + MethylDackel; summary table, `METHYLATION/`, `STATS/`); CAB internal pipeline, not publicly released and not published. Cite the pipeline version recorded under Provenance in the report and the tools above. | `twistbfx` adapter and `export-twistbfx` view |

Library chemistries named in the report texts: TAPS (Liu Y, et al. *Nat Biotechnol* 2019;37:424-429,
[doi:10.1038/s41587-019-0041-2](https://doi.org/10.1038/s41587-019-0041-2)); EM-seq (Vaisvila R, et al.
*Genome Res* 2021;31:1280-1289, [doi:10.1101/gr.266551.120](https://doi.org/10.1101/gr.266551.120)); bisulfite
library bias (Olova N, et al. *Genome Biol* 2018;19:33, [doi:10.1186/s13059-018-1408-2](https://doi.org/10.1186/s13059-018-1408-2)).

## Layer 3 — benchmark design inspiration

The metric set was inspired by (not copied from) Kulkarni et al. 2026, *Nat Commun*
([doi:10.1038/s41467-026-75183-6](https://doi.org/10.1038/s41467-026-75183-6); coverage curves, MAE/RMSE, TSS
profiles), the MethylBench preprint (bioRxiv 2026.04.28.721268v2; correlation versus coverage threshold,
annotation-overlap caution) and Liu et al. 2021 (above). See [metrics.md](metrics.md).

## Layer 3 — runtime libraries

numpy, pandas, SciPy, polars, pysam (htslib), Matplotlib, tabulate — versions are recorded in each run
(`run_metadata.json`, `logs/mbench.log`).

## Copy-paste methods text

> Methylation calls from each arm were projected onto one reference CpG index (strands merged) and compared
> with the CAB-aiSkills `methylation-benchmark` skill (skill author: Wojciech Rosikiewicz; repository URL):
> site-level agreement by coverage threshold (Pearson, Spearman, Lin's concordance correlation coefficient
> [Lin 1989], MAE, RMSE), binned Bland-Altman analysis [Bland & Altman 1986], per-CpG two-proportion z-tests,
> genomic-context summaries (UCSC CpG islands and RepeatMasker, GENCODE, ENCODE cCREs) and M-bias [Hansen et al.
> 2012]. Inputs were <Bismark / MethylDackel / nf-core/methylseq> outputs (cite the pipeline versions recorded
> under Provenance).

Do not cite the skill author as the author of these methods or tools.
