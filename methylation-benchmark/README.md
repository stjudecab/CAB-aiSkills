<p align="center">
  <img src="assets/CAB-aiSkills_methylation-benchmark.svg" alt="methylation-benchmark skill badge" width="520" />
</p>

# Methylation benchmark — Agent Skill

Portable **Agent Skill** that compares two or more ways of producing DNA methylation calls (pipelines, callers,
library protocols, kits, labs) on the same samples. Every arm is projected onto one reference CpG index; the skill
reports coverage, site-level concordance by depth (Pearson, Lin's CCC, MAE, RMSE), Bland-Altman bias, binomial
discordance, genomic-context and profile differences, replicate reproducibility and M-bias, with 300-dpi figures and
a self-contained HTML dashboard (CAB aiSkills logo in the sidebar). Inputs are methylation pipeline outputs, for
example nf-core/methylseq, Bismark, MethylDackel bedGraphs or TwistBFX-style deliveries. Agent-facing instructions:
[SKILL.md](SKILL.md).

## Persistent environment

| Item | Value |
|------|-------|
| Cache | `~/.cache/cursor-skills/methylation-benchmark/conda-env/` |
| Spec | [environment.yml](environment.yml) (Python >=3.10,<3.13; numpy, pandas, scipy, polars, pysam, matplotlib-base, tabulate, pytest pinned) |
| Setup | `bash scripts/ensure_env.sh` |
| Rebuild | `bash scripts/ensure_env.sh --force-rebuild` or `rm -rf ~/.cache/cursor-skills/methylation-benchmark` |
| Backend | Conda-family prefix (micromamba -> mamba -> conda); pysam from bioconda |
| Host tools | micromamba, mamba or conda; `sha256sum` or `shasum` |

The first setup needs network access; later runs reuse the cache. `scripts/mbench.py` re-executes itself with the
cached interpreter; set `METHYLATION_BENCHMARK_SKIP_ENV_BOOTSTRAP=1` to use the current Python instead.

## Install

Copy or symlink this folder into your agent's skills directory (for example `.cursor/skills/methylation-benchmark/`
or `.claude/skills/methylation-benchmark/`).

## Layout

```text
methylation-benchmark/
├── SKILL.md
├── environment.yml
├── scripts/            # mbench.py CLI + mbench_* modules, test_mbench.py, record_run.py, env helpers
├── assets/             # logo.svg (report sidebar), dashboard_core.css (shared, do not edit), dashboard_bench.*, badge
├── references/         # metrics.md, annotations.md, citations.md, runtime-reproducibility.md, forge-provenance.md
└── examples/           # design-sheet templates, evaluation prompts, run-summary template
```

## Usage

```bash
bash scripts/ensure_env.sh
python scripts/mbench.py reference --fasta genome.fa --refDir ref_hg38 --genome hg38 \
  --cgi cpgIslandExt.txt.gz --rmsk rmsk.txt.gz --gtf gencode.gtf.gz --ccre GRCh38-cCREs.bed
python scripts/mbench.py --runDir agentResults/methylation-benchmark-RUNID ingest \
  --design design.tsv --refDir ref_hg38 --outDir work --workers 4
python scripts/mbench.py --runDir agentResults/methylation-benchmark-RUNID all \
  --design design.tsv --refDir ref_hg38 --workDir work \
  --outDir agentResults/methylation-benchmark-RUNID/outputs --mode pipeline --referenceArm pipelineA
# protocol benchmark of capture vs whole-genome runs on a shared work dir (designs use COUNTS_ID)
python scripts/mbench.py --runDir agentResults/methylation-benchmark-RUNID all \
  --design design.kitA_vs_kitB.tsv --refDir ref_hg38 --workDir work \
  --outDir agentResults/methylation-benchmark-RUNID/outputs --mode protocol \
  --regions capture_targets.bed --thinTo auto --thinSkipArms ENCODE_ref --pairBy group
# study mode: one library sheet + one JSON config -> one benchmark per question (see SKILL.md)
python scripts/mbench.py study plan --sheet study_sheet.tsv --config study.json --studyDir study \
  --refDir ref_hg38 --workDir work
python scripts/mbench.py study run --studyDir study          # or --dryRun for study_commands.sh
python scripts/mbench.py study summarize --studyDir study
```

Design-sheet templates: `examples/design.pipeline.example.tsv` (same reads, two pipelines) and
`examples/design.protocol.example.tsv` (EM-seq vs WGBS of the same samples); study-mode templates
`examples/study_sheet.example.tsv` and `examples/study.example.json`. Annotation downloads:
[references/annotations.md](references/annotations.md). In agent runs wrap every command in
`scripts/record_run.py exec` ([references/runtime-reproducibility.md](references/runtime-reproducibility.md));
`finalize` writes `run_metadata.json`.

## Testing

```bash
cd methylation-benchmark
METHYLATION_BENCHMARK_SKIP_ENV_BOOTSTRAP=1 "$(bash scripts/ensure_env.sh --print-python)" -m pytest scripts/test_mbench.py -q
```

21 tests on a generated synthetic genome (two arms in different formats, both scenarios, depth matching): projection,
statistics, every figure, the bedMethyl reader and `--regions` mask, thinning, group pooling and protocol-vs-replicate
excess, `COUNTS_ID` reuse and the new CLI options, single-arm NOT APPLICABLE figures, ingest inversion and coordinate
warnings, study mode (plan, dry run, run, summarize, invalid configs), the shared stylesheet hash, the inlined sidebar logo and its placement, the References
section (Lin 1989, Bland & Altman 1986, Bismark, MethylDackel, nf-core/methylseq, bwa-meth) and the run log
`<runDir>/logs/mbench.log`. No network and no real data.

## Citation

Cite the methods and the parsed tools (Lin's CCC, Bland-Altman, M-bias, annotation sources, Bismark,
MethylDackel, nf-core/methylseq, rastair) from [references/citations.md](references/citations.md), and the skill
separately: CAB-aiSkills `methylation-benchmark` skill (Wojciech Rosikiewicz; repository URL).

## License

[CC BY-NC-SA 4.0](../LICENSE.txt). Public annotations and upstream pipelines keep their own licenses.

## Changelog

See [CHANGELOG.md](CHANGELOG.md). Maintainer: Wojciech Rosikiewicz.
