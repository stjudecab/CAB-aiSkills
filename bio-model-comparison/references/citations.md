# Citations and layered attribution

## Contents

- Layer 3 — the method this skill applies (primary citation)
- Layer 1 — skill package
- Layer 2 — bundled scripts
- Other sources a report may cite
- Copy-paste methods text

Follow the repository three-layer policy: [../../docs/attribution.md](../../docs/attribution.md).

## Layer 3 — the method this skill applies (primary citation)

The **Knowledge Boundary framework** — the five design elements, the language lens, the four
layers of a knowledge boundary, the briefing parts, the trust ladder with a Rung 0 baseline, the
ten boundary questions, the peer sheet, the evidence-based starting map and the style rules — is
the work of:

> Tian Cai, Andrew Kleist, Jaimin Patel, Duccio Malinverni, Alexander K. Taylor, Malvika Sharan,
> Renato Umeton, M. Madan Babu. **AI for Biologists: The Knowledge Boundaries of Foundation Models
> in the Age of Agentic Systems.** arXiv:2611.17015 (2026).
> [https://arxiv.org/abs/2611.17015](https://arxiv.org/abs/2611.17015)
> (PDF: [https://arxiv.org/pdf/2611.17015](https://arxiv.org/pdf/2611.17015);
> DOI: [10.48550/arXiv.2611.17015](https://doi.org/10.48550/arXiv.2611.17015)).
> Corresponding author: Tian Cai.

| Item | Value |
|------|-------|
| Key | `cai2026knowledgeboundaries` |
| Interactive resource | [https://mb-group.github.io/ai4bio_review_resource/scrollytelling_standalone.html](https://mb-group.github.io/ai4bio_review_resource/scrollytelling_standalone.html) |
| How the skill uses it | `references/knowledge-boundary-framework.md` and `references/consultation-guide.md` paraphrase two briefing and consultation guides derived from this paper (the guides are not shipped with the skill). Every HTML report cites the paper under the title, in the closing verbatim **Source** box and in an attribution footer. |

BibTeX:

```bibtex
@misc{cai2026knowledgeboundaries,
  author        = {Cai, Tian and Kleist, Andrew and Patel, Jaimin and Malinverni, Duccio and
                   Taylor, Alexander K. and Sharan, Malvika and Umeton, Renato and Babu, M. Madan},
  title         = {{AI for Biologists}: The Knowledge Boundaries of Foundation Models in the Age of Agentic Systems},
  year          = {2026},
  eprint        = {2611.17015},
  archivePrefix = {arXiv},
  url           = {https://arxiv.org/abs/2611.17015},
  doi           = {10.48550/arXiv.2611.17015}
}
```

## Layer 1 — skill package

CAB-aiSkills `bio-model-comparison` skill — skill author: **Wojciech Rosikiewicz** (see
[../../AUTHORS.md](../../AUTHORS.md) and `metadata.author` in [SKILL.md](../SKILL.md)).
This credits the agent workflow, JSON schemas, renderers and tests only. **The skill author does not
claim the Knowledge Boundary framework or its rules**; credit them to Cai et al. (2026).

## Layer 2 — bundled scripts

- `scripts/render_comparison_html.py`, `scripts/render_consultation_html.py`, `tests/test_renderers.py`
  — Copyright Wojciech Rosikiewicz && St Jude (see file headers).
- `scripts/record_run.py` — CAB-aiSkills run recorder shared by several skills.

## Other sources a report may cite

Each report lists the model papers and independent evaluations the agent actually read in that run
(`sources_consulted`, `papers`). Cite those primary papers for any model-specific statement; the
skill does not bundle model papers.

## Copy-paste methods text

> Models were compared using the Knowledge Boundary framework of Cai et al. (AI for Biologists:
> The Knowledge Boundaries of Foundation Models in the Age of Agentic Systems, arXiv:2611.17015,
> 2026). The structured briefing and HTML report were produced with the CAB-aiSkills
> `bio-model-comparison` skill (skill packaging: Wojciech Rosikiewicz; repository URL), which
> applies but does not originate the framework. Model statements are sourced from the papers listed
> in the report.

Do not cite the skill author as the author of the framework.
