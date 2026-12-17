<p align="center">
  <img src="assets/CAB-aiSkills_logo.svg" alt="CAB aiSkills" width="440" />
</p>

# CAB-aiSkills

Portable **agent skills** (filesystem-discoverable folders with `SKILL.md` and tooling) for bioinformatics and omics workflows: each skill is a self-contained folder with `SKILL.md` (what the agent does), runnable scripts, and documentation. Install by copying or symlinking a skill into your client’s skill path (for example `.cursor/skills/<skill-name>/` in Cursor).

**Maintained by:** Toolbox curator in [AUTHORS.md](AUTHORS.md) (St Jude Children's Research Hospital). **Per-skill authors** and script copyrights: [AUTHORS.md](AUTHORS.md) Skills table.

**Attribution:** Three-layer policy (skill package vs bundled code vs scientific method): [docs/attribution.md](docs/attribution.md). Method citations live in each skill’s `references/citations.md`.

**License:** [CC BY-NC-SA 4.0](LICENSE.txt) (Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International).

---

## What the collection covers

<p align="center">
  <img src="assets/CAB-aiSkills_skill-map.svg" alt="CAB-aiSkills skill map: 24 skills in six areas: QC and benchmarking; peaks and genomic regions; data, references and tracks; pathways and enrichment; figures and visualization; reporting and AI tooling" width="100%" />
</p>

Regenerate the map after adding a skill: edit `CATEGORIES` in [docs/skill-map/make_skill_map.py](docs/skill-map/make_skill_map.py) and run `python3 docs/skill-map/make_skill_map.py` (it fails if a skill folder is missing from the map).

---

## Skills

### [pathway-enrichment-enrichr](pathway-enrichment-enrichr/README.md)

Runs **Enrichr** pathway enrichment over one gene list or many lists (GMT or TSV manifest), producing merged tables, **Excel** workbooks, **PDF** bar charts for top pathways, and for batch runs **heatmaps** and **dot plots**.

**Example prompt:** *Run Enrichr pathway enrichment on my gene list `genes.txt`, use library preset `stjudehg`, and write Excel summaries and PDF bar plots under `./enrichr_out`.*

---

### [tables-to-excel](tables-to-excel/README.md)

Merges **CSV / TSV / TXT** tables into a single **multi-sheet `.xlsx`** workbook with a first-sheet **`NameDictionary`** mapping each sheet to its source path for provenance.

**Example prompt:** *Merge `table1.tsv`, `table2.csv`, and `table3.txt` into one Excel file with a NameDictionary sheet; save as `./combined_tables.xlsx`.*

---

### [kde-correlation-scatter](kde-correlation-scatter/README.md)

Builds **publication-style 2D scatter plots with KDE density** comparing two differential experiments (e.g. RNA-seq DEG tables, ChIP-seq peaks, or `.rnk` scores), with Pearson/Spearman correlation, quadrant counts, and per-quadrant export lists.

**Example prompt:** *Make a KDE correlation scatter comparing `contrast_A.regulation.tsv` and `contrast_B.regulation.tsv` using directional p-values; write figures under `./plots`.*

---

### [volcano-grid-plot](volcano-grid-plot/README.md)

Builds **publication-ready grids of Volcano and/or MA plots** from multiple differential RNA-seq or differential binding tables, with shared axis limits, optional gene highlighting, and column-name harmonization guidance.

**Example prompt:** *Plot GSE202762 EGF timepoints from "volcano-grid-plot/examples" directory in natural order as a volcano grid plot. Highlight EGR1 on volcano and MA figures.*

---

### [reproducible-peaks](reproducible-peaks/README.md)

Generates **reproducible ChIP-seq / ATAC-seq peak sets** across replicates with **ChIP-R** from **narrowPeak**, **broadPeak**, or **SICER BED** (auto-converted), including audit logs and run metadata.

**Example prompt:** *Generate reproducible CTCF peaks with ChIP-R using the two BED files in `reproducible-peaks/examples` and save outputs under `agentResults/`.*

---

### [custom-ES-plot-GSEApy](custom-ES-plot-GSEApy/README.md)

Generates **GSEA enrichment score (ES) plots** and **statistics text files** from saved GSEApy `pre_res` pickle files **or** Broad Institute GSEA desktop output directories, with support for exact gene sets, regex patterns (e.g. `SOS_peaks.*`), list files, and `allGeneSets` — including non-significant gene sets omitted from default top-set figure exports.

**Example prompt (GSEApy pickle):** *From `GSEApy_prerank.pre_res.RNA.SynGR303_48h_vs_DMSO_48h.pkl`, plot enrichment for all `SOS_peaks.*` gene sets and save PNG/PDF/TXT under `agentResults/`.*

**Example prompt (Broad GSEA):** *From my Broad GSEA folder `48h.GseaPreranked.<timestamp>/`, replot ES plots for `REACTOME_HEME_SIGNALING` and all `CHIP.EP300.*48H.*UP` gene sets; save PNG/PDF/TXT under `agentResults/`.*

---

### [genomic-regions-annotation](genomic-regions-annotation/README.md)

Runs **genomic region annotation and interpretation** for ATAC-seq, ChIP-seq, CUT&Tag, CUT&RUN, and differential region results, including nearby-gene annotation, genomic feature assignment, reporting, visualization, and GSEA-ready exports. Requires an explicitly stated genome build.

**Example prompt:** *Run genomic region annotation on header-free BED files in `peaks/` using genome build `hg38`, and write outputs under `agentResults/`.*

---

### [genomic-regions-correlation](genomic-regions-correlation/README.md)

Compares two genomic-region BED files with **GenometriCorr**, producing reciprocal correlation reports and visualizations for `hg19`, `hg38`, or `mm10`. Requires an explicitly stated genome build and supports local or LSF execution.

**Example prompt:** *Compare `gained.bed` and `lost.bed` with GenometriCorr using `hg38`, and write the reports under `agentResults/`.*

---

### [genomic-set-analysis](genomic-set-analysis/README.md)

**Order-independent overlap** of genomic region sets (ChIP-seq, ATAC-seq, CUT&Tag, CUT&RUN, narrowPeak/broadPeak/BED) or gene sets (GMT) with **Intervene** (Venn / UpSet / pairwise), producing a membership matrix and mutually exclusive per-sector files. Optionally chains the **`genomic-regions-annotation`** skill for nearby-gene annotation and the **`pathway-enrichment-enrichr`** skill for Enrichr pathway enrichment of **both** the intersection sectors and the original inputs, plus gated expression summaries. Requires an explicitly stated genome build for annotation/pathway steps; motif enrichment and deeptools are planned but not yet available.

**Example prompt:** *Overlap the three BED files in `genomic-set-analysis/examples`, annotate against `hg38`, and run pathway enrichment for each intersection and for the original files; write outputs under `agentResults/`.*

---

### [tornado-plots](tornado-plots/README.md)

Generates **deepTools tornado plots and heatmaps** from BED region files and BigWig signal tracks using `computeMatrix reference-point` and `plotHeatmap`. Supports local execution and optional LSF `bsub` submission.

**Example prompt:** *Create a tornado plot from `Empty.Up2FC.Region.bed` and `Empty.Down2FC.Region.bed` using the supplied ChIP-seq BigWig tracks, and save outputs under `agentResults/`.*

---

### [bioinformatics-reporting](bioinformatics-reporting/README.md)

Inspects, validates, and combines **existing** bioinformatics outputs into polished **Quarto HTML/PDF reports** with provenance-backed metrics, portable staged artifacts, and a full audit trail. Supports RNA-seq, ATAC-seq, ChIP-seq, CUT&RUN/CUT&Tag, methylation, differential results, enrichment/GSEA, overlap analysis, QC summaries, and multi-omics result collections.

**Example prompt:** *Create a scientific bioinformatics report from the results in `agentResults/my-analysis-20260709T141453Z`, including overlap plots, enrichment tables, and an evidence-grounded executive summary; write HTML and PDF under `agentResults/`.*

---

### [colorblind-sim](colorblind-sim/README.md)

Simulates how figures appear under **color vision deficiency (CVD)** using **CBviz** (protanopia, deuteranopia, tritanopia, monochrome). Accepts PNG/JPEG/TIFF directly; converts PDF (and SVG/EPS when host tools are available) to PNG before simulation. Writes multi-panel preview figures plus a full run audit trail.

**Example prompt:** *Simulate colorblindness on my volcano plot `figures/volcano.png` (or `figure.pdf`) and save the CBviz panels under `agentResults/`.*

---

### [batch-effect-correction](batch-effect-correction/README.md)

Removes technical **batch effects** (run, lab, processing date) from count or log-scale feature × sample matrices with **ComBat**, **ComBat-Seq**, or **limma `removeBatchEffect`**. Ships a Bioconductor R CLI and a Python (InMoose) CLI whose ComBat-Seq output matches R exactly, supports per-contrast correction, and leaves a full run record.

**Example prompt:** *Remove the sequencing-run batch effect from `counts.tsv` with ComBat-Seq while preserving the treatment group, and write the corrected matrix under `agentResults/`.*

---

### [merge-bigwig-average](merge-bigwig-average/README.md)

Averages two or more replicate **bigWig** tracks into one per-base **mean track** with UCSC `bigWigMerge` / `bedGraphToBigWig`. Bundles chrom.sizes for hg38, hg19, mm10, and mm9, derives sizes automatically for other contigs (e.g. RNA-seq), and writes logs plus `run_metadata.json`.

**Example prompt:** *Average my three hg38 H3K27ac replicate bigWigs into one track for IGV and save it under `agentResults/`.*

---

### [igenomes-reference](igenomes-reference/README.md)

Finds and size-checks **Illumina iGenomes / AWS iGenomes** reference bundles (FASTA, GTF, aligner indices), then downloads and safely extracts them **only after explicit confirmation**, reporting the Bowtie2 index prefix.

**Example prompt:** *Get the mm10 Bowtie2 index from iGenomes into `/data/refs`; tell me the download size first.*

---

### [motif-seqkit-locate](motif-seqkit-locate/README.md)

Locates exact or **IUPAC-degenerate DNA motifs** genome-wide with **seqkit locate** (both strands or forward only), exporting correctly converted, sorted **0-based BED6**, optional **bedtools-merged** intervals, and a per-chromosome/strand hit summary.

**Example prompt:** *Find all GATA-like (`WGATAR`) and EcoRI (`GAATTC`) sites in `genome.fa` on both strands, merge overlapping hits, and write BED files under `agentResults/`.*

---

### [nf-metro-workflow-diagram](nf-metro-workflow-diagram/README.md)

Turns a Nextflow pipeline (or a stage description) into a slide-ready **metro-map workflow diagram** with **nf-metro**: validated JSON spec, placement sweep when auto-layout fails, light-mode **SVG/PNG/HTML** with warning checks, and a **redraw kit** to regenerate the map after the pipeline changes.

**Example prompt:** *Draw an nf-metro workflow map of the Nextflow pipeline in `my_pipeline/main.nf`, compact enough for one slide, and give me a redraw kit.*

---

### [bio-model-comparison](bio-model-comparison/README.md)

Compares biological AI models (foundation models, task-specific predictors, LLM-plus-biology agents) through the **Knowledge Boundary framework** of **Cai et al. 2026** ([arXiv:2611.17015](https://arxiv.org/abs/2611.17015)) and writes a print-ready **HTML report** that opens with a TL;DR. **BRIEF** mode compares named models; **CONSULT** mode starts from a biological problem, ranks a simple baseline and candidate models on a trust ladder, and writes a brief for an AI engineer. The skill applies, but does not originate, the framework.

**Example prompt:** *Compare RNA-FM, scGPT, and Geneformer: where does each model's knowledge stop? Write the HTML brief under `agentResults/`.*

---

### [methylation-benchmark](methylation-benchmark/README.md)

**Benchmarks two or more ways of producing DNA methylation calls** (pipelines, callers, protocols, kits) on the same samples. Arms from nf-core/methylseq, Bismark, MethylDackel, bedMethyl (modkit, ENCODE), or TwistBFX-style outputs are projected onto one reference CpG index; reports coverage, concordance by depth (Pearson, **Lin's CCC**, MAE, RMSE), **Bland-Altman** bias, genomic-context differences, replicate reproducibility, and M-bias, with 300-dpi figures and an interactive HTML dashboard.

**Example prompt:** *Benchmark nf-core/methylseq against our Bismark calls for these libraries, split by CpG island, shore, and promoter.*

---

### [peak-qc-evaluation](peak-qc-evaluation/README.md)

Gives every **ChIP-seq, CUT&RUN, CUT&Tag, or ATAC-seq** sample an evidence-graded **QC verdict** (POOR / CAUTION / ACCEPTABLE / GOOD / INCONCLUSIVE) against ENCODE standards, method papers, and CAB lab practice; compares replicates by bigWig correlation, PCA, and peak overlap; and writes an interactive HTML report. Accepts results from **any pipeline** (nf-core, ENCODE, hand-made MACS/SEACR runs, MultiQC tables) through a sample manifest or column-synonym mapping, auto-detects the CAB standard-report and PeakQC layouts, and reports missing metrics as not assessed, never as a pass.

**Example prompt:** *Evaluate the QC of the nf-core/chipseq results in `/data/chip/results` and tell me which replicates are outliers and why.*

---

### [expression-qc-evaluation](expression-qc-evaluation/README.md)

Per-sample **bulk RNA-seq QC verdicts** for outputs of **any pipeline**: nf-core/rnaseq, featureCounts/HTSeq matrices, Salmon/kallisto/RSEM quantifications, and MultiQC/Picard/RSeQC/Qualimap metrics (CAB Automapper deliveries are auto-detected). Grades depth, mapping, strandedness, composition, complexity, replicate concordance, and PCA/RLE outliers against ENCODE and GTEx limits, with an interactive HTML report; metrics the pipeline did not provide are reported as not assessed.

**Example prompt:** *Evaluate the QC of my nf-core/rnaseq results in `results/`: which samples are poor and why?*

---

### [methylation-qc-evaluation](methylation-qc-evaluation/README.md)

Gives every **DNA methylation sequencing** sample (WGBS/RRBS/capture bisulfite, EM-seq, TAPS, Illumina 5-base) a graded **QC verdict** against evidence-graded thresholds (ENCODE WGBS, NEB, TAPS, DRAGEN): yield, mapping, duplication, depth, conversion, M-bias, CpG coverage, and replicate concordance, with an evidence inventory and an interactive HTML report. Reads **any pipeline's** outputs through a reviewed manifest and metrics tables (nf-core/methylseq, Bismark, MethylDackel, Biscuit, MultiQC, Picard, Qualimap) and auto-detects TwistBFX-style deliveries.

**Example prompt:** *Here is my nf-core/methylseq results folder: which EM-seq samples are good, and did conversion work?*

---

### [skill-forge](skill-forge/README.md)

Turns incomplete activity logs, shell histories, notes, examples, or outlines into an evidence-linked **SkillSpec** and a staged, human-reviewed **Agent Skill proposal**. Inventories evidence without running it, classifies public vs. custom code dependencies, checks existing skill coverage (reuse / compose / novel / blocked / no-update), and packages the result as standalone or codebase-dependent; every generated skill bundles a run recorder that writes a full audit trail. Originally designed at the **KIDS26 biohackathon** (team project *AutoCAB: Turning Everyday Scientific Workflows into Reusable AI Agent Skills*).

**Example prompt:** *Here are my shell history and notes from preparing sorted, indexed BAMs with flagstat reports; turn them into a reusable skill and show me what still needs my approval.*
