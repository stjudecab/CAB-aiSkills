<p align="center">
  <img src="assets/CAB-aiSkills_peak-qc-evaluation.svg" alt="peak-qc-evaluation skill badge" width="520" />
</p>

# peak-qc-evaluation: evidence-graded QC of peak-based epigenomic data

Agent Skill that evaluates sample quality and replicate reproducibility of ChIP-seq, CUT&RUN, CUT&Tag and ATAC-seq
results from **any peak-calling pipeline**. Each sample gets a deterministic verdict (GOOD, ACCEPTABLE, CAUTION, POOR,
INCONCLUSIVE) from graded rules (ENCODE standards, method papers, vendor and CAB lab practice). Replicates are compared
by binned bigWig correlation, PCA, outlier rules and peak overlap, with optional ChIP-R sets and a chromatin-state
context check. The result is an interactive HTML dashboard. Nothing is sent to an external service.

Inputs: a sample manifest (most reliable), any metrics table (column synonyms, MultiQC general statistics accepted)
with peak and bigWig directories, an nf-core-like tree with one MultiQC table, or the auto-detected CAB standard-report
and PeakQC layouts. Missing metrics are reported as not evaluated, never passed. Agent instructions are in
[SKILL.md](SKILL.md); the input contract is in [references/input-layouts.md](references/input-layouts.md).

## Persistent environment

The scripts need numpy, pandas, scipy, matplotlib, pyBigWig and adjustText (pinned in `environment.yml`). pyBigWig
comes from bioconda, so the skill uses a persistent conda prefix, created once and reused:

| Item | Path |
|---|---|
| Cache root | `~/.cache/cursor-skills/peak-qc-evaluation/` |
| Environment prefix | `~/.cache/cursor-skills/peak-qc-evaluation/conda-env/` |
| Spec hash (rebuild trigger) | `~/.cache/cursor-skills/peak-qc-evaluation/environment.yml.sha256` |

```bash
bash scripts/ensure_env.sh                  # create if missing; no-op when ready (micromamba > mamba > conda)
bash scripts/ensure_env.sh --force-rebuild  # clean rebuild
python3 scripts/pqc_run.py --help           # any pqc_*.py re-executes itself in the cached env
```

Set `PEAK_QC_EVALUATION_SKIP_ENV_BOOTSTRAP=1` to use the current interpreter instead (it must have the packages).

## Install

Copy or symlink this folder so that the agent client finds a directory named `peak-qc-evaluation` with `SKILL.md`, for
example `.cursor/skills/peak-qc-evaluation/` or `.claude/skills/peak-qc-evaluation/`. For ChIP-R reproducible peaks,
also install the sibling `reproducible-peaks` skill (optional; without it the report says NOT RUN). When QC signals
point to a sample swap or contamination (a control with enrichment, a replicate outlier with normal library metrics),
SKILL.md hands off to a sample-swap evaluation (`sample-swap-evaluation-std`, when installed).

## Layout

| Path | Content |
|---|---|
| `SKILL.md` | agent instructions |
| `scripts/pqc_run.py` | recorded end-to-end run (recommended entry point) |
| `scripts/pqc_evaluate.py` | driver: ingest, assessment, replicates, context, report |
| `scripts/pqc_inputs.py` | layout detection, manifest validation, synonyms, discovery, `--scanDir` |
| `scripts/pqc_assess.py`, `pqc_replicates.py`, `pqc_peaks.py`, `pqc_context.py`, `pqc_chipr.py` | rules, replicate analysis, peak arithmetic, chromatin context, ChIP-R handoff |
| `scripts/pqc_report.py`, `pqc_dashboard.py`, `pqc_plots.py` | report, dashboard data, figures |
| `scripts/qc_dashboard_core.py`, `assets/dashboard_core.*`, `assets/core_manifest.json` | shared dashboard core 1.1.0 (master copy, hash-checked; includes the report search) |
| `scripts/record_run.py` | run recorder (request, commands, versions, `run_metadata.json`) |
| `scripts/ensure_env.sh`, `skill_env.py`, `run_with_skill_env.sh` | persistent environment |
| `assets/thresholds.json`, `targets.json`, `known*PeakTargets.txt` | rule table with evidence grades, target knowledge, peak-mode lists |
| `references/` | standards, input layouts, interpretation, replicate method, outputs, runtime contract, citations |
| `examples/` | manifest, sample sheet, expectations, run-summary template, evaluation prompts (synthetic) |
| `tests/` | unit and integration tests, synthetic fixtures (`tests/fixtures/make_fixtures.py` regenerates them) |

