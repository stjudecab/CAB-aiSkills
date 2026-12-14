# Citations and layered attribution

## Contents

- Layer 1: skill package
- Layer 2: bundled scripts
- Layer 3: threshold sources (methods and standards)
- Layer 3: tools whose outputs are read
- Not cited
- Copy-paste methods text

Follow the repository three-layer policy: [../../docs/attribution.md](../../docs/attribution.md).

## Layer 1: skill package

CAB-aiSkills `methylation-qc-evaluation` skill. Credit the skill author(s) in [../../AUTHORS.md](../../AUTHORS.md) and
`metadata.author` in [../SKILL.md](../SKILL.md). This credits the workflow, rule table, evaluator and report, not the
standards or tools below.

## Layer 2: bundled scripts

- `scripts/mqc.py`, `mqc_generic.py`, `mqc_inputs.py`, `mqc_metrics.py`, `mqc_assess.py`, `mqc_reference.py`,
  `mqc_refcount.py`, `mqc_plots.py`, `mqc_report.py`, `mqc_dashboard.py`, `mqc_common.py`, `qc_dashboard_core.py`,
  `assets/dashboard_core.js`, `assets/dashboard_methyl.js`, `skill_env.py`: Copyright Wojciech Rosikiewicz && St Jude
  (see file headers where present).
- `scripts/record_run.py`: run recorder shared by the CAB skill-forge skills (same author).

## Layer 3: threshold sources (methods and standards)

Cited because a line of `assets/rules.json` uses them (grade in brackets; see [qc-rules.md](qc-rules.md)).

