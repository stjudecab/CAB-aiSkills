---
name: bio-model-comparison
description: "Compare computational biology models (foundation models, task-specific predictors, or LLM-plus-biology systems) through the Knowledge Boundary framework of Cai et al. 2026 (arXiv:2611.17015) and write a self-contained HTML report that opens with a short TL;DR. Two modes: BRIEF (compare named models such as RNA-FM vs scGPT vs Geneformer, or ask where a model's knowledge stops) and CONSULT (start from a biological problem or dataset, rank candidate models and a simple baseline on a trust ladder, say where to start testing, and write a brief for an AI engineer). Use when the user asks to compare, contrast, brief, choose between, or find/recommend models for a problem such as studying chromatin accessibility across conditions."
license: CC-BY-NC-SA-4.0
compatibility: "Requires Python 3.8+ (standard library only; environment.yml pins python 3.11 for a reproducible interpreter) and local filesystem access. Web access is needed by the agent to read model papers; the renderers themselves need no network. No persistent skill environment is required because there are no non-stdlib dependencies."
metadata:
  author: Wojciech Rosikiewicz <rosikiewicz@gmail.com>
  version: "0.3.0"
  status: validated
  last_reviewed: "2026-12-14"
  generated_by: skill-forge
  framework: "Cai T, et al. AI for Biologists: The Knowledge Boundaries of Foundation Models in the Age of Agentic Systems. arXiv:2611.17015 (2026)"
allowed-tools: shell python
---

# Biological AI Model Comparison

> **Framework credit.** This skill applies the **Knowledge Boundary framework** of
> Tian Cai, Andrew Kleist, Jaimin Patel, Duccio Malinverni, Alexander K. Taylor, Malvika Sharan,
> Renato Umeton and M. Madan Babu, *AI for Biologists: The Knowledge Boundaries of Foundation Models
> in the Age of Agentic Systems*, arXiv:2611.17015 (2026), <https://arxiv.org/abs/2611.17015>.
> The skill author packaged the workflow and scripts only and does not claim the framework.

## Purpose

Produce an honest, plain-language, source-grounded comparison of biological AI models that shows what
each can be trusted for and where that trust runs out, using the framework's five design elements,
language lens and four layers of a knowledge boundary.

## When to use

- Compare RNA-FM vs scGPT vs Geneformer.
- Brief me on this model paper using the knowledge-boundary framework.
- Which of these single-cell foundation models should I trust for perturbation prediction?
- Where does this model's knowledge stop?
- Which models should I try for <biological problem / dataset>? (CONSULT mode)
- Study chromatin accessibility in different conditions: is there a ready-made model worth using? (CONSULT mode)

## When not to use

- Benchmark models by running them on the user's data.
- Train or fine-tune a model.
- Summarize a paper's abstract without comparing models or boundaries.
- Compare statistical methods or pipelines that are not computational biology models.

## Modes

- **BRIEF** (models named): per-model briefing plus side-by-side comparison. Renderer
  `scripts/render_comparison_html.py`, schema [references/briefing-schema.md](references/briefing-schema.md).
- **CONSULT** (problem or dataset named, no models, or "which model"): restate the problem, ladder of
  candidates led by a Rung 0 baseline, candidate cards, boundary questions, custom-build path, engineer
  brief, papers. Renderer `scripts/render_consultation_html.py`, schema
  [references/consultation-schema.md](references/consultation-schema.md), method
  [references/consultation-guide.md](references/consultation-guide.md).
- If the user names models *and* a problem, run CONSULT and make the named models the candidates (add the baseline).

## Required inputs

- **BRIEF `models`**: two or more model names, papers, preprint links or documentation (one model is
  allowed and yields a single briefing).
- **CONSULT `problem`**: the biological question in plain words; modality, species, assay, labels and
  constraints are inferred when absent and recorded as assumptions/missing (ask at most five questions,
  only if interactive and the answer would change the ranking).

## Optional inputs

- **`user_context`**: intended use or dataset (species, assay, task) to tailor the verdict.

## Runtime environment

- Standard-library Python only (3.8+). `environment.yml` pins `python=3.11` for users who want a
  reproducible interpreter; any `python3` 3.8+ works. There is no `ensure_env.sh` because the skill has no
  non-stdlib dependencies (AGENTS.md requires it only for skills with external dependencies).
