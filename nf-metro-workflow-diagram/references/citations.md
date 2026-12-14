# Citations and layered attribution

## Contents

- Layer 1 — skill package
- Layer 2 — bundled scripts
- Layer 3 — methods and external tools
- Copy-paste figure credit

Follow the repository three-layer policy: [../../docs/attribution.md](../../docs/attribution.md).

## Layer 1 — skill package

CAB-aiSkills `nf-metro-workflow-diagram` skill — credit the skill author in
[../../AUTHORS.md](../../AUTHORS.md) and `metadata.author` in [SKILL.md](../SKILL.md). This credits the
workflow (stage grouping guidance, placement sweep, redraw kit) and packaging, not the renderer.

## Layer 2 — bundled scripts

- `scripts/nfm_build.py`, `scripts/nfm_render.py`, `scripts/nfm_sweep.py`, `scripts/make_redraw_kit.py`,
  `scripts/test_nfm_build.py`, `scripts/skill_env.py`, `scripts/ensure_env.sh`, `scripts/run_with_skill_env.sh` —
  Copyright Wojciech Rosikiewicz && St Jude (see file headers), CC BY-NC-SA 4.0.
- `scripts/record_run.py` — shared CAB-aiSkills run recorder.

## Layer 3 — methods and external tools

| Tool | Role | Citation | Key |
|------|------|----------|-----|
| **nf-metro** 2.1.0 | parses the metro-map Mermaid source, lays out and renders SVG/PNG/HTML | Manning J. *nf-metro*: generate metro-map-style SVG diagrams from Mermaid graph definitions. Seqera Labs, MIT license. <https://github.com/seqeralabs/nf-metro>; documentation <https://seqeralabs.github.io/nf-metro/latest/>; PyPI `nf-metro` | `nfmetro` |
| **Nextflow** (optional) | `-preview -with-dag` dependency check | Di Tommaso P, Chatzou M, Floden EW, Barja PP, Palumbo E, Notredame C. Nextflow enables reproducible computational workflows. *Nat Biotechnol* 2017;35(4):316–319. [doi:10.1038/nbt.3820](https://doi.org/10.1038/nbt.3820) | `nextflow2017` |

nf-metro author and URLs are taken from the package metadata of `nf-metro==2.1.0` on PyPI. nf-metro has no
journal article at the time of review; cite the repository and the version used.

## Copy-paste figure credit

> Workflow diagram drawn with nf-metro v2.1.0 (J. Manning, Seqera; https://github.com/seqeralabs/nf-metro)
> using the CAB-aiSkills `nf-metro-workflow-diagram` skill (v0.4.0).