| Source | Used for | Citation | Key |
|---|---|---|---|
| ENCODE WGBS data standards | depth warn line (A); replicate Pearson >= 0.8 at CpGs with >= 10 reads (A) | ENCODE Project. WGBS data standards and processing pipeline. [encodeproject.org/data-standards/wgbs/](https://www.encodeproject.org/data-standards/wgbs/) and [/wgbs-encode4/](https://www.encodeproject.org/data-standards/wgbs-encode4/) (retrieved 2026-11-19) | `encode_wgbs` |
| NEB EM-seq control DNA FAQ | unmethylated lambda and CpG-methylated pUC19 lines (B) | New England Biolabs. What levels of conversion are typical with the control DNAs supplied in the EM-seq kit? [neb.com FAQ](https://www.neb.com/en/faqs/what-levels-of-conversion-are-typical-with-the-control-dnas-supplied-in-the-em-seq-kit) (retrieved 2026-11-19) | `neb_faq` |
| TAPS | control lines and TAPS mapping override (B) | Liu Y, Siejka-Zielinska P, Velikova G, et al. Bisulfite-free direct detection of 5-methylcytosine and 5-hydroxymethylcytosine at base resolution. *Nat Biotechnol* 2019;37:424-429. [doi:10.1038/s41587-019-0041-2](https://doi.org/10.1038/s41587-019-0041-2) | `taps2019` |
| Illumina DRAGEN 5-base | methylated control, global CpG range and flat M-bias expectation (B/L) | Illumina. DRAGEN 5-base pipeline documentation. [help.dragen.illumina.com](https://help.dragen.illumina.com/dragen-v4.5/product-guides/dragen-v4.5/dragen-5-base/dragen-5base-pipeline) (retrieved 2026-11-19) | `dragen5b` |
| WGBS coverage recommendations | depth fail line (B) | Ziller MJ, Hansen KD, Meissner A, Aryee MJ. Coverage recommendations for methylation analysis by whole-genome bisulfite sequencing. *Nat Methods* 2015;12:230-232. [doi:10.1038/nmeth.3152](https://doi.org/10.1038/nmeth.3152) | `ziller2015` |
| Twist Human Methylome Panel | context for the targeted lines (L) | Twist Bioscience. Human Methylome Panel product information (vendor data). [twistbioscience.com](https://www.twistbioscience.com/products/ngs/fixed-panels/human-methylome-panel) | `twist_methylome` |
| CAB standards | 97% non-CpG conversion; typical values of the TwistBFX delivery columns (TwistBFX is a CAB internal pipeline, not publicly released); spike-in defaults (C) | Center for Applied Bioinformatics, St Jude Children's Research Hospital, internal practice (not a publication) | `cab_delivery_cols`, `cab_spikein_skill` |

## Layer 3: tools whose outputs are read

The skill parses these formats but does not run the tools. Cite the tool that produced your inputs.

| Tool | Citation | Key |
|---|---|---|
| Bismark | Krueger F, Andrews SR. Bismark: a flexible aligner and methylation caller for Bisulfite-Seq applications. *Bioinformatics* 2011;27(11):1571-1572. [doi:10.1093/bioinformatics/btr167](https://doi.org/10.1093/bioinformatics/btr167) | `bismark` |
| MethylDackel | Ryan DP. MethylDackel. [github.com/dpryan79/MethylDackel](https://github.com/dpryan79/MethylDackel) | `methyldackel` |
| BISCUIT | Zhou W, Johnson BK, Morrison J, et al. BISCUIT: an efficient, standards-compliant tool suite for simultaneous genetic and epigenetic inference in bulk and single-cell studies. *Nucleic Acids Res* 2024;52(6):e32. [doi:10.1093/nar/gkae097](https://doi.org/10.1093/nar/gkae097) | `biscuit` |
| Qualimap 2 | Okonechnikov K, Conesa A, Garcia-Alcalde F. Qualimap 2: advanced multi-sample quality control for high-throughput sequencing data. *Bioinformatics* 2016;32(2):292-294. [doi:10.1093/bioinformatics/btv566](https://doi.org/10.1093/bioinformatics/btv566) | `qualimap` |
| Picard | Broad Institute. Picard toolkit. [broadinstitute.github.io/picard](https://broadinstitute.github.io/picard/) | `picard` |
| MultiQC | Ewels P, Magnusson M, Lundin S, Kaller M. MultiQC: summarize analysis results for multiple tools and samples in a single report. *Bioinformatics* 2016;32(19):3047-3048. [doi:10.1093/bioinformatics/btw354](https://doi.org/10.1093/bioinformatics/btw354) | `multiqc` |
| nf-core/methylseq | Ewels PA, Peltzer A, Fillinger S, et al. The nf-core framework for community-curated bioinformatics pipelines. *Nat Biotechnol* 2020;38:276-278. [doi:10.1038/s41587-020-0439-x](https://doi.org/10.1038/s41587-020-0439-x); pipeline: [nf-co.re/methylseq](https://nf-co.re/methylseq) | `nfcore` |

## Not cited

No threshold uses the EM-seq method paper (Vaisvila R, et al. *Genome Res* 2021;31:1280-1289,
[doi:10.1101/gr.266551.120](https://doi.org/10.1101/gr.266551.120)); the EM-seq lines come from the NEB control FAQ above.
Cite it only as background for the EM-seq chemistry itself.

## Copy-paste methods text

> Per-sample methylation QC was evaluated with the CAB-aiSkills `methylation-qc-evaluation` skill (version from
> `summary.json`; skill author(s) per AUTHORS.md). Library metrics were taken from <Bismark / MethylDackel / Picard /
> Qualimap / MultiQC outputs or the CAB TwistBFX delivery>, CpG coverage, methylation distribution, M-bias and replicate
> concordance (Pearson of CpG methylation at sites with >= 10 reads in both samples) were derived from the per-CpG
> tables, and each metric was judged against graded limits from the ENCODE WGBS standards, NEB EM-seq control
> documentation, Liu et al. 2019 (TAPS), Illumina DRAGEN 5-base documentation, Ziller et al. 2015 and a 97% non-CpG
> conversion standard. Thresholds, inputs and versions are recorded in the run directory.

Do not credit the skill author(s) for the standards or tools above.
