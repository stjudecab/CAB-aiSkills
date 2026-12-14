---
name: methylation-benchmark
description: "Benchmark two or more ways of producing DNA methylation calls (pipelines, aligners, callers, library protocols, kits, labs) on the same samples: project every arm onto one reference CpG index, compare library and uniform CpG metrics, coverage, site-level concordance by depth (Pearson, Lin's CCC, MAE, RMSE, bias), Bland-Altman and binomial discordance, genomic context (CpG islands, shores, shelves, promoters, gene structure, repeats, cCREs, CpG density), TSS/CGI/CTCF/gene-body profiles, cross-sample PCA, replicate reproducibility and M-bias, with publication-ready figures and a self-contained HTML report. Use when asked to compare or benchmark methylation pipelines on the same reads, or library protocols, kits or labs on the same samples (WGBS, EM-seq, TAPS, 5-base)."
license: CC-BY-NC-SA-4.0
compatibility: "Requires Python >=3.10,<3.13 with numpy, pandas, scipy, polars, pysam, matplotlib-base and tabulate (pinned in environment.yml; persistent Conda/micromamba prefix under ~/.cache/cursor-skills/methylation-benchmark/ created by scripts/ensure_env.sh). Local filesystem only; no network at run time (public annotations are downloaded once by the user). Linux or macOS."
metadata:
  author: Wojciech Rosikiewicz <rosikiewicz@gmail.com>
  version: "0.3.0"
  status: draft
  last_reviewed: "2026-12-14"
  generated_by: skill-forge
allowed-tools: shell python
---

# Methylation Benchmark

## Purpose

Give analysts a reproducible, scenario-aware comparison of methylation profiling approaches that says where and
how much they agree, which is biased in which direction and in which genomic contexts.

## When to use

- Compare nf-core/methylseq and another pipeline's methylation calls for the same libraries.
- Benchmark EM-seq against WGBS (or TAPS against EM-seq) on the same samples.
- How do methylation levels differ between two pipelines in CpG islands, shores and promoters?
- Make publication figures comparing two methylation protocols.
- Which methylation pipeline gives more coverage or more concordant replicates?

## When not to use

- Per-sample QC verdicts of one delivery (use `methylation-qc-evaluation`).
- Differential methylation between conditions.
- Running the mapping pipelines themselves (nf-core/methylseq, Bismark, bwa-meth/MethylDackel workflows).
- Illumina methylation arrays.
- Long-read (nanopore/PacBio) per-read modification calling benchmarks.

## Inputs

- **`design`** (required): TSV, one row per sample x arm (columns below).
- **`reference_dir`** (required): directory built by `mbench.py reference` from the genome FASTA and public
  annotations ([references/annotations.md](references/annotations.md)).
- **`mode`** (required): `pipeline` (same reads, different processing) or `protocol` (same samples, different libraries).
- **`reference_arm`** (optional): arm used as A in every pair (default: all pairs).

Supported inputs are outputs of common methylation pipelines, for example nf-core/methylseq (rastair,
MethylDackel or Bismark calls found automatically), Bismark coverage files, MethylDackel-style bedGraphs and
TwistBFX-style deliveries (bwa-meth + MethylDackel; summary table, `METHYLATION/`, `STATS/`).

## Hard rules

1. State the scenario. `--mode pipeline` means the arms processed the **same reads**: every difference comes from
   processing, so per-library paired views, Bland-Altman, discordant CpGs and difference profiles carry the message.
   `--mode protocol` means the arms are **different libraries of the same samples**: differences mix chemistry,
   library noise and depth, so compare arm-vs-arm agreement against within-arm replicate agreement and use
   `--depthMatch` when depths differ. Never present a protocol comparison as if the reads were shared.
2. Agreement is not accuracy. Without a truth set (fully methylated / unmethylated standards or a reference methylome)
   the report says which arm reads higher or lower, covers more and agrees better with replicates. It never says which
   arm is "correct".
3. Every arm is projected onto one reference CpG index (all CpGs of the build, strands merged). Statistics use the
   nuclear universe (autosomes and chrX); chrY and chrM are reported separately. Off-reference calls (SNP-created CpGs,
   spike contigs) are counted per sample and shown in the provenance, not silently dropped.
4. Concordance is always shown across coverage thresholds (1, 3, 5, 10, 15, 20, 30x). Headline numbers use >=10x in
   both arms and say so.
5. Genomic contexts are exclusive within a family (gene structure by priority promoter > 5'UTR > 3'UTR > CDS > other
   exon > intron > upstream 1-5 kb > intergenic; CGI island > shore > shelf > open sea). Families are not combined, so
   annotation overlap does not inflate any class (MethylBench caution).
