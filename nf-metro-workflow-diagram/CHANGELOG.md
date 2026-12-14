# Changelog

## 0.4.0 — 2026-12-14

- `skill_env.py` detects the active venv by `sys.prefix` and re-executes the unresolved venv interpreter; comparing resolved interpreter paths matched the host Python (a venv's `bin/python` is a symlink to it) and skipped activating the venv.
- Ported to CAB-aiSkills (renamed from `nf-metro-workflow-diagram-std`).
- Persistent venv per CAB-aiSkills policy: `scripts/ensure_env.sh` (Python >= 3.11 selection, `NFM_PYTHON`
  override, spec-hash rebuild, `--force-rebuild`), `scripts/skill_env.py`, `scripts/run_with_skill_env.sh`;
  cache `~/.cache/cursor-skills/nf-metro-workflow-diagram/venv/`. `nfm_render.py` and `nfm_sweep.py`
  self-bootstrap when run from the skill folder (no-op inside redraw kits).
- Anonymised the two worked examples: renamed `assets/diffpeak-*` / `assets/peakqc-*` to
  `assets/example-diffpeak-*` / `assets/example-peakqc-*`, replaced the internal pipeline names in the titles
  and three internal station labels; regenerated the expected `.mmd` maps (render unchanged: 0 warnings,
  aspect 3.17 for the first example).
- Reproducibility section now lists `run_metadata.json` (written by `record_run.py finalize`) and the per-step
  script logs; added a contents list to `references/runtime-reproducibility.md`.
- Added `references/citations.md` (nf-metro by Jonathan Manning / Seqera Labs, MIT; Nextflow), README Citation
  and SKILL.md Attribution sections; copyright headers on bundled scripts.
- Removed private skill references and evidence tags from SKILL.md, the duplicate evaluation-prompt file, and
  internal wording from `references/forge-provenance.md`.
- Frontmatter: `license`, `metadata.author`, version 0.4.0.

## 0.3.0 — 2026-10-28

- Updated `nf-metro-workflow-diagram-std` from evidence-linked SkillSpec version `0.3.0` (`STD`, decision `novel`).
- Added `scripts/make_redraw_kit.py` and a workflow step: deliver a redraw kit (diagram spec, placement, helper scripts, pinned requirements, `redraw.sh`) next to every map so the same pipeline can be redrawn later without the skill; reference `references/redraw-kit.md`.
- Recorded the review decisions: stages are grouped by hand, no fallback-SVG script, detour-length score deferred (untested); four unit tests added (22 in total).
- Added a machine-readable runtime environment contract.
- Added mandatory request, exact-command, parameter, skill/version, manifest, and JSON/Markdown summary recording for every run.
- Recorded generated workflow evidence and review requirements.

## 0.2.0 — 2026-10-28

- Updated `nf-metro-workflow-diagram-std` from evidence-linked SkillSpec version `0.2.0` (`STD`, decision `novel`).
- Lessons from a second pipeline (peak-calling QC): put parallel analyses that start from one stage into ONE rails section; view sweep previews before choosing (warning counts can rank poor layouts first); pin only the first trunk sections.
- `nfm_build.py`: placements with a same-row edge against the flow are invalid in `lr` mode, so the sweep skips them before rendering.
- `nfm_sweep.py`: prints skipped-placement counts and outcome categories, lists cells in `ranking.md`, and renders preview PNGs with `--previewTop`.
- Added a second worked example (now `assets/example-peakqc-*`), troubleshooting rows (convergence errors, unroutable placements, recorder pitfalls) and five unit tests (18 in total).
- Added a machine-readable runtime environment contract.
- Added mandatory request, exact-command, parameter, skill/version, manifest, and JSON/Markdown summary recording for every run.
- Recorded generated workflow evidence and review requirements.

## 0.1.0 — 2026-10-28

- Added `nf-metro-workflow-diagram-std` from evidence-linked SkillSpec version `0.1.0` (`STD`, decision `novel`).
- Added a machine-readable runtime environment contract.
- Added mandatory request, exact-command, parameter, skill/version, manifest, and JSON/Markdown summary recording for every run.
- Recorded generated workflow evidence and review requirements.
