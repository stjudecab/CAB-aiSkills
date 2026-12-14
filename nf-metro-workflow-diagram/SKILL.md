---
name: nf-metro-workflow-diagram
description: "Turn a pipeline (Nextflow main.nf and modules, a DAG, or a stage description) into a clean, slide-ready metro-style workflow map with nf-metro: write a validated JSON diagram spec, derive grid entry/exit hints, sweep section placements to avoid routing failures, render light-mode SVG/PNG/HTML, verify connectivity and warnings, and deliver a redraw kit so the map can be regenerated after the pipeline changes. Use when asked to draw, visualize or fix a pipeline or workflow diagram, an nf-metro map, or a compact one-page pipeline schematic."
license: CC-BY-NC-SA-4.0
compatibility: "Requires Python >=3.11 on the host to build the persistent venv at ~/.cache/cursor-skills/nf-metro-workflow-diagram/venv/ from requirements.txt (nf-metro==2.1.0, MIT, from PyPI; network for the first build). Bundled helpers are stdlib-only. Nextflow with Java 17+ is optional and only used to preview a pipeline DAG."
metadata:
  author: Wojciech Rosikiewicz <rosikiewicz@gmail.com>
  version: "0.4.0"
  status: draft
  generated_by: skill-forge
  last_reviewed: "2026-12-14"
allowed-tools: shell python
---

# nf-metro Workflow Diagram

## Purpose

