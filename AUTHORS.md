# Authors and attribution

## Toolbox

| Role | Name | Contact |
|------|------|---------|
| **Curator / maintainer** | Wojciech Rosikiewicz | rosikiewicz [at] gmail {dot} com |
| **Curator / maintainer** | Hasan Al Reza | hasan.al.reza.bd@gmail.com |
| **Affiliation** | St Jude Children's Research Hospital | |

**License:** [Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International](LICENSE.txt) (CC BY-NC-SA 4.0) for skill packaging, documentation, and scripts unless noted otherwise in-file.

**Attribution policy (three layers):** [docs/attribution.md](docs/attribution.md) — separates skill packaging, bundled script authors, and scientific method citations.

---

## Skills

| Skill | Skill author / packager | Core scripts | Script attribution notes |
|-------|-------------------------|--------------|---------------------------|
| [volcano-grid-plot](volcano-grid-plot/README.md) | Wojciech Rosikiewicz | `volcano_ma_grid.py` | Copyright Wojciech Rosikiewicz && St Jude (see script header) |
| [kde-correlation-scatter](kde-correlation-scatter/README.md) | Wojciech Rosikiewicz | `plot_kde_correlation.py` | Copyright Wojciech Rosikiewicz && St Jude (see script header) |
| [tables-to-excel](tables-to-excel/README.md) | Wojciech Rosikiewicz | `tables_to_excel.py`, `logging_support.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers) |
| [pathway-enrichment-enrichr](pathway-enrichment-enrichr/README.md) | Wojciech Rosikiewicz | `run_pathway_enrichment.py`, `enrichment_postprocess.py`, `pathway_dotplot.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers) |
| [pathway-enrichment-enrichr](pathway-enrichment-enrichr/README.md) | — (upstream) | `enrichr_api.py` | Copyright Beisi Xu && St Jude (2016–); contributions Wojciech Rosikiewicz (2020–); **do not reassign** — see in-file header |
| [reproducible-peaks](reproducible-peaks/README.md) | Wojciech Rosikiewicz | `reproducible_peaks.py`, `sicer_to_broadpeak.py`, `logging_support.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers) |
| [custom-ES-plot-GSEApy](custom-ES-plot-GSEApy/README.md) | Wojciech Rosikiewicz | `plotGseapyPrerankEnrichment.py`, `broadGseaInput.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers) |
| [genomic-regions-annotation](genomic-regions-annotation/README.md) | Hasan Al Reza; Wojciech Rosikiewicz | `run_genomic_regions_annotation.py`, `voom2anno.sh`, `annotateGenomicFeatures.py`, `OrganizeAnnotationResults.py`, `BEDinContext.py`, `prepare_chromatin_model.py`, `plot_chromatin_state_heatmap.py` | Skill packaging: Hasan Al Reza && Wojciech Rosikiewicz && St Jude. Script headers: Hasan Al Reza (`run_genomic_regions_annotation.py`); Beisi Xu (`voom2anno.sh` and related helpers); Wojciech Rosikiewicz (`annotateGenomicFeatures.py`, `OrganizeAnnotationResults.py`, chromatin-state scripts) — see in-file notices |
| [genomic-regions-correlation](genomic-regions-correlation/README.md) | Hasan Al Reza | `run_genomic_regions_correlation.py`, `GC.sh`, `genometriCorr.r` | Copyright Hasan Al Reza && St Jude (see script headers) |
| [genomic-set-analysis](genomic-set-analysis/README.md) | Wojciech Rosikiewicz | `intervene_peaks_combine.py`, `expression_summary.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers) |
| [tornado-plots](tornado-plots/README.md) | Hasan Al Reza | `run-tornado-plots.py`, `link.sh`, `plot.sh` | Copyright Hasan Al Reza && St Jude (see script headers) |
| [bioinformatics-reporting](bioinformatics-reporting/README.md) | Wojciech Rosikiewicz | `render_report.py`, `build_report_model.py`, `quarto_report.py`, `report_common.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers) |
| [colorblind-sim](colorblind-sim/README.md) | Wojciech Rosikiewicz | `run_colorblind_sim.py`, `convert_to_png.py`, `run_logging.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers); method credit → CBviz / colorspacious |
| [batch-effect-correction](batch-effect-correction/README.md) | Wojciech Rosikiewicz | `batch_correct.py`, `batch_correct.R` | Copyright Wojciech Rosikiewicz && St Jude (see script headers); method credit → ComBat / ComBat-Seq / limma / sva / InMoose |
| [merge-bigwig-average](merge-bigwig-average/README.md) | Wojciech Rosikiewicz | `merge_bigwig_average.py`, `merge_bigwig.sh`, `run_logging.py` | `merge_bigwig.sh` core recipe after Wolfgang Resch (2014), modifications Copyright Wojciech Rosikiewicz && St Jude; other scripts Copyright Wojciech Rosikiewicz && St Jude; method credit → UCSC kent utilities |
| [igenomes-reference](igenomes-reference/README.md) | Wojciech Rosikiewicz | `igenomes_url.py`, `igenomes_fetch.py`, `run_logging.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers); data credit → Illumina iGenomes / AWS iGenomes |
| [motif-seqkit-locate](motif-seqkit-locate/README.md) | Wojciech Rosikiewicz | `motif_locate.py` | Copyright Wojciech Rosikiewicz && St Jude (see script header); method credit → SeqKit / BEDTools |
| [nf-metro-workflow-diagram](nf-metro-workflow-diagram/README.md) | Wojciech Rosikiewicz | `nfm_build.py`, `nfm_render.py`, `nfm_sweep.py`, `make_redraw_kit.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers); rendering by nf-metro (Jonathan Manning, Seqera Labs; MIT; not vendored) |
| [bio-model-comparison](bio-model-comparison/README.md) | Wojciech Rosikiewicz | `render_comparison_html.py`, `render_consultation_html.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers); **framework credit → Cai T, Kleist A, Patel J, Malinverni D, Taylor AK, Sharan M, Umeton R, Babu MM, arXiv:2611.17015** (the skill author does not claim the framework) |
| [methylation-benchmark](methylation-benchmark/README.md) | Wojciech Rosikiewicz | `mbench.py`, `mbench_common.py`, `mbench_reference.py`, `mbench_ingest.py`, `mbench_compute.py`, `mbench_plots.py`, `mbench_report.py`, `mbench_dashboard.py`, `mbench_texts.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers); method credit → Lin's CCC, Bland-Altman, Bismark / MethylDackel / nf-core/methylseq |
| [peak-qc-evaluation](peak-qc-evaluation/README.md) | Wojciech Rosikiewicz | `pqc_run.py`, `pqc_inputs.py`, `pqc_evaluate.py`, `pqc_assess.py`, `pqc_replicates.py`, `pqc_peaks.py`, `pqc_context.py`, `pqc_chipr.py`, `pqc_report.py`, `pqc_dashboard.py`, `pqc_plots.py`, `pqc_common.py`, shared `qc_dashboard_core.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers); thresholds credit → ENCODE (Landt et al. 2012), Kharchenko et al. 2008; optional ChIP-R |
| [expression-qc-evaluation](expression-qc-evaluation/README.md) | Wojciech Rosikiewicz | `expr_qc.py`, `expr_qc_layouts.py`, `expr_qc_inputs.py`, `expr_qc_metrics.py`, `expr_qc_assess.py`, `expr_qc_plots.py`, `expr_qc_dashboard.py`, `expr_qc_report.py`, `render_rules_reference.py`, shared `qc_dashboard_core.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers); thresholds credit → ENCODE, GTEx, RSeQC/TIN |
| [methylation-qc-evaluation](methylation-qc-evaluation/README.md) | Wojciech Rosikiewicz | `mqc.py`, `mqc_generic.py`, `mqc_inputs.py`, `mqc_metrics.py`, `mqc_assess.py`, `mqc_reference.py`, `mqc_refcount.py`, `mqc_plots.py`, `mqc_report.py`, `mqc_dashboard.py`, shared `qc_dashboard_core.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers); thresholds credit → ENCODE WGBS, NEB EM-seq, TAPS (Liu et al. 2019), Illumina DRAGEN |
| [skill-forge](skill-forge/README.md) | Wojciech Rosikiewicz (designer; adapted from the KIDS26 biohackathon team project *AutoCAB: Turning Everyday Scientific Workflows into Reusable AI Agent Skills*: Michael Gattas, Shaurita Hutchins, Madhan Kumar Tammineni, Jaison John, Prince Owusu, Beifang Niu, Wojciech Rosikiewicz) | `source_inventory.py`, `inspect_code_dependencies.py`, `skill_spec.py`, `forge_skill.py`, `validate_skill_package.py`, `manage_cbd_config.py` | Copyright Wojciech Rosikiewicz && St Jude (see script headers); origin KIDS26 biohackathon (team list in [skill README](skill-forge/README.md)) |

