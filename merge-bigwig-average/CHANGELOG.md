# Changelog

## 2026-12-14 — 0.2.0

- Ported to CAB-aiSkills (renamed from `merge-bigwig-average-std`); license CC BY-NC-SA 4.0, `metadata.author` added.
- New entry point `scripts/merge_bigwig_average.py`: validates inputs (>=2 distinct bigWigs, output not an input, no
  silent overwrite), resolves bundled chrom.sizes aliases (`hg38`, `hg19`, `mm10`, `mm9`), and writes the repository
  audit trail (`logs/merge_bigwig_average.log`, `logs/commands.log`, `agent_request.txt`, `agent_workflow.md`,
  `run_metadata.json` with kent tool versions and a `bigWigInfo` summary of the output). Added `scripts/run_logging.py`.
- Persistent conda environment (`environment.yml`, `scripts/ensure_env.sh`, `skill_env.py`, `run_with_skill_env.sh`)
  under `~/.cache/cursor-skills/merge-bigwig-average/conda-env/` with bioconda kent utilities, GNU sort, gawk.
- `merge_bigwig.sh`: `-h` now exits 0 (it exited 1); a missing kent tool now aborts instead of continuing with an empty
  path; `bc` dependency replaced by `awk`; paths quoted; header credits the original recipe and states the license.
- `assets/chrSizes/mm9.chrom.sizes` reduced to the standard two columns.
- Removed private references (internal codebase variant, site runtime docs, PDF provenance) and the forge provenance
  file; LSF submission documented as a generic optional pattern.
- Added toy bedGraphs, evaluation prompts, pytest suite, README, `references/citations.md`, and Attribution section.

## 2026-09-17 — 0.1.0

- Initial standalone skill with bundled `merge_bigwig.sh` and chrom.sizes assets.
