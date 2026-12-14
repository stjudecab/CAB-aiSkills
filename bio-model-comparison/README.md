<p align="center">
  <img src="assets/CAB-aiSkills_bio-model-comparison.svg" alt="bio-model-comparison skill badge" width="520" />
</p>

# Biological AI model comparison (Knowledge Boundary framework) — Agent Skill

> **This skill applies a framework it did not invent.** The Knowledge Boundary framework, its five
> design elements, language lens, four boundary layers, trust ladder, boundary questions and briefing
> rules come from:
>
> **Tian Cai, Andrew Kleist, Jaimin Patel, Duccio Malinverni, Alexander K. Taylor, Malvika Sharan,
> Renato Umeton, M. Madan Babu. "AI for Biologists: The Knowledge Boundaries of Foundation Models in the
> Age of Agentic Systems." arXiv:2611.17015 (2026).** <https://arxiv.org/abs/2611.17015>
> ([PDF](https://arxiv.org/pdf/2611.17015)). Corresponding author: Tian Cai.
>
> Wojciech Rosikiewicz authored the skill packaging (agent workflow, JSON schemas, HTML renderers,
> tests) only and does not claim the framework. The reference files paraphrase two briefing and
> consultation guides derived from the paper above; the guides themselves are not shipped.

Portable **Agent Skill** that turns a model comparison (BRIEF) or a biological problem (CONSULT) into a
source-grounded, print-ready HTML report that opens with a TL;DR and closes with the framework citation.
Agent-facing instructions: [SKILL.md](SKILL.md).

## Environment

| Item | Value |
|------|-------|
| Dependencies | Python 3.8+ standard library only |
| Spec | [environment.yml](environment.yml) (pins `python=3.11` for a reproducible interpreter; optional) |
| Persistent env | Not needed: no non-stdlib dependencies, so there is no `scripts/ensure_env.sh` |
| Tests | `pytest` (any environment that has it) |

## Install

Copy or symlink this folder into your agent's skills directory (for example
`.cursor/skills/bio-model-comparison/` or `.claude/skills/bio-model-comparison/`).

## Layout

```text
bio-model-comparison/
├── SKILL.md                          # agent instructions (BRIEF and CONSULT workflows)
├── scripts/
│   ├── render_comparison_html.py     # BRIEF JSON -> HTML
│   ├── render_consultation_html.py   # CONSULT JSON -> HTML (imports styling from the above)
│   └── record_run.py                 # run recorder (writes run_metadata.json on finalize)
├── references/                       # framework paraphrase, schemas, citations, reproducibility contract
├── examples/                         # synthetic example JSONs (fictitious models), evaluation prompts
├── tests/test_renderers.py
└── assets/CAB-aiSkills_bio-model-comparison.svg
```

## Usage

```bash
python3 scripts/render_comparison_html.py --input examples/briefing.example.json --checkOnly
python3 scripts/render_comparison_html.py --input briefing.json \
  --output agentResults/bio-model-comparison-RUNID/outputs/report.html \
  --outputDir agentResults/bio-model-comparison-RUNID
python3 scripts/render_consultation_html.py --input consultation.json \
  --output agentResults/bio-model-comparison-RUNID/outputs/report.html \
  --outputDir agentResults/bio-model-comparison-RUNID
```

In agent runs, wrap these calls in `scripts/record_run.py exec` (see
[references/runtime-reproducibility.md](references/runtime-reproducibility.md)); `finalize` writes
`run_metadata.json`. Every report shows the framework citation under the title, the verbatim Source box
and an attribution footer ("Framework: Cai T, et al. AI for Biologists … arXiv:2611.17015").

## Testing

```bash
cd bio-model-comparison
python -m pytest tests -q
```

The tests render both synthetic examples, check TL;DR-first and Source/footer-last ordering, check that
the framework citation and the "does not claim the framework" statement appear in both report types,
check validation errors and HTML escaping, and check that the CLI writes `logs/<script>.log`.

## Citation

Cite the framework paper for the method and the skill separately for the workflow:

> Models were compared using the Knowledge Boundary framework of Cai et al. (AI for Biologists: The
> Knowledge Boundaries of Foundation Models in the Age of Agentic Systems, arXiv:2611.17015, 2026), with
> reports produced by the CAB-aiSkills `bio-model-comparison` skill (packaging: Wojciech Rosikiewicz).

Full details and BibTeX: [references/citations.md](references/citations.md).

## License

Skill packaging and scripts: [CC BY-NC-SA 4.0](../LICENSE.txt). The framework paper is the intellectual
work of its authors; consult arXiv:2611.17015 for its own license.

## Changelog

See [CHANGELOG.md](CHANGELOG.md). Maintainer: Wojciech Rosikiewicz.