6. The design sheet is the contract. SAMPLE_KEY pairs rows across arms; a sample missing in one arm is reported per
   arm and left out of the pairs. Control-only libraries are marked `ROLE=control_library`: they keep their rows in
   the tables (with the role), are excluded from cross-sample and replicate statistics and from the context,
   profile and concordance figures, and are marked in the library figure (F01).
7. A figure that fails is listed as FAILED with its error in `figures/figures.json` and in the report. Never drop it
   silently or describe it as produced.
8. Per-sample QC verdicts come from `methylation-qc-evaluation`, not from this skill. For an arm that is not a
   TwistBFX-style delivery, run `export-twistbfx` first and evaluate the view.
9. Record every run with `scripts/record_run.py` (request, commands, parameters, resolved environment, versions).

## Design sheet

One row per sample x arm (templates: `examples/design.pipeline.example.tsv`, `examples/design.protocol.example.tsv`):

| Column | Required | Meaning |
|---|---|---|
| `ARM` | yes | Pipeline, protocol, kit or lab label |
| `SAMPLE_KEY` | yes | Biological sample (protocol mode) or library (pipeline mode) shared across arms |
| `SAMPLE_ID` | yes | Sample name inside the arm's delivery |
| `GROUP` | yes | Replicate group |
| `ADAPTER` | yes | `twistbfx` (TwistBFX-style delivery), `nfcore_methylseq` (rastair, MethylDackel or Bismark outputs found automatically), `bedgraph` (MethylDackel-style chrom, start, end, pct, nM, nU), `bismark_cov` |
| `DELIVERY_DIR` / `CPG_FILE` | one of | Delivery root (library metrics and M-bias are read from it) or a single CpG table |
| `LABEL` | no | Display label (default SAMPLE_KEY) |
| `ROLE` | no | `sample` (default) or `control_library` |
| `INVERTED` | no | `yes` when the table reports unmodified instead of modified counts |
| `INCLUDED` | no | `yes` (default) or `no` |

## Persistent runtime environment (CRITICAL)

Run once before the first command (creates or reuses `~/.cache/cursor-skills/methylation-benchmark/conda-env/`
from `environment.yml` with micromamba, mamba or conda):

```bash
bash scripts/ensure_env.sh                 # create/reuse; --print-python / --print-prefix
bash scripts/ensure_env.sh --force-rebuild # or: rm -rf ~/.cache/cursor-skills/methylation-benchmark
```

`scripts/mbench.py` re-executes itself with the cached interpreter (`scripts/skill_env.py`); use
`bash scripts/run_with_skill_env.sh <command>` for other commands. `METHYLATION_BENCHMARK_SKIP_ENV_BOOTSTRAP=1`
skips the bootstrap when the current Python already has the pinned packages (tests, development).

## Workflow

1. Create the run with `scripts/record_run.py init` (verbatim request -> `agent_request.txt`; decisions, design
   review and the exact CLI in `agent_workflow.md`).
2. Write and review the design sheet; choose the scenario (pipeline = same reads, protocol = same samples,
   different libraries).
3. Build the reference once per genome build (see Usage) from the FASTA, UCSC cpgIslandExt and rmsk, a GENCODE GTF
   and optionally ENCODE cCREs; reuse it for every benchmark.
4. Ingest every design row: CpG calls via the arm's adapter, strands merged onto the reference index, library
   metrics and M-bias read from the delivery.
5. Optional: `export-twistbfx` for arms that are not TwistBFX-style deliveries, then `methylation-qc-evaluation`
   on each arm for per-sample QC verdicts.
6. `mbench.py --runDir <RUN_DIR> all ...` (compute, plots, report) through `record_run.py exec`.
7. Check outputs (Quality checks), finalize and validate the run, report findings with the scenario stated.
8. Human review: confirm the scenario, sample pairing, control libraries and which differences matter before any
   conclusion about one arm being better.

## Usage

```bash
# once per genome build (see references/annotations.md)
python scripts/mbench.py reference --fasta <GENOME.fa> --refDir <REF_DIR> --genome hg38 \
  --cgi <cpgIslandExt.txt.gz> --rmsk <rmsk.txt.gz> --gtf <gencode.gtf.gz> [--ccre <GRCh38-cCREs.bed>]
# per benchmark (--runDir also writes <RUN_DIR>/logs/mbench.log)
python scripts/mbench.py --runDir <RUN_DIR> ingest --design <DESIGN.tsv> --refDir <REF_DIR> --outDir <WORK_DIR> --workers 4
python scripts/mbench.py --runDir <RUN_DIR> all --design <DESIGN.tsv> --refDir <REF_DIR> --workDir <WORK_DIR> \
  --outDir <RUN_DIR>/outputs --mode pipeline|protocol [--referenceArm <ARM>] [--minCov 5] [--depthMatch] \
  [--title "<TITLE>"] [--geneFlank 2000] [--geneFlankBins 20] [--geneBodyBins 50]
# optional: TwistBFX-style view of another arm for methylation-qc-evaluation
python scripts/mbench.py export-twistbfx --design <DESIGN.tsv> --refDir <REF_DIR> --workDir <WORK_DIR> --arm <ARM> --viewDir <VIEW_DIR>
```

