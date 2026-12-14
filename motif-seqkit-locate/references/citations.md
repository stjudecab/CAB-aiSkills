# Citations and layered attribution

## Contents

- Layer 1 — skill package
- Layer 2 — bundled scripts
- Layer 3 — methods and external tools
- Copy-paste methods text

Follow the repository three-layer policy: [../../docs/attribution.md](../../docs/attribution.md).

## Layer 1 — skill package

CAB-aiSkills `motif-seqkit-locate` skill — credit the skill author in
[../../AUTHORS.md](../../AUTHORS.md) and `metadata.author` in [SKILL.md](../SKILL.md).
This credits workflow orchestration and packaging only, not the motif-matching method.

## Layer 2 — bundled scripts

- `scripts/motif_locate.py`, `scripts/skill_env.py`, `scripts/ensure_env.sh`,
  `scripts/run_with_skill_env.sh` — Copyright Wojciech Rosikiewicz && St Jude (see file headers),
  CC BY-NC-SA 4.0.

## Layer 3 — methods and external tools

| Tool | Role | Citation | Key |
|------|------|----------|-----|
| **SeqKit** | `seqkit locate`: exact / IUPAC-degenerate motif matching on both strands | Shen W, Le S, Li Y, Hu F. SeqKit: a cross-platform and ultrafast toolkit for FASTA/Q file manipulation. *PLoS One* 2016;11(10):e0163962. [doi:10.1371/journal.pone.0163962](https://doi.org/10.1371/journal.pone.0163962) | `seqkit2016` |
| **SeqKit2** | current SeqKit release line used by the environment | Shen W, Sipos B, Zhao L. SeqKit2: a Swiss army knife for sequence and alignment processing. *iMeta* 2024;3(3):e191. [doi:10.1002/imt2.191](https://doi.org/10.1002/imt2.191) | `seqkit2024` |
| **BEDTools** | `bedtools merge` (optional merge) and `bedtools sort` (optional sort) | Quinlan AR, Hall IM. BEDTools: a flexible suite of utilities for comparing genomic features. *Bioinformatics* 2010;26(6):841–842. [doi:10.1093/bioinformatics/btq033](https://doi.org/10.1093/bioinformatics/btq033) | `bedtools2010` |

Software homepages: SeqKit <https://bioinf.shenwei.me/seqkit/>, BEDTools <https://bedtools.readthedocs.io/>.
Report the resolved versions from `run_metadata.json` (`tool_versions`).

## Copy-paste methods text

> Genome-wide occurrences of the motif(s) <MOTIFS> were located in <REFERENCE FASTA> with
> `seqkit locate` (SeqKit v<VERSION>; Shen et al. 2016, 2024) using degenerate IUPAC matching (`-d`),
> case-insensitive matching (`-i`) and <both strands | the forward strand only>. Matches were converted
> from 1-based inclusive to 0-based half-open BED6 coordinates and sorted by chromosome and start
> <; overlapping matches were merged with `bedtools merge` (BEDTools v<VERSION>; Quinlan and Hall 2010)>.
> The CAB-aiSkills `motif-seqkit-locate` skill (v<SKILL VERSION>) orchestrated these steps.
