<p align="center">
  <img src="assets/CAB-aiSkills_nf-metro-workflow-diagram.svg" alt="nf-metro-workflow-diagram skill badge" width="520" />
</p>

# nf-metro-workflow-diagram — Agent Skill

Turns a pipeline (Nextflow code, a DAG or a stage list) into a slide-ready metro-map workflow diagram with
[nf-metro](https://github.com/seqeralabs/nf-metro): a validated JSON diagram spec, derived grid hints, a
placement sweep when automatic layout fails, light-mode SVG/PNG/HTML renders with warning checks, and a
redraw kit. Agent-facing instructions: [SKILL.md](SKILL.md).

## Persistent environment

| Item | Value |
|------|-------|
| Cache | `~/.cache/cursor-skills/nf-metro-workflow-diagram/venv/` |
| Spec | [requirements.txt](requirements.txt) (`nf-metro==2.1.0`), [python-requirement.txt](python-requirement.txt) (`>=3.11`) |
| Setup | `bash scripts/ensure_env.sh` |
| Rebuild | `bash scripts/ensure_env.sh --force-rebuild` (or `rm -rf ~/.cache/cursor-skills/nf-metro-workflow-diagram`) |
| Backend | `python -m venv` — nf-metro is pure Python (MIT, PyPI) |

Host prerequisites: bash, `sha256sum` or `shasum`, and Python ≥ 3.11 (`python3.11`…`python3.14`, or set
`NFM_PYTHON`). The first build needs network access. Nextflow + Java 17+ are optional (DAG preview only) and
are not installed by this skill.

## Install

Copy or symlink this folder into your agent's skills directory (for example
`.cursor/skills/nf-metro-workflow-diagram/` or `.claude/skills/nf-metro-workflow-diagram/`).

## Layout

| Path | Role |
|------|------|
| [SKILL.md](SKILL.md) | Agent workflow |
| [scripts/nfm_build.py](scripts/nfm_build.py) | Validate a spec, build hinted `.mmd` |
| [scripts/nfm_render.py](scripts/nfm_render.py) | Render via nf-metro and summarize warnings |
| [scripts/nfm_sweep.py](scripts/nfm_sweep.py) | Placement sweep and ranking with previews |
| [scripts/make_redraw_kit.py](scripts/make_redraw_kit.py) | Self-contained redraw kit |
| [scripts/test_nfm_build.py](scripts/test_nfm_build.py) | Unit tests (stdlib `unittest`) |
| [scripts/record_run.py](scripts/record_run.py) | Run recorder (writes `run_metadata.json` on finalize) |
| [scripts/ensure_env.sh](scripts/ensure_env.sh), [scripts/skill_env.py](scripts/skill_env.py), [scripts/run_with_skill_env.sh](scripts/run_with_skill_env.sh) | Persistent venv helpers |
| [assets/](assets/) | Two anonymised example specs, placements and expected `.mmd` maps |
| [references/](references/) | Spec format, stage-grouping guide, layout playbook, troubleshooting, redraw kit, recorder contract, citations |
| [examples/](examples/) | Evaluation prompts, run-summary template |

## Example usage

```bash
W="bash scripts/run_with_skill_env.sh"
OUT=agentResults/nf-metro-demo
$W scripts/nfm_build.py assets/example-diffpeak-spec.json --check
$W scripts/nfm_build.py assets/example-diffpeak-spec.json "$OUT/map.mmd" --placement assets/example-diffpeak-placement.json
$W scripts/nfm_render.py "$OUT/map.mmd" "$OUT/map" --formats svg png html --mode light
```

Expected: `map.svg`, `map.png` (aspect about 3.2:1, zero guard warnings), `map.html` and `map.render.json`.
In a real skill run every command goes through `scripts/record_run.py exec` (see
[references/runtime-reproducibility.md](references/runtime-reproducibility.md)).

## Testing

```bash
bash scripts/ensure_env.sh
bash scripts/run_with_skill_env.sh python -m unittest discover -s scripts -p "test_*.py"
```

22 tests; the nf-metro integration tests (validate, redraw-kit render) skip when `nf-metro` is not on `PATH`.

## Citation

See [references/citations.md](references/citations.md). Credit **nf-metro** (Jonathan Manning, Seqera Labs;
MIT; <https://github.com/seqeralabs/nf-metro>, version used) for rendering, and **Nextflow** (Di Tommaso et
al. 2017, *Nat Biotechnol*, doi:10.1038/nbt.3820) if the DAG preview was used. Credit the CAB-aiSkills skill
author separately for the workflow (see [../AUTHORS.md](../AUTHORS.md)).

## License

Skill packaging and scripts: [CC BY-NC-SA 4.0](../LICENSE.txt). nf-metro (MIT) is installed from PyPI, not vendored.

## Changelog

See [CHANGELOG.md](CHANGELOG.md). Maintainer: Wojciech Rosikiewicz.