`compute`, `plots` and `report` can be run separately (same arguments; `plots` and `report` only read `<OUT_DIR>`).
Exit status 0 on success, 2 on design or input errors. Ingest skips existing count files unless `--force`.
The gene-body metaprofile uses the deepTools `computeMatrix scale-regions` layout: `--geneFlank` bp (max 5000) up-
and downstream in `--geneFlankBins` bins each, TSS to TES scaled to `--geneBodyBins` bins. A reference directory
built before 0.2.0 has no `dist_gene` array and stops `compute` with exit 2; rebuild it into a new `--refDir`.

## Resources

Counts are kept as one uint32 vector pair per sample x arm (about 235 MB for hg38). Measured on hg38 with 24
sample x arm vectors: `reference` 102 s; `ingest --workers 12` 134 s with a 105 GB peak (about 9 GB per worker,
rastair tables are the largest); `all` 12.4 min on one core with a 10.3 GB peak (about 0.45 GB per vector). All
steps are single-process except `ingest --workers`. On a batch scheduler request one core and the total memory for
`compute`/`all`, and `<workers>` cores with about 9 GB each for `ingest`; check whether your scheduler charges memory
per slot or per job.

## Outputs

`<OUT_DIR>/report.html` (self-contained), `report.md`, `summary.json`, `tables/*.tsv`, `figures/F*.png|pdf`,
`figures/figures.json`, `data/bench_data.json`.

`report.html` is an interactive dashboard in the same style as the CAB-aiSkills `*-qc-evaluation` reports: navy
sidebar opened by the inlined CAB aiSkills logo (`assets/logo.svg`, placed in the sidebar brand block exactly as
`peak-qc-evaluation` places it through the shared core), pages grouped as Summary, Comparison (basic statistics,
coverage, concordance), Genomic context (context, profiles), Samples (samples and replicates, chromosomes and M-bias)
and Reference (methods with full citations, provenance); sortable, filterable wide tables with CSV export; figures
that enlarge on click. Every figure and table has a collapsed "How it is calculated and how to read it" panel; all
texts are generic templates in `scripts/mbench_texts.py` (edit wording there, never type run-specific numbers into
them). `assets/dashboard_core.css` is a verbatim copy of the shared core (sha256 in `assets/core_manifest.json`,
checked by the tests): edit the master copy in `peak-qc-evaluation` and re-sync, never this copy alone.
`scripts/check_dashboard.js` is an optional developer check in jsdom.

| Figure | Content |
|---|---|
| F01 | Library metrics by arm (paired slope plots in pipeline mode; box and strip in protocol mode) |
| F01b | Per-library differences B - A of every metric (pipeline mode) |
| F02 | CpG coverage curves (fraction of CpGs >= k reads) |
| F03 | CpG overlap: both arms, one arm only, at >=1x and >=10x |
| F04 | Methylation (beta) distribution per arm at >=10x |
| F05 | Per-library 2D density of arm A vs arm B |
| F06 | Concordance vs coverage threshold (Pearson, CCC, MAE, RMSE; depth-matched when requested) |
| F07 | Binned Bland-Altman (level-dependent bias) |
| F08 | CpGs discordant beyond binomial noise, by direction |
| F09 | Cross-sample correlation heatmap and PCA (arms vs biological groups) |
| F10 | Replicate concordance within each arm |
| F11/F12 | Methylation and relative depth by genomic context |
| F13 | Arm agreement by context (heatmaps) |
| F14/F15 | Profiles around TSS, CGI, CTCF sites and along gene bodies; F14b B - A difference profiles |
| F16 | Per-chromosome difference |
| F17 | M-bias per arm with each pipeline's inclusion bounds |

Metric rationale and literature mapping: [references/metrics.md](references/metrics.md).

## Scripts