---

## How to cite or credit

Use **all applicable layers**; do not collapse them into a single author line.

### Layer 1 — CAB-aiSkills skill package

When referencing the **toolbox or a skill workflow** (agent instructions, wrappers, reproducibility logs):

- Credit the **skill author(s)** named in the Skills table below for that skill (and in the skill’s `SKILL.md` → `metadata.author`), plus a link to this repository.
- This credits **packaging and orchestration**, not external scientific methods. As new contributors ship skills, add or update rows in the Skills table—general docs refer to “skill author(s)” rather than a single fixed name.

### Layer 2 — Bundled scripts

When referencing **specific code files**:

| File | Credit |
|------|--------|
| `pathway-enrichment-enrichr/scripts/enrichr_api.py` | **Beisi Xu** (primary author per file header); note contributions from Wojciech Rosikiewicz where stated in-header |
| Other skill `scripts/*.py` | Author(s) named in that file’s copyright header (often matches the skill’s packager in the table above) |

### Layer 3 — Scientific methods and external tools

When describing **how results were computed** in a paper, grant, or methods section, cite the **primary tool papers**, not the skill packager:

| Skill | Method citation (canonical detail) |
|-------|----------------------------------|
| [reproducible-peaks](reproducible-peaks/references/citations.md) | **ChIP-R** — Newell et al., bioRxiv 2020 ([doi:10.1101/2020.11.24.396960](https://doi.org/10.1101/2020.11.24.396960)) |
| [pathway-enrichment-enrichr](pathway-enrichment-enrichr/references/citations.md) | **Enrichr** — Kuleshov et al., *NAR* 2016; Chen et al., *BMC Bioinformatics* 2013 |
| [custom-ES-plot-GSEApy](custom-ES-plot-GSEApy/references/citations.md) | **GSEA** — Subramanian et al., *PNAS* 2005; **GSEApy** — Fang et al., *Bioinformatics* 2022 ([doi:10.1093/bioinformatics/btac757](https://doi.org/10.1093/bioinformatics/btac757)) |
| [genomic-regions-annotation](genomic-regions-annotation/references/citations.md) | **CAB/St Jude genomic region annotation workflow** — credit bundled scripts per file headers and report the genome build / annotation resources used |
| [genomic-set-analysis](genomic-set-analysis/references/citations.md) | **Intervene** — Khan & Mathelier, *BMC Bioinformatics* 2017 ([doi:10.1186/s12859-017-1708-7](https://doi.org/10.1186/s12859-017-1708-7)); **BEDTools** — Quinlan & Hall, *Bioinformatics* 2010 |
| [colorblind-sim](colorblind-sim/references/citations.md) | **CBviz** — Flynn, GitHub ([wflynny/cbviz](https://github.com/wflynny/cbviz)); **colorspacious** — Smith et al. ([docs](https://colorspacious.readthedocs.io/)) |
| [batch-effect-correction](batch-effect-correction/references/citations.md) | **ComBat** — Johnson et al., *Biostatistics* 2007 ([doi:10.1093/biostatistics/kxj037](https://doi.org/10.1093/biostatistics/kxj037)); **ComBat-Seq** — Zhang et al., *NAR Genom Bioinform* 2020 ([doi:10.1093/nargab/lqaa078](https://doi.org/10.1093/nargab/lqaa078)); **limma** — Ritchie et al., *NAR* 2015; **sva** — Leek et al., *Bioinformatics* 2012; **InMoose** |
| [merge-bigwig-average](merge-bigwig-average/references/citations.md) | **bigWig / UCSC kent utilities** — Kent et al., *Bioinformatics* 2010 ([doi:10.1093/bioinformatics/btq351](https://doi.org/10.1093/bioinformatics/btq351)) |
| [igenomes-reference](igenomes-reference/references/citations.md) | **Illumina iGenomes**; **AWS iGenomes** ([ewels/AWS-iGenomes](https://github.com/ewels/AWS-iGenomes)) |
| [motif-seqkit-locate](motif-seqkit-locate/references/citations.md) | **SeqKit** — Shen et al., *PLoS One* 2016; **SeqKit2** — Shen et al., *iMeta* 2024; **BEDTools** — Quinlan & Hall, *Bioinformatics* 2010 |
| [nf-metro-workflow-diagram](nf-metro-workflow-diagram/references/citations.md) | **nf-metro** — Manning, Seqera Labs ([seqeralabs/nf-metro](https://github.com/seqeralabs/nf-metro)); optionally **Nextflow** — Di Tommaso et al., *Nat Biotechnol* 2017 |
| [bio-model-comparison](bio-model-comparison/references/citations.md) | **Knowledge Boundary framework** — Cai T, Kleist A, Patel J, Malinverni D, Taylor AK, Sharan M, Umeton R, Babu MM. *AI for Biologists: The Knowledge Boundaries of Foundation Models in the Age of Agentic Systems.* arXiv:2611.17015 (2026) ([arXiv](https://arxiv.org/abs/2611.17015)) |
| [methylation-benchmark](methylation-benchmark/references/citations.md) | **Lin's CCC** — Lin, *Biometrics* 1989; **Bland-Altman** — Bland & Altman, *Lancet* 1986; tools whose outputs are parsed: Bismark, MethylDackel, bwa-meth, nf-core/methylseq |
| [peak-qc-evaluation](peak-qc-evaluation/references/citations.md) | **ENCODE** ChIP-seq/ATAC-seq standards — Landt et al., *Genome Res* 2012; **NSC/RSC** — Kharchenko et al., *Nat Biotechnol* 2008; **ChIP-R** (Newell et al.) when reproducible peaks are produced; **ChromHMM** (Ernst & Kellis 2012) for the optional context stage |
| [expression-qc-evaluation](expression-qc-evaluation/references/citations.md) | **ENCODE** bulk RNA-seq standards; **GTEx** criteria; **RSeQC** — Wang et al., *Bioinformatics* 2012; **TIN** — Wang et al. 2016; **RLE** — Gandolfo & Speed 2018 |
| [methylation-qc-evaluation](methylation-qc-evaluation/references/citations.md) | **ENCODE** WGBS standards; **NEB** EM-seq controls; **TAPS** — Liu et al., *Nat Biotechnol* 2019; **Illumina DRAGEN** 5-base; Ziller et al., *Nat Methods* 2015; input formats from **Bismark** (Krueger & Andrews 2011), MethylDackel, BISCUIT |
| [skill-forge](skill-forge/references/citations.md) | No external method citation required; origin: KIDS26 biohackathon team project (see skill README) |

Per-skill copy-paste examples: each skill’s `references/citations.md` and README **Citation** section.

### Agents and automated reports

Report Layer 3 (method) and Layer 1 (skill) separately. See [docs/attribution.md](docs/attribution.md).
