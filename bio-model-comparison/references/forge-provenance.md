# Forge Provenance

This reference records why the workflow was proposed when the skill was generated with
`skill-forge`. It is not proof that every documented scenario has been observed.

## Method source

All framework content (design elements, language lens, boundary layers, briefing parts, ladder,
boundary questions, starting map, report style and the verbatim Source box) comes from two guides
derived from Cai T, et al. *AI for Biologists: The Knowledge Boundaries of Foundation Models in the Age
of Agentic Systems*, arXiv:2611.17015 (2026). The guides are not shipped; the reference files
paraphrase them and [citations.md](citations.md) gives the full citation. The skill author packaged the
workflow and wrote the renderers; he does not claim the framework.

## Decision (0.1.0)

- Operation: `create`; coverage decision: `novel`.
- License/copy decision: the bundled renderers are original work for this skill; the guides are
  paraphrased, with the Source section reproduced verbatim as the guides require.

## Evidence (summarized)

- **Briefing guide** (documented, high confidence): workflow, framework, briefing parts A-G, peer sheet
  and glossary; report format (A4, Georgia/Helvetica, magenta #A3266F, ink #13222A, pink Source box) and
  the mandatory verbatim closing Source section; a worked comparison example that calibrates tone.
- **Consultation guide** (documented, high confidence; added in 0.2.0): intake, triage, ladder with
  tiers, evidence-based starting map, candidate cards, boundary questions, custom-build path, 12-section
  engineer brief, closing Source section.
- **User request** (user confirmed): a model-comparison skill whose report may be HTML and must start
  with a short TL;DR; tested on RNA-FM vs scGPT vs Geneformer (BRIEF) and on "study and understand
  chromatin accessibility in different conditions" (CONSULT).

## Assumptions

- HTML replaces the guides' PDF output at the user's request; the HTML is print-ready (A4 `@page`).
- The agent has web access to read papers; otherwise the user pastes text.

## Proposed steps awaiting approval

None.

## Related skills

- Literature search and generic review writing are complementary (handoff compatible); they do not
  cover the knowledge-boundary analysis, multi-model comparison or the HTML report.
