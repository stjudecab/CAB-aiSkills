# Changelog

## 2026-12-14 — 0.3.0

- Ported to CAB-aiSkills from the private skill collection (the skill keeps its
  name `skill-forge`). skill-forge was originally developed as a team project
  at the KIDS26 biohackathon and adapted for CAB-aiSkills by Wojciech
  Rosikiewicz; added an Origin section (README, SKILL.md Attribution,
  `references/citations.md`) with a placeholder for the hackathon team list.
- Made the CBD (codebase-dependent) mode generic: the default config directory
  is now `skill-codebases/` (for example
  `.agents/skill-codebases/codebase-dependent-skill.config`) and the
  environment overrides are `SKILL_FORGE_CBD_CONFIG` and `SKILL_FORGE_AGENT`.
  CLI subcommands and flags of `manage_cbd_config.py` are unchanged. Migration:
  pass an existing config elsewhere with `--config` or `SKILL_FORGE_CBD_CONFIG`.
- `validate_skill_package.py` now checks that a CBD `SKILL.md` documents its
  `scripts/cbd_config.py` contract, rejects any embedded
  `codebase-dependent-skill.config` in STD packages, and uses a generic
  machine-specific path pattern.
- Added `validate_skill_package.py --allowCollectionLinks` (new flag) so a
  package inside a skill collection may link to existing collection files such
  as `../LICENSE.txt`; default behavior is unchanged.
- Updated the bundled `assets/record_run.py` to the CAB-aiSkills shared
  recorder, which also writes `run_metadata.json` on `finalize`;
  `run_metadata.json` is now a required run artifact in generated
  `skill-package.json`, templates, and validation.
- `forge_skill.py` writes `run_metadata.json` in the CAB-aiSkills schema
  (exact command plus a redacted form, inputs, tool versions, outputs, logs,
  attribution) and logs to `logs/forge_skill.log` (was `logs/skill-forge.log`).
- SKILL.md: added `license`, `metadata.author`, a Reproducibility section, an
  Attribution section, and separated the pre-render working directory from the
  empty render run directory. README rewritten as a maintenance README; added
  `references/citations.md`; removed private design-basis references.
- Added copyright/origin headers to the helper scripts and a CBD render test.

## 2026-09-18 — 0.2.0

- Made machine-readable runtime environments mandatory for generated skills;
  `compatibility` prose alone is no longer accepted as dependency setup.
- Added generated `skill-package.json`, Conda/Python/container/system
  environment artifacts, and clean-environment validation gates.
- Added the bundled `record_run.py` runtime recorder for exact command, cwd,
  exit status, failed/retried command, request, parameter, input/output,
  composed-skill, resolved-version, and action provenance.
- Required JSON and human-readable manifests (`run_manifest.json` and
  `run_manifest.md`), JSON/Markdown summaries, `commands.sh`, command logs, and
  an interactive findings handoff after every generated-skill run.
- Bumped the SkillSpec schema to 1.1 with `runtimeEnvironment`.

## 2026-09-17 — 0.1.0

- Added the initial evidence-driven `skill-forge` workflow.
- Added independent create/update and CBD/STD mode contracts.
- Added bounded source inventory, static code-reference inspection,
  deterministic SkillSpec rendering, CBD config management, and package
  validation helpers.
- Added human approval gates for inferred missing commands, custom-code
  copying, mode migration, codebase changes, installation, and publication.
- Added sanitized evaluations derived from incomplete bioinformatics workflow
  records.