- Record the interpreter version in the run (`record_run.py record-version` or the renderer log).

## Domain method (read before briefing)

Read [references/knowledge-boundary-framework.md](references/knowledge-boundary-framework.md) (style
rules, five design elements, language lens, four boundary layers, peer sheet, analogy bank; paraphrased
from guides derived from Cai et al. 2026) and [references/briefing-schema.md](references/briefing-schema.md).
Never state a model detail you did not read in a source during this run; write "not reported".
The report's first section is always the TL;DR (max six bullets plus one bottom line).

CONSULT mode also reads [references/consultation-guide.md](references/consultation-guide.md) and
[references/consultation-schema.md](references/consultation-schema.md). Rules: Rung 0 baseline always
first; short list (baseline + 2-5); rank by address match, independent evidence, baseline beating, task
type, distance from training data; never recommend by fame; never promise success; mark a card
"provisional" unless its paper was read in this run; no numbers from memory; search for independent
evaluations and say when none were found; do not design agent-platform workflows.

The peer sheet, calibration notes, starting map and platform list are a **time-sensitive literature
snapshot** (`last_reviewed` in each reference file). Search for newer models and independent evaluations
and say in the report when you could not.

## Workflow (BRIEF)

1. Create the run (`record_run.py init`), save the verbatim request as `agent_request.txt` and keep
   decisions in `agent_workflow.md` (see Reproducibility below).
2. Identify each model's kind (foundation model, task-specific, agentic system, hybrid) and its address:
   [input type] in -> [output type] out.
3. Read each model's primary paper or documentation (never brief from memory alone); if the source cannot
   be accessed, ask the user to paste methods, data and evaluation text. Search for independent evaluations
   (other labs, benchmark papers, simple-baseline comparisons) and for evaluations newer than the
   framework's 2026 literature snapshot.
4. Fill the briefing JSON per model: one-breath summary, address, language lens, five design elements with
   what each buys and costs, evidence (authors report vs independent evaluations vs framework inference),
   four boundary layers, verdict and six-line boundary statement. Write "not reported" for anything the
   sources omit.
5. Compare the models side by side on the five design elements, name the single most important innovation
   and limit of each, identify shared limits and state which model fits which job. Add 2-4 peers from the
   peer sheet only when they help calibrate.
6. Write a short TL;DR (at most six bullets and one bottom-line sentence).
7. Validate and render through the recorder:
   `python3 scripts/render_comparison_html.py --input <BRIEFING_JSON> --checkOnly`, then
   `python3 scripts/render_comparison_html.py --input <BRIEFING_JSON> --output <RUN_DIR>/outputs/report.html --outputDir <RUN_DIR>`.
8. Check the report (Quality checks) and offer next steps: a deeper dive into one design element, a
   side-by-side with another model, or a checklist for the user's own dataset.

## Workflow (CONSULT)

C1. Restate the problem: address (input -> output), describing vs intervening, assumptions, gaps.
C2. Pick candidates from the starting map in `consultation-guide.md`; if the problem is outside the
    review's coverage or no model fits, say so (Tier 4 / custom build). Add the Rung 0 baseline.
C3. Search for independent evaluations of each candidate and for newer work; read abstracts/methods where
    retrievable; mark unread papers provisional.
C4. Fill the consultation JSON (ladder, cards, priority questions, custom build, 12-section brief, papers).
    Write the TL;DR last, as the shortest honest answer.
C5. `python3 scripts/render_consultation_html.py --input <CONSULT_JSON> --checkOnly`, then with
    `--output <RUN_DIR>/outputs/report.html --outputDir <RUN_DIR>`.
C6. Quality-check the HTML: TL;DR first, Source box and attribution footer last, baseline first in the
    ladder, unread papers provisional, no hype or invented numbers.

The guides ask for a PDF; this skill emits print-ready A4 HTML (browser "Save as PDF") and says so.

## Scripts