| Script | Role |
|---|---|
| `scripts/mbench.py` | CLI: `reference`, `ingest`, `export-twistbfx`, `compute`, `plots`, `report`, `all`; global `--runDir`, `--verbose`, `--version` |
| `scripts/mbench_common.py` | constants, context vocabulary, palette, logging, count I/O |
| `scripts/mbench_reference.py` | CpG index from FASTA; exclusive CGI, gene, repeat, cCRE, density and singleton contexts; distances to TSS, CGI, CTCF |
| `scripts/mbench_ingest.py` | design validation, adapters, strand-merging projection, library metrics and M-bias readers |
| `scripts/mbench_compute.py` | all benchmark statistics |
| `scripts/mbench_plots.py` | figures (Okabe-Ito colours, 300-dpi PNG + vector PDF) |
| `scripts/mbench_report.py`, `scripts/mbench_dashboard.py`, `scripts/mbench_texts.py` | findings, report.md, summary.json, dashboard pages, explanation templates and References |
| `scripts/test_mbench.py` | 15 unit and end-to-end tests on a synthetic genome |
| `scripts/record_run.py`, `scripts/ensure_env.sh`, `scripts/skill_env.py`, `scripts/run_with_skill_env.sh` | run recorder and persistent environment helpers |

Scripts read only the declared inputs and write only under `--refDir`, `--outDir`/`--workDir`, `--viewDir` and
`<runDir>/logs/`. No network access.

## Reproducibility and documentation (CRITICAL)

Follow [references/runtime-reproducibility.md](references/runtime-reproducibility.md): `record_run.py init` before the
first command, `exec` for every command (pass `--runDir <RUN_DIR>` to `mbench.py`), a resolved environment snapshot
(`conda list --explicit` of the cached prefix), `record-version` for Python and key packages, `finalize` and
`validate`. Each run directory contains `run_metadata.json` (CAB-aiSkills schema, written by `finalize`),
`agent_request.txt`, `agent_workflow.md`, `commands.sh`, `logs/commands.log`, `logs/commands.jsonl`,
`logs/parameters.jsonl`, `logs/mbench.log`, `run_manifest.json`, `run_manifest.md`, `run_summary.json` and
`run_summary.md`. Report the run directory, key deliverables, parameters, findings and versions in chat.

## Quality checks

- Every design row resolves to an existing CpG table; otherwise exit status 2.
- Every arm is projected onto the same reference CpG index; off-reference calls are counted and reported.
- Statistics use the nuclear universe (autosomes + chrX); chrY and chrM are reported separately.
- Every figure is rendered or listed as FAILED with the error; no silent omission.
- Concordance is reported at several coverage thresholds, never at one hidden cut-off.
- All random steps are seeded (20261207).
- The report names the scenario, states that agreement is not accuracy, and shows the logo in the sidebar.
- `run_metadata.json` and `logs/mbench.log` exist; scan `logs/mbench.log` for WARNING/ERROR.

## Attribution

Report separately:

1. **Methods** — Lin's CCC (Lin 1989, *Biometrics*), Bland-Altman (Bland & Altman 1986, *Lancet*), two-proportion
   z-test, M-bias (Hansen et al. 2012), annotation sources (UCSC, GENCODE, RepeatMasker, ENCODE) and the tools whose
   outputs were parsed (Bismark, MethylDackel, nf-core/methylseq, rastair): [references/citations.md](references/citations.md).
2. **Skill package** — CAB-aiSkills `methylation-benchmark` (Wojciech Rosikiewicz; AUTHORS.md / `metadata.author`).

Do not credit the skill author for the statistical methods, annotations or upstream pipelines.
Package provenance: [references/forge-provenance.md](references/forge-provenance.md).

## Failure and escalation

- **Design row with missing path, unknown adapter or duplicated (ARM, SAMPLE_KEY).** Stop with exit status 2 and the row named.
- **An arm uses a CpG table format not covered by the adapters.** Use ADAPTER=bedgraph or bismark_cov with CPG_FILE after converting; do not guess columns.
- **A sample is missing in one arm.** It is shown in per-arm statistics and left out of the pairs.
- **Library metric files absent for an adapter.** Library columns are empty; CpG-derived metrics are still computed.
- **Annotation files for the genome build unavailable.** Stop at the reference step; list the files needed ([references/annotations.md](references/annotations.md)).
- **`input error: reference context has no dist_gene array`** (exit 2 in `compute`): the reference predates 0.2.0; rebuild it into a new `--refDir`.
- **`No Conda-family tool found`** from `ensure_env.sh`: install micromamba, mamba or conda. **Exit 137/143 during env create**: out of memory or preemption; rerun with more memory or micromamba.
- **`ModuleNotFoundError: No module named 'polars'`** (or pysam): the bootstrap was skipped in an interpreter without the pinned packages; unset `METHYLATION_BENCHMARK_SKIP_ENV_BOOTSTRAP` or run `bash scripts/ensure_env.sh`.
- **Matplotlib cache or font warnings on headless nodes**: set `MPLCONFIGDIR` to a writable directory.
- **The recorder cannot write a required run file.** Mark the run incomplete; do not report it as reproducible.