Give a repeatable way to produce readable [nf-metro](https://github.com/seqeralabs/nf-metro) workflow maps
for new pipelines, including recovery when nf-metro's automatic layout aborts, spirals or leaves sections
disconnected, and leave a redraw kit so the map can be regenerated later.

## When to Use

- Create a workflow visualization of this Nextflow pipeline with nf-metro.
- My nf-metro map aborts, has spirals, or lost the connections between sections.
- Make the pipeline diagram compact enough for one slide or a web page.

## When Not to Use

- Run, debug or modify the pipeline itself.
- Plot data results such as heatmaps, genome tracks or volcano plots (see `volcano-grid-plot`,
  `kde-correlation-scatter`, `tornado-plots`).
- Draw a generic flowchart that has no pipeline stages.

## Required Inputs

- **`pipeline_source`**: Nextflow entry workflow and modules, a DAG file, or a written description of the stages.
- **`output_dir`**: run directory for the spec, map source, renders, layout ranking and redraw kit
  (default `agentResults/nf-metro-workflow-diagram-<runId>/`).

## Optional Inputs

- **`line_definitions`**: which parallel branches or configurations should be separate coloured lines;
  default: the pipeline's optional branches.
- **`pipeline_name`**: name used for the map title and redraw-kit file prefix (default: spec `title`).

## Persistent runtime environment (CRITICAL)

- Backend: `python -m venv` (nf-metro is pure Python). Cache: `~/.cache/cursor-skills/nf-metro-workflow-diagram/venv/`.
- Create or reuse once: `bash scripts/ensure_env.sh` (picks `$NFM_PYTHON`, then `python3.14`…`python3.11`, then
  `python3` only if it is >= 3.11). Rebuild: `bash scripts/ensure_env.sh --force-rebuild` or
  `rm -rf ~/.cache/cursor-skills/nf-metro-workflow-diagram`. A changed `requirements.txt` triggers a rebuild.
- Run skill scripts as `bash scripts/run_with_skill_env.sh scripts/<tool>.py ...` (puts `nf-metro` on `PATH`).
  `nfm_render.py` and `nfm_sweep.py` also self-bootstrap through `scripts/skill_env.py` when started with any
  Python >= 3.7; skip with `NF_METRO_WORKFLOW_DIAGRAM_SKIP_ENV_BOOTSTRAP=1`.
- Record the resolved interpreter and `pip freeze --all` as the environment snapshot.

## Reproducibility and documentation (CRITICAL)

Every run goes through the bundled recorder `scripts/record_run.py` (stdlib-only, any Python 3):

1. save the verbatim request to a file; `record_run.py init` creates the run directory with
   `agent_request.txt` and `agent_workflow.md` (add stage-grouping decisions and the chosen layout there);
2. execute every command, including environment setup and failed attempts, through `record_run.py exec`;
   each command's stdout/stderr go to `logs/<NNN>-<stepId>.stdout.log` / `.stderr.log` (the script logs);
3. record the environment snapshot (`pip freeze --all`) and the nf-metro version (`record-version --kind package`);
4. `record_run.py finalize` with a filled copy of `examples/run-summary.template.json`, then `record_run.py validate`;
5. read `run_summary.md` and report it.

A complete run directory contains `agent_request.txt`, `agent_workflow.md`, `commands.sh`,
`logs/commands.log`, `logs/commands.jsonl`, `logs/parameters.jsonl`, per-step `logs/*.stdout.log`,
`run_manifest.json`, `run_manifest.md`, `run_summary.json`, `run_summary.md` and **`run_metadata.json`**
(written by `finalize`; the recorder is the only writer). Exact commands and the summary schema:
[references/runtime-reproducibility.md](references/runtime-reproducibility.md).

## Quick start (worked example)

Run each command through `record_run.py exec` (shown bare here for readability; `W` is the env wrapper):

```bash
W="bash scripts/run_with_skill_env.sh"
$W scripts/nfm_build.py assets/example-diffpeak-spec.json --check
$W scripts/nfm_build.py assets/example-diffpeak-spec.json <OUT>/map.mmd --placement assets/example-diffpeak-placement.json
$W scripts/nfm_render.py <OUT>/map.mmd <OUT>/map --formats svg png html --mode light
$W python -m unittest discover -s scripts -p "test_*.py"
# optional: search layouts for the second example and look at the previews
$W scripts/nfm_sweep.py assets/example-peakqc-spec.json --outDir <OUT>/sweep --cols 4 --rows 3 --samples 600 --workers <N> --previewTop 3
# deliver a redraw kit next to the results (spec, placement, scripts, redraw.sh)
$W scripts/make_redraw_kit.py --spec assets/example-peakqc-spec.json --placement assets/example-peakqc-placement.json --outDir <OUT>
```

The two bundled examples are anonymised maps of a differential-peak pipeline (nine sections, five lines)
and a peak-calling QC pipeline (three parallel analyses in one rails section). For a new pipeline, copy
`assets/example-diffpeak-spec.json`, replace the lines, sections and edges as described in
[references/diagram-spec-format.md](references/diagram-spec-format.md) and
[references/pipeline-to-stages-guide.md](references/pipeline-to-stages-guide.md), then follow workflow
steps 4-11. Look at every rendered PNG before reporting; warning counts do not catch every defect.

## Workflow

1. **Group the pipeline into 5-10 stages.** Read the entry workflow and modules (or the user's description),
   group processes into stages, and identify parallel branches that should be lines and where they join.
   A flat DAG is unreadable; stage grouping and short labels are the largest readability levers.
2. **Optional DAG preview.** Dump the Nextflow DAG from a scratch directory, never from inside the pipeline
   repository: `nextflow run <PIPELINE>/main.nf -preview -with-dag <SCRATCH>/dag.mmd -work-dir <SCRATCH>/work <required parameters>`.
   Use it only to check dependencies; the raw conversion is not the final map.
3. **Write the JSON diagram spec**: lines, sections with 1-2 word labels, per-line edges, shared anchor stations
   for forks, cross-section edges for every stage hand-off. Put parallel analyses that start from one stage
   into ONE section with an anchor and one rail per analysis; keep a line only where it truly runs.
4. **Check the spec** for undeclared lines, duplicate stations, unsafe labels and disconnected island sections:
   `$W scripts/nfm_build.py <SPEC> --check`.
5. **Build and try automatic layout**: `$W scripts/nfm_build.py <SPEC> <OUT>/map.mmd && $W nf-metro validate <OUT>/map.mmd && $W scripts/nfm_render.py <OUT>/map.mmd <OUT>/map`.
   Keep it only if it renders with zero warnings (simple linear pipelines often need no pinning).
6. **Sweep placements** when automatic layout aborts, spirals or warns: pin only the first two or three trunk
   sections, print the outcome categories and render previews of the top candidates:
   `$W scripts/nfm_sweep.py <SPEC> --outDir <OUT>/sweep --cols 4 --rows 3 --samples 3000 --workers <N> --previewTop 4`.
7. **Read the outcome categories**: if most candidates abort or are visibly broken, restructure the spec (merge
   parallel analyses into one rails section, reduce lines, merge stations, shorten labels) and sweep again
   instead of widening the search.
8. **View the shortlist previews before choosing**: prefer trunk sections in flow order on one row and a loop
   back for the last section; reject layouts with sections in distant corners or long loops even if they have
   the fewest warnings; report the trade-off.
9. **Render the chosen placement** in light mode with scaled fonts:
   `$W scripts/nfm_build.py <SPEC> <OUT>/map.mmd --placement <OUT>/sweep/best/rank1.placement.json && $W scripts/nfm_render.py <OUT>/map.mmd <OUT>/map --formats svg png html --mode light`.
10. **Look at the final picture and fix problems**: unconnected sections, labels on lines, lines through
    unrelated stations, wide whitespace. Shorten labels or split sections so lines only meet where they join,
    then rebuild and re-render.
11. **Deliver a redraw kit** (diagram spec, chosen placement, helper scripts, pinned requirements,
    `redraw.sh`, README with the station-to-process table and the simplifications) unless the user declines:
    `$W scripts/make_redraw_kit.py --spec <SPEC> --placement <PLACEMENT> --outDir <OUT> --pipelineName <NAME> --readmeExtra <NOTES> --skillVersion 0.4.0`.
12. **If nf-metro cannot route the topology after simplification**, ask the user whether a hand-placed SVG is
    acceptable as a separate deliverable (not an nf-metro map, not bundled).
13. **Report** the files and redraw kit, the aspect ratio, remaining warnings with their categories, and every
    simplification (merged steps, shortened labels, shared anchors, optional or default-off branches drawn
    always) so readers know what the diagram hides.

## Resources

- [references/diagram-spec-format.md](references/diagram-spec-format.md): JSON spec fields, rules, placement file.
- [references/pipeline-to-stages-guide.md](references/pipeline-to-stages-guide.md): turning a pipeline into
  stages, lines, labels and anchors; what to disclose.
- [references/layout-playbook.md](references/layout-playbook.md): hint semantics, derived hints, sweep, ranking
  (and why to view previews), rendering for slides, dead ends.
- [references/troubleshooting.md](references/troubleshooting.md): messages, causes and fixes.
- [references/redraw-kit.md](references/redraw-kit.md): the redraw kit delivered next to every map.
- [references/runtime-reproducibility.md](references/runtime-reproducibility.md): recorder commands and summary schema.
- [references/forge-provenance.md](references/forge-provenance.md): why the workflow looks like this (observed lessons).
- [references/citations.md](references/citations.md): nf-metro and Nextflow citations.

## Scripts

All take `--help`; all are stdlib-only and write only under the paths given.

- `scripts/nfm_build.py`: validate a spec (`--check`) or build a hinted `.mmd`, optionally with `--placement`.
- `scripts/nfm_render.py`: render `.mmd` to SVG/PNG/HTML via nf-metro; writes `<prefix>.render.json`; exit 1 if a
  format is missing or flagged broken.
- `scripts/nfm_sweep.py`: sample grid placements, render, rank; writes `<outDir>/ranking.md`, `best/rank*.placement.json`, previews.
- `scripts/make_redraw_kit.py`: write `<outDir>/redraw_kit/`; refuses to overwrite without `--overwrite`.
- `scripts/test_nfm_build.py`: unit tests (22; nf-metro integration tests skip when nf-metro is absent).
- `scripts/record_run.py`: run recorder (init / exec / record-* / finalize / validate).
- `scripts/ensure_env.sh`, `scripts/skill_env.py`, `scripts/run_with_skill_env.sh`: persistent venv helpers.

## Output Format

- `diagram-spec.json` (validated), `map.mmd` (nf-metro source for the chosen layout).
- `map.svg`, `map.png` (light mode) and `map.html` (interactive) when requested.
- `map.render.json`: per-format exit status, guard-warning counts, broken flag, aspect ratio; `sweep/ranking.md`
  when a sweep ran.
- `redraw_kit/` and the recorder files listed under Reproducibility.

## Quality Checks

- `nfm_build.py --check` reports no errors, including no island sections; `nf-metro validate` succeeds.
- `nfm_render.py` exits 0 with no format flagged broken, and every remaining warning is reported.
- Every section is visibly connected and no label or line crosses an unrelated station (look at the PNG).
- The top sweep candidates were viewed as images before a layout was chosen.
- A redraw kit is delivered unless declined, and its `redraw.sh` renders the map without edits.
- `record_run.py validate` passes: `run_metadata.json`, `run_manifest.json`, `logs/commands.log`, per-step logs,
  `agent_request.txt` and `agent_workflow.md` exist.

## Failure and Escalation

- **Host Python older than 3.11 or nf-metro missing** (typical: default `python3` is 3.6 or 3.8, giving
  `SyntaxError` or a `capture_output` `TypeError`): install python3.11+ or set `NFM_PYTHON=/path/to/python3.11`,
  then `bash scripts/ensure_env.sh --force-rebuild`; do not continue with an older interpreter.
- **pip install fails (no network / proxy)**: build the venv once on a machine with network; the cache is reused.
- **Automatic layout aborts or draws spirals**: pin sections to a grid and run `nfm_sweep.py`; if no candidate is
  usable, merge stations, reduce lines or fan-outs, and retry.
- **Spec check reports an island section**: add the missing cross-section edges; do not render until the check passes.
- **Every sweep candidate is flagged visibly broken, or only poor layouts remain**: read the outcome categories;
  restructure the spec (one rails section for parallel analyses, fewer lines, merged stations), widen the grid by
  a column or row, pin fewer trunk sections; report any simplification.
- **Nextflow preview needs required parameters or Java 17+** (`Cannot find Java or it's a wrong version`): use a
  minimal valid config from the pipeline's own generator, a Java 17+ runtime (`PATH` and `JAVA_HOME`), run from a
  scratch directory, and skip the preview if unavailable.
- **The recorder rejects a version record or a summary input**: capture the version with
  `bash -c 'tool --version > "$1"'` and declare every input with `--consumes` on the command that read it.
- **Redraw-kit creation reports an invalid spec, a placement lacking sections, or an existing kit**: fix the spec
  or placement (`nfm_build.py --check` names the problem); pass `--overwrite` only to replace the user's own kit.

## Attribution

- **Skill package (Layer 1)**: CAB-aiSkills `nf-metro-workflow-diagram`, Wojciech Rosikiewicz.
- **Bundled scripts (Layer 2)**: `nfm_build.py`, `nfm_render.py`, `nfm_sweep.py`, `make_redraw_kit.py` and helpers,
  Copyright Wojciech Rosikiewicz && St Jude (CC BY-NC-SA 4.0).
- **Methods (Layer 3)**: maps are drawn by **nf-metro** (Jonathan Manning, Seqera; MIT;
  <https://github.com/seqeralabs/nf-metro>); optional DAG preview by **Nextflow** (Di Tommaso et al. 2017).
  Full references in [references/citations.md](references/citations.md).
