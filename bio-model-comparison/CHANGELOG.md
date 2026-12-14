# Changelog

## 0.3.0 - 2026-12-14

- Ported to CAB-aiSkills (renamed from `bio-model-comparison-std`).
- Framework attribution made prominent: README opens with the full citation of Cai T, Kleist A, Patel J,
  Malinverni D, Taylor AK, Sharan M, Umeton R, Babu MM, arXiv:2611.17015 (2026); SKILL.md has a framework
  credit box and an Attribution section; new `references/citations.md` names the paper as the primary
  Layer 3 method citation (with BibTeX) and states that the skill author does not claim the framework.
- Both HTML reports now show a framework credit line under the title and an attribution footer after the
  Source box ("Framework: Cai T, et al. AI for Biologists ... arXiv:2611.17015"; skill packaging credit).
- Renderers: copyright headers, docstrings, Python `logging`, new `--outputDir` flag writing
  `<outputDir>/logs/<script>.log`; output parent directories are created.
- Added synthetic examples (`examples/briefing.example.json`, `examples/consultation.example.json`,
  fictitious models) and `tests/test_renderers.py` (7 tests, including the attribution checks).
- Time-sensitive lists (peer sheet, calibration notes, starting map, agent platforms) carry
  `last_reviewed: 2026-12-14`; the consultation report prints the platform-list review date.
- Removed private-environment notes, skill-forge evidence tags and guide file names; frontmatter gains
  `license`, `metadata.author` and `last_reviewed`; `run_metadata.json` listed in the reproducibility contract.

## 0.2.0 - 2026-11-18

- Added CONSULT mode from "From Biological Problem to Model Brief": problem restatement, Rung 0 baseline plus tiered candidate ladder, candidate cards, boundary questions, custom-build path, engineer brief, papers table.
- Added `scripts/render_consultation_html.py`, `references/consultation-guide.md`, `references/consultation-schema.md`.
- Test case: "study and understand chromatin accessibility in different conditions" (report starts with a TL;DR).

## 2026-11-18

- Added `bio-model-comparison-std` (private collection) from evidence-linked SkillSpec version `0.1.0` (`STD`, decision `novel`).
- Added a machine-readable runtime environment contract.
- Added mandatory request, exact-command, parameter, skill/version, manifest, and JSON/Markdown summary recording for every run.
- Recorded generated workflow evidence and review requirements.
