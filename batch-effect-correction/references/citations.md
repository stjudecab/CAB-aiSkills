# Citations and layered attribution

## Contents

- Layer 1: skill package
- Layer 2: bundled scripts
- Layer 3: methods and external tools
- Copy-paste methods text

Follow the repository three-layer policy: [../../docs/attribution.md](../../docs/attribution.md).

## Layer 1: skill package

CAB-aiSkills `batch-effect-correction` skill: credit the skill author(s) in [../../AUTHORS.md](../../AUTHORS.md) and
`metadata.author` in [SKILL.md](../SKILL.md). This credits workflow orchestration and packaging, not the methods.

## Layer 2: bundled scripts

- `scripts/batch_correct.py`, `scripts/batch_correct.R`, `scripts/skill_env.py`, `scripts/ensure_env.sh`:
  Copyright Wojciech Rosikiewicz && St Jude (see file headers).
- `scripts/record_run.py`: shared CAB-aiSkills run recorder.

## Layer 3: methods and external tools

| Method / tool | Citation | Key |
|---------------|----------|-----|
| **ComBat** | Johnson WE, Li C, Rabinovic A. Adjusting batch effects in microarray expression data using empirical Bayes methods. *Biostatistics* 2007;8(1):118-127. [doi:10.1093/biostatistics/kxj037](https://doi.org/10.1093/biostatistics/kxj037) | `combat` |
| **ComBat-Seq** | Zhang Y, Parmigiani G, Johnson WE. ComBat-seq: batch effect adjustment for RNA-seq count data. *NAR Genomics and Bioinformatics* 2020;2(3):lqaa078. [doi:10.1093/nargab/lqaa078](https://doi.org/10.1093/nargab/lqaa078) | `combat_seq` |
| **limma** (`removeBatchEffect`) | Ritchie ME, Phipson B, Wu D, Hu Y, Law CW, Shi W, Smyth GK. limma powers differential expression analyses for RNA-sequencing and microarray studies. *Nucleic Acids Research* 2015;43(7):e47. [doi:10.1093/nar/gkv007](https://doi.org/10.1093/nar/gkv007) | `limma` |
| **sva** (R package providing `ComBat`, `ComBat_seq`) | Leek JT, Johnson WE, Parker HS, Jaffe AE, Storey JD. The sva package for removing batch effects and other unwanted variation in high-throughput experiments. *Bioinformatics* 2012;28(6):882-883. [doi:10.1093/bioinformatics/bts034](https://doi.org/10.1093/bioinformatics/bts034); [Bioconductor](https://bioconductor.org/packages/sva/) | `sva` |
| **pyComBat** (Python ComBat fallback) | Behdenna A, et al. pyComBat, a Python tool for batch effects correction in high-throughput molecular data using empirical Bayes methods. *BMC Bioinformatics* 2023. [github.com/epigenelabs/pyComBat](https://github.com/epigenelabs/pyComBat) | `pycombat` |
| **InMoose** (Python `pycombat_norm`, `pycombat_seq`) | Epigene Labs. InMoose: the Integrated Multi Omic Open Source Environment. [github.com/epigenelabs/inmoose](https://github.com/epigenelabs/inmoose); [docs](https://inmoose.readthedocs.io/) | `inmoose` |

Cite ComBat or ComBat-Seq (the model) plus the implementation actually used (sva for R runs; InMoose or pyComBat for
Python runs). Versions are in `run_metadata.json` / `run_manifest.json`.

## Copy-paste methods text

> Batch effects (sequencing run) were removed with ComBat-Seq (Zhang et al., 2020) as implemented in the Bioconductor
> sva package (Leek et al., 2012; version from run metadata), with treatment group as a model covariate, via the CAB-aiSkills
> `batch-effect-correction` skill (skill author(s) per AUTHORS.md; repository URL). Commands, parameters and versions are
> recorded in `run_metadata.json`.

Do not cite the skill author(s) as inventors of ComBat, ComBat-Seq, limma, sva, pyComBat, or InMoose.