## Usage example

```bash
SKILL_DIR=/path/to/peak-qc-evaluation
# nf-core/chipseq-like output with a manifest (paths relative to the manifest)
python3 "$SKILL_DIR/scripts/pqc_run.py" \
  --manifest /data/chip/manifest.tsv --resultsDir /data/chip/results \
  --outputRoot /data/chip/qc_runs --request "Evaluate the QC of my CTCF ChIP-seq" \
  --genome hg38 --threads 4
# -> /data/chip/qc_runs/peak-qc-evaluation-<runId>/QC_results/QC_report.html

# unknown layout: draft a manifest first
python3 "$SKILL_DIR/scripts/pqc_inputs.py" --scanDir /data/other_pipeline --outDir /tmp/scan
```

Example prompt for an agent: *"Evaluate the QC of the nf-core/cutandrun results in /data/cr/results and tell me which
replicates I should drop."*

## Report search

The report header has a search box (shared dashboard core 1.1.0), like the search of a Sphinx documentation site.
Type a sample name, a rule or metric name, a flowcell ID or any other word (two characters or more; press `/` to jump
to the box): a panel lists every page and section that contains it, each with a snippet, for example
`Samples › Sample table` or `Sample evidence: <sample> › Rule scorecard`. Click a result (or choose it with the arrow
keys and Enter) to open that page at the section: the right tab is opened, a paged table turns to the matching row,
a collapsed note opens, every match on the page is highlighted and the first one is scrolled into view. Enter without
a chosen result opens a results page (`#search/<words>`) that groups all results by page; the browser Back button
returns to it. Several words must all occur in one section; matching ignores case.

How it works: on first use the report draws every page once off-screen (all built-in pages, the skill's own pages and
one page per sample, with tables unpaged and all tabs drawn) and keeps its text by section (page text, each card,
each tab pane). Charts (SVG), buttons and drop-down lists are not indexed. Indexing 150 samples takes well under a
second in a desktop browser and runs in small slices, so the page stays responsive. Everything happens in the
browser; the report stays one offline file.

For domain modules (`assets/dashboard_<skill>.js`): pages registered through `QCX.pages`, `QCX.libraryTabs`,
`QCX.sampleBanners` and `QCX.sampleExtras` are indexed without changes. `QCX.indexing` is true while a page is drawn
off-screen; a page that scrolls or measures the shown page from its render function should skip that then. Page
render functions now also receive the second part of the hash: `render(root, arg)` for `#page/arg`.

## Testing

```bash
PEAK_QC_EVALUATION_SKIP_ENV_BOOTSTRAP=1 python -m pytest tests -q   # with an interpreter that has the packages
# or inside the cached env:
bash scripts/run_with_skill_env.sh python -m pytest tests -q
```

99 tests (about 1-2 minutes): CAB layouts, manifest validation, MultiQC mapping, unit conversion, missing-metric
handling, rules, replicate statistics, report and the dashboard core hashes. Fixtures are synthetic.

## Citation

If you use this skill, cite the skill and the standards and tools that your run relied on (full list in
[references/citations.md](references/citations.md)):

- Rosikiewicz W. *peak-qc-evaluation* (CAB-aiSkills), St. Jude Children's Research Hospital, 2026.
- ENCODE Project data standards (ChIP-seq, ATAC-seq) and Landt SG et al. ChIP-seq guidelines and practices of the
  ENCODE and modENCODE consortia. *Genome Res.* 2012;22:1813-1831.
- Kharchenko PV et al. *Nat Biotechnol.* 2008;26:1351-1359 (NSC/RSC).
- Newell R et al. ChIP-R. *Genomics.* 2021;113:1855-1866, when reproducible peaks were produced.
- Ernst J, Kellis M. ChromHMM. *Nat Methods.* 2012, and Roadmap Epigenomics Consortium. *Nature.* 2015, when the context
  stage ran.

## License

[CC BY-NC-SA 4.0](../LICENSE.txt)

## Changelog

See [CHANGELOG.md](CHANGELOG.md).