| Script | Purpose | Key arguments | Output |
|---|---|---|---|
| `scripts/render_comparison_html.py` | Validate and render BRIEF JSON | `--input`, `--output`, `--checkOnly`, `--outputDir` | HTML report; `<outputDir>/logs/render_comparison_html.log` |
| `scripts/render_consultation_html.py` | Validate and render CONSULT JSON | `--input`, `--output`, `--checkOnly`, `--outputDir` | HTML report; `<outputDir>/logs/render_consultation_html.log` |
| `scripts/record_run.py` | Run recorder (request, commands, parameters, versions, manifest, `run_metadata.json`) | `init`, `exec`, `record-*`, `finalize`, `validate` | run directory records |

Exit status 0 on success, 2 on invalid JSON content. Both renderers escape all text (no HTML injection),
read only the input JSON and write only the report and log. Synthetic examples:
`examples/briefing.example.json`, `examples/consultation.example.json` (fictitious models; layout only).

## Outputs

- **`briefing_json`** / **`consultation_json`**: the structured document that is the single source for the report.
- **`report.html`**: self-contained print-ready HTML. Order: title, framework credit line, TL;DR, body,
  sources consulted, "not reported" warning, verbatim **Source** box, attribution footer
  ("Framework: Cai T, et al. … arXiv:2611.17015"; skill packaging credit; "does not claim the framework").

## Reproducibility and documentation (CRITICAL)

Run every command through `scripts/record_run.py` as described in
[references/runtime-reproducibility.md](references/runtime-reproducibility.md):

1. save the verbatim request and `record_run.py init` before the first command;
2. `record_run.py exec` for every shell command (renderer calls included, with `--outputDir <RUN_DIR>`);
3. `record-version` for the Python interpreter; `record-action` for paper reading and manual steps;
4. `finalize` from a structured summary (template `examples/run-summary.template.json`) and `validate`;
5. show the key findings, outputs, versions and run directory from `run_summary.md` in chat.

Each run directory contains `run_metadata.json` (CAB-aiSkills schema, written by `finalize`),
`agent_request.txt`, `agent_workflow.md`, `commands.sh`, `logs/commands.log`, `logs/commands.jsonl`,
`logs/parameters.jsonl`, `logs/render_*_html.log`, `run_manifest.json`, `run_manifest.md`,
`run_summary.json` and `run_summary.md`. Never write secrets into logs.

## Quality checks

- The report's first section after the title and framework credit is a TL;DR of at most six bullets plus a bottom line.
- Every model has all five design elements, or the field reads "not reported".
- Authors-report and independent-evaluation statements are in separate columns.
- The verbatim Source box and the attribution footer citing Cai et al. (2026), arXiv:2611.17015, are last.
- No model detail is stated without a source read in this run; time-sensitive lists were checked or flagged.
- `run_metadata.json`, `logs/commands.log` and `logs/render_*_html.log` exist; no ERROR lines in the renderer log.

## Attribution

Report separately:

1. **Method / framework** — Cai T, Kleist A, Patel J, Malinverni D, Taylor AK, Sharan M, Umeton R, Babu MM.
   *AI for Biologists: The Knowledge Boundaries of Foundation Models in the Age of Agentic Systems.*
   arXiv:2611.17015 (2026). <https://arxiv.org/abs/2611.17015> — primary citation in
   [references/citations.md](references/citations.md).
2. **Skill package** — CAB-aiSkills `bio-model-comparison` (Wojciech Rosikiewicz; AUTHORS.md /
   `metadata.author`): workflow, schemas, renderers and tests only.
3. **Model facts** — the model papers and independent evaluations read in the run (listed in the report).

Never present the framework, its design elements, boundary layers, ladder or boundary questions as the
skill author's work. Provenance of the package: [references/forge-provenance.md](references/forge-provenance.md).

## Failure and escalation

- **A model's paper cannot be accessed.** Ask the user to paste methods, data and evaluation text; do not brief from memory.
- **No independent evaluations are found.** Write "I did not find independent evaluations." Do not imply endorsement.
- **A model fits no framework category.** Place it as best as possible and state what does not fit.
- **`ERROR: ladder[0].tier must be 'Rung 0'`** (or other validation errors, exit 2): fix the JSON; do not edit the renderer to pass.
- **`SyntaxError` / f-string errors on start**: the interpreter is older than 3.8; use `python3.8+` (for example `environment.yml`).
- **Missing bundled helper**: stop and repair the package; do not fetch scripts from elsewhere.
