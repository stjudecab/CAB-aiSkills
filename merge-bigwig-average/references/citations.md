# Citations and layered attribution

## Contents

- Layer 1: skill package
- Layer 2: bundled scripts
- Layer 3: methods, external tools, and data
- Copy-paste methods text

Follow the repository three-layer policy: [../../docs/attribution.md](../../docs/attribution.md).

## Layer 1: skill package

CAB-aiSkills `merge-bigwig-average` skill: credit the skill author(s) in [../../AUTHORS.md](../../AUTHORS.md) and
`metadata.author` in [SKILL.md](../SKILL.md). This credits packaging and the audited wrapper, not the merge method.

## Layer 2: bundled scripts

- `scripts/merge_bigwig.sh`: core pipeline borrowed from Wolfgang Resch, "Merge bigwig files" (2014),
  [wresch.github.io/2014/01/31/merge-bigwig-files.html](http://wresch.github.io/2014/01/31/merge-bigwig-files.html);
  modifications (auto chrom sizes, portable tool lookup) Copyright Wojciech Rosikiewicz && St Jude.
- `scripts/merge_bigwig_average.py`, `scripts/run_logging.py`, `scripts/skill_env.py`, `scripts/ensure_env.sh`:
  Copyright Wojciech Rosikiewicz && St Jude (see file headers).

## Layer 3: methods, external tools, and data

| Tool / data | Citation | Key |
|-------------|----------|-----|
| **bigWig format and UCSC kent utilities** (`bigWigMerge`, `bedGraphToBigWig`, `bigWigInfo`) | Kent WJ, Zweig AS, Barber G, Hinrichs AS, Karolchik D. BigWig and BigBed: enabling browsing of large distributed datasets. *Bioinformatics* 2010;26(17):2204-2207. [doi:10.1093/bioinformatics/btq351](https://doi.org/10.1093/bioinformatics/btq351). Binaries: [hgdownload.soe.ucsc.edu/admin/exe/](https://hgdownload.soe.ucsc.edu/admin/exe/); source: [github.com/ucscGenomeBrowser/kent](https://github.com/ucscGenomeBrowser/kent) | `ucsc-bigwig` |
| **Merge recipe** (sum, scale by 1/N, sort, convert) | Resch W. Merge bigwig files. 2014. [wresch.github.io/2014/01/31/merge-bigwig-files.html](http://wresch.github.io/2014/01/31/merge-bigwig-files.html) | `resch-merge-bigwig` |
| **Bundled chrom.sizes** (hg38, hg19, mm10, mm9) | UCSC Genome Browser assembly downloads, `<assembly>.chrom.sizes` ([hgdownload.soe.ucsc.edu/downloads.html](https://hgdownload.soe.ucsc.edu/downloads.html)) | `ucsc-chrom-sizes` |

The UCSC kent utilities are free for academic, non-profit, and personal use; commercial use requires a license from
UCSC (see the binaries page). They are installed from bioconda, not redistributed in this package.

## Copy-paste methods text

> Replicate bigWig tracks were averaged per base (sum of N tracks divided by N, missing coverage treated as zero) with
> UCSC `bigWigMerge` and `bedGraphToBigWig` (Kent et al., 2010) using the CAB-aiSkills `merge-bigwig-average` skill
> (skill author(s) per AUTHORS.md; repository URL). Tool versions and parameters are recorded in `run_metadata.json`.

Do not cite the skill author(s) as inventors of the bigWig format or the kent utilities.
