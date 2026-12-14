<p align="center">
  <img src="assets/CAB-aiSkills_motif-seqkit-locate.svg" alt="motif-seqkit-locate skill badge" width="520" />
</p>

# motif-seqkit-locate — Agent Skill

Locates exact or IUPAC-degenerate DNA motifs in a FASTA with [SeqKit](https://bioinf.shenwei.me/seqkit/)
`seqkit locate`, converts the hits to sorted 0-based BED6 (optionally merged with BEDTools) and writes a
per-chromosome/strand summary plus a CAB-aiSkills audit trail. Agent-facing instructions: [SKILL.md](SKILL.md).

## Persistent environment

| Item | Value |
|------|-------|
| Cache | `~/.cache/cursor-skills/motif-seqkit-locate/conda-env/` |
| Spec | [environment.yml](environment.yml) (python, seqkit, bedtools, pytest) |
| Setup | `bash scripts/ensure_env.sh` |
| Rebuild | `bash scripts/ensure_env.sh --force-rebuild` (or `rm -rf ~/.cache/cursor-skills/motif-seqkit-locate`) |
| Backend | Conda-family prefix (micromamba → mamba → conda): seqkit and bedtools are Bioconda binaries |

Host prerequisites: bash, `sha256sum` or `shasum`, one of micromamba / mamba / conda, and `python3` ≥ 3.7 for
the auto-bootstrap (otherwise use `scripts/run_with_skill_env.sh`). The first build needs network access.

## Install

Copy or symlink this folder into your agent's skills directory (for example `.cursor/skills/motif-seqkit-locate/`
or `.claude/skills/motif-seqkit-locate/`).

## Layout

| Path | Role |
|------|------|
| [SKILL.md](SKILL.md) | Agent workflow |
| [scripts/motif_locate.py](scripts/motif_locate.py) | Main CLI: seqkit locate → BED6 → sort → optional merge → summary |
| [scripts/ensure_env.sh](scripts/ensure_env.sh), [scripts/skill_env.py](scripts/skill_env.py), [scripts/run_with_skill_env.sh](scripts/run_with_skill_env.sh) | Persistent environment helpers |
| [references/output-layout.md](references/output-layout.md) | Output files, `run_metadata.json` fields, coordinate convention |
| [references/citations.md](references/citations.md) | SeqKit / BEDTools citations, methods text |
| [examples/](examples/) | Synthetic FASTA and motif file; evaluation prompts |
| [tests/](tests/) | Pytest suite |

## Example usage

```bash
RUN=agentResults/motif-seqkit-locate-$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$RUN"
echo "Find GATA-like and EcoRI motifs in the synthetic genome" > "$RUN/agent_request.txt"
python scripts/motif_locate.py \
  --fasta examples/synthetic_genome.fa \
  --motifFile examples/motifs.fa \
  --outputPrefix "$RUN/motifs" \
  --merge stranded \
  --agentRequestFile "$RUN/agent_request.txt" \
  --agentWorkflow "Smoke run on the bundled synthetic data"
```

Expected: `motifs.bed` with 8 rows (4 per motif), `motifs.merged.bed`, `motifs.summary.tsv`,
`run_metadata.json`, `logs/motif_locate.log`, `logs/commands.log`.

## Testing

```bash
bash scripts/ensure_env.sh
bash scripts/run_with_skill_env.sh python -m pytest tests -q
```

Unit tests (coordinate converter on a hand-made seqkit TSV, motif parsing) run anywhere with pytest; the
end-to-end tests need `seqkit` and `bedtools` on `PATH` and are skipped otherwise. They check the
1-based → 0-based conversion against hand-derived coordinates on both strands and against
`seqkit locate --bed`.

## Citation

See [references/citations.md](references/citations.md). Cite **SeqKit** (Shen et al. 2016, *PLoS One*,
doi:10.1371/journal.pone.0163962; SeqKit2, Shen et al. 2024, *iMeta*, doi:10.1002/imt2.191) and, when
`--merge` or `--sortTool bedtools` is used, **BEDTools** (Quinlan & Hall 2010, *Bioinformatics*,
doi:10.1093/bioinformatics/btq033). Credit the CAB-aiSkills skill author separately for the workflow
(see [../AUTHORS.md](../AUTHORS.md)).

## License

Skill packaging and scripts: [CC BY-NC-SA 4.0](../LICENSE.txt). SeqKit (MIT) and BEDTools (MIT) keep their
own licenses and are installed, not vendored.

## Changelog

See [CHANGELOG.md](CHANGELOG.md). Maintainer: Wojciech Rosikiewicz.
