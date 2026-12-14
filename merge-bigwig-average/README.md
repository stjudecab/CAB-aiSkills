<p align="center">
  <img src="assets/CAB-aiSkills_merge-bigwig-average.svg" alt="merge-bigwig-average skill badge" width="520" />
</p>

# Merge bigWig average — Agent Skill

Portable **Agent Skill** that averages two or more bigWig tracks into one per-base mean bigWig with UCSC
`bigWigMerge` and `bedGraphToBigWig`, wrapped in a Python CLI that validates inputs and writes a full audit trail.
Agent-facing instructions: [SKILL.md](SKILL.md).

## Persistent environment

| Item | Value |
|------|-------|
| Cache | `~/.cache/cursor-skills/merge-bigwig-average/conda-env/` |
| Spec | [environment.yml](environment.yml) (Python, ucsc-bigwigmerge, ucsc-bedgraphtobigwig, ucsc-bigwiginfo, coreutils, gawk, pytest) |
| Setup | `bash scripts/ensure_env.sh` |
| Rebuild | `bash scripts/ensure_env.sh --force-rebuild` or `rm -rf ~/.cache/cursor-skills/merge-bigwig-average` |
| Backend | Conda-family prefix install (micromamba -> mamba -> conda); kent utilities are bioconda binaries |
| Bring your own tools | set `UCSC_BINDIR` (or `PATH`) and `MERGE_BIGWIG_AVERAGE_SKIP_ENV_BOOTSTRAP=1` |

Host prerequisites: bash, micromamba/mamba/conda, `sha256sum` or `shasum`. First build needs network (validated with
mamba on Linux x86_64, 2026-12-14). macOS has not been validated.

## Install

Copy or symlink this folder into your agent's skills directory (for example `.cursor/skills/merge-bigwig-average/`),
then run `bash scripts/ensure_env.sh` once.

## Layout

| Path | Role |
|------|------|
| [SKILL.md](SKILL.md) | Agent workflow |
| [scripts/merge_bigwig_average.py](scripts/merge_bigwig_average.py) | Entry point: validation, chrom.sizes aliases, logs, `run_metadata.json` |
| [scripts/merge_bigwig.sh](scripts/merge_bigwig.sh) | Merge pipeline (bigWigMerge, 1/N scaling, sort, bedGraphToBigWig) |
| [scripts/run_logging.py](scripts/run_logging.py) | Reproducibility helpers |
| [scripts/ensure_env.sh](scripts/ensure_env.sh), [scripts/skill_env.py](scripts/skill_env.py), [scripts/run_with_skill_env.sh](scripts/run_with_skill_env.sh) | Persistent environment helpers |
| [assets/chrSizes/](assets/chrSizes/) | UCSC chrom.sizes: hg38, hg19, mm10, mm9 |
| [references/citations.md](references/citations.md) | Method, script origin, data sources |
| [examples/](examples/) | Toy bedGraphs, toy chrom.sizes, evaluation prompts |
| [tests/](tests/) | Pytest suite |

## Example usage

```bash
cd merge-bigwig-average
bash scripts/ensure_env.sh
python scripts/merge_bigwig_average.py \
  --output agentResults/merge-bigwig-average-RUNID/H3K27ac.mean.bw \
  --chromSizes hg38 \
  --inputs rep1.bw rep2.bw rep3.bw \
  --sortMemGb 4 --runId RUNID \
  --agentRequest "Average the three H3K27ac replicates"
```

Use `--chromSizes auto` when the inputs carry extra contigs (RNA-seq spike-ins, custom references).

## Testing

```bash
PREFIX="$(bash scripts/ensure_env.sh --print-prefix)"
PATH="$PREFIX/bin:$PATH" MERGE_BIGWIG_AVERAGE_SKIP_ENV_BOOTSTRAP=1 \
  "$PREFIX/bin/python" -m pytest tests -q
```

11 tests; the three end-to-end tests skip when the kent utilities are not available. They build bigWigs from the toy
bedGraphs and check the per-base mean through `bigWigInfo`.

## Citation

- bigWig format and UCSC kent utilities: Kent et al., *Bioinformatics* 2010 (doi:10.1093/bioinformatics/btq351)
- Merge recipe: W. Resch, "Merge bigwig files" (2014)
- Skill package: CAB-aiSkills `merge-bigwig-average`, author(s) per [AUTHORS.md](../AUTHORS.md)

Details and copy-paste text: [references/citations.md](references/citations.md).

## License

Skill packaging and scripts: [CC BY-NC-SA 4.0](../LICENSE.txt). The UCSC kent utilities are installed from bioconda
and keep their own license (free for academic, non-profit, and personal use).

Maintainer: Wojciech Rosikiewicz. Changes: [CHANGELOG.md](CHANGELOG.md).
