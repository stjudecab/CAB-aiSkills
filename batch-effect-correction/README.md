<p align="center">
  <img src="assets/CAB-aiSkills_batch-effect-correction.svg" alt="batch-effect-correction skill badge" width="520" />
</p>

# Batch effect correction — Agent Skill

Portable **Agent Skill** that removes technical batch effects (run, lab, processing date) from feature x sample
matrices with **ComBat**, **ComBat-Seq**, or **limma removeBatchEffect**. It ships a Bioconductor R CLI
(`sva`, `limma`) and a Python CLI (InMoose ports). Agent-facing instructions: [SKILL.md](SKILL.md).

## Persistent environment

| Item | Value |
|------|-------|
| Cache | `~/.cache/cursor-skills/batch-effect-correction/conda-env/` |
| Spec | [environment.yml](environment.yml) (Python 3.11, pandas, numpy, patsy, pytest, InMoose 0.9.1, R >=4.4, sva >=3.50, limma, optparse) |
| Setup | `bash scripts/ensure_env.sh` |
| Rebuild | `bash scripts/ensure_env.sh --force-rebuild` or `rm -rf ~/.cache/cursor-skills/batch-effect-correction` |
| Backend | Conda-family prefix install (micromamba -> mamba -> conda); needed for the R/Bioconductor packages |
| Python-only | [requirements.txt](requirements.txt) in a venv you manage (no R backend) |

Host prerequisites: bash, micromamba/mamba/conda, `sha256sum` or `shasum`. First build needs network (about 1-2 min
with mamba on Linux x86_64; validated 2026-12-14). macOS has not been validated.

## Install

Copy or symlink this folder into your agent's skills directory (for example `.cursor/skills/batch-effect-correction/`
or `.claude/skills/batch-effect-correction/`), then run `bash scripts/ensure_env.sh` once.

## Layout

| Path | Role |
|------|------|
| [SKILL.md](SKILL.md) | Agent workflow |
| [scripts/batch_correct.R](scripts/batch_correct.R) | Bioconductor reference CLI (`combat`, `limma`, `combatSeq`, `combatSeq_full`) |
| [scripts/batch_correct.py](scripts/batch_correct.py) | Python CLI (`combat`, `combat_seq`) |
| [scripts/record_run.py](scripts/record_run.py) | Run recorder (manifest, summaries, `run_metadata.json`) |
| [scripts/ensure_env.sh](scripts/ensure_env.sh), [scripts/skill_env.py](scripts/skill_env.py), [scripts/run_with_skill_env.sh](scripts/run_with_skill_env.sh) | Persistent environment helpers |
| [references/](references/) | Method selection, formats, run contract, citations |
| [examples/](examples/) | Synthetic counts (60 x 8), metadata, positional design, summary template |
| [tests/](tests/) | Pytest suite |
| [skill-package.json](skill-package.json) | Recorder metadata (name, version, environment) |

## Example usage

```bash
cd batch-effect-correction
bash scripts/ensure_env.sh
# R reference: ComBat-Seq on raw counts
bash scripts/run_with_skill_env.sh Rscript scripts/batch_correct.R \
  -i examples/synthetic_counts.tsv -m examples/sample_metadata.tsv \
  -o agentResults/batch-effect-correction-RUNID/counts.combatseq.tsv --method combatSeq
# Python: same model through InMoose
python scripts/batch_correct.py -i examples/synthetic_counts.tsv -m examples/sample_metadata.tsv \
  -o agentResults/batch-effect-correction-RUNID/counts.combatseq.py.tsv --method combat_seq --data-scale counts
```

Agents wrap these commands with `scripts/record_run.py` (see
[references/runtime-reproducibility.md](references/runtime-reproducibility.md)).

## Testing

```bash
PREFIX="$(bash scripts/ensure_env.sh --print-prefix)"
PATH="$PREFIX/bin:$PATH" BATCH_EFFECT_CORRECTION_SKIP_ENV_BOOTSTRAP=1 \
  "$PREFIX/bin/python" -m pytest tests -q
```

12 tests; InMoose- and R-dependent tests skip with a reason when those backends are missing. The suite includes a
Python-vs-R ComBat-Seq agreement check.

## Citation

Cite the method and implementation, and credit the skill package separately:

- ComBat: Johnson, Li & Rabinovic, *Biostatistics* 2007 (doi:10.1093/biostatistics/kxj037)
- ComBat-Seq: Zhang, Parmigiani & Johnson, *NAR Genomics and Bioinformatics* 2020 (doi:10.1093/nargab/lqaa078)
- limma: Ritchie et al., *Nucleic Acids Research* 2015 (doi:10.1093/nar/gkv007)
- sva: Leek et al., *Bioinformatics* 2012 (doi:10.1093/bioinformatics/bts034)
- Python runs: InMoose (github.com/epigenelabs/inmoose) or pyComBat (Behdenna et al., *BMC Bioinformatics* 2023)
- Skill package: CAB-aiSkills `batch-effect-correction`, author(s) per [AUTHORS.md](../AUTHORS.md)

Full entries and copy-paste methods text: [references/citations.md](references/citations.md).

## License

Skill packaging and scripts: [CC BY-NC-SA 4.0](../LICENSE.txt). sva, limma, InMoose, and pyComBat keep their own licenses.

Maintainer: Wojciech Rosikiewicz. Changes: [CHANGELOG.md](CHANGELOG.md).
