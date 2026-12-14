<p align="center">
  <img src="assets/CAB-aiSkills_methylation-qc-evaluation.svg" alt="methylation-qc-evaluation skill badge" width="520" />
</p>

# methylation-qc-evaluation

Agent Skill that gives every DNA methylation sequencing sample (bisulfite WGBS/RRBS/capture, EM-seq, TAPS, Illumina 5-base;
whole-genome or targeted) a graded QC verdict (POOR, CAUTION, ACCEPTABLE, GOOD, INCONCLUSIVE) against evidence-graded
thresholds, lists which QC evidence exists, is derived or is missing, and writes a self-contained interactive HTML report.
It reads outputs of any pipeline through a reviewed manifest and metrics tables (nf-core/methylseq with Bismark or
bwa-meth, Bismark reports, MethylDackel, Biscuit, MultiQC, Picard, Qualimap) and auto-detects CAB TwistBFX-style
deliveries. Agent-facing instructions: [SKILL.md](SKILL.md); input contract: [references/input-contract.md](references/input-contract.md).

## Persistent environment

| Item | Value |
|------|-------|
| Cache | `~/.cache/cursor-skills/methylation-qc-evaluation/venv/` |
| Spec | [requirements.txt](requirements.txt) (pinned; [environment.yml](environment.yml) is the Conda equivalent) |
| Setup | `bash scripts/ensure_env.sh` |
| Rebuild | `bash scripts/ensure_env.sh --force-rebuild` or `rm -rf ~/.cache/cursor-skills/methylation-qc-evaluation` |
| Backend | `python -m venv` (numpy, pandas, matplotlib, pytest; no compiled tools needed) |
| Host | Python 3.10-3.12 on `PATH`, or `METHYLATION_QC_EVALUATION_PYTHON=/path/to/python3.x`; network for the first setup |

## Install

Copy or symlink this folder into your agent's skill directory (for example `.cursor/skills/methylation-qc-evaluation/`
or `.claude/skills/methylation-qc-evaluation/`), then run `bash scripts/ensure_env.sh` once.

## Layout

```text
methylation-qc-evaluation/
├── SKILL.md                     agent instructions
├── scripts/                     mqc.py (CLI) and modules, record_run.py, env helpers, test_mqc.py
├── assets/                      rules.json, control_profiles.json, reference_cpg_counts.json, logo.svg, dashboard core/module
├── references/                  input-contract.md, qc-rules.md, citations.md, runtime-reproducibility.md, forge-provenance.md
├── examples/                    sample sheet, manifest, column renames, controls, evaluation prompts, run-summary template
├── tests/                       generic-input tests and synthetic report fixtures
├── requirements.txt, environment.yml
└── CHANGELOG.md
```

## Usage example

```bash
SKILL=path/to/methylation-qc-evaluation
RUN=agentResults/methylation-qc-evaluation-20261214T120000Z
mkdir -p "$RUN"
# any pipeline: draft a manifest from file names, review it (protocol, library_type, groups, paths), delete the inferred column
bash $SKILL/scripts/run_with_skill_env.sh $SKILL/scripts/mqc.py propose-manifest --deliveryDir results/ --out "$RUN/manifest.tsv"
bash $SKILL/scripts/run_with_skill_env.sh $SKILL/scripts/mqc.py evaluate --manifest "$RUN/manifest.tsv" \
  --metricsTable results/multiqc/multiqc_data/multiqc_general_stats.txt --rules $SKILL/assets/rules.json \
  --outDir "$RUN/qc" --genome hg38 --controlProfile neb_emseq
# CAB TwistBFX-style delivery (auto-detected)
bash $SKILL/scripts/run_with_skill_env.sh $SKILL/scripts/mqc.py evaluate --deliveryDir delivery/ --sampleSheet "$RUN/sampleSheet.tsv" \
  --rules $SKILL/assets/rules.json --outDir "$RUN/qc" --threads 4
```

CHG / CHH methylation (non-CpG conversion) is derived from delivered CHG and CHH bedGraphs when no report gives it
(`--contextConversion auto`, the default; `--threads` reads several at once, results are cached in `qc/derived/`).

Open `$RUN/qc/QC_report.html`. The run log is `$RUN/qc/logs/mqc.log`; wrap runs in `scripts/record_run.py` for the full
audit trail and `run_metadata.json` ([references/runtime-reproducibility.md](references/runtime-reproducibility.md)).

## Testing

```bash
bash scripts/run_with_skill_env.sh python -m pytest tests scripts/test_mqc.py -q
# or with an already provisioned interpreter
METHYLATION_QC_EVALUATION_SKIP_ENV_BOOTSTRAP=1 python -m pytest tests scripts/test_mqc.py -q
```

All test data are synthetic (`tests/fixtures/` and generated tables). `scripts/check_dashboard.js` is an optional jsdom
check of a rendered report (node + jsdom, not part of the Python environment). The shared dashboard core
(`scripts/qc_dashboard_core.py`, `assets/dashboard_core.*`) is checked against `assets/core_manifest.json`; edit it in all
CAB QC evaluation skills at once.

## Citation

Cite the threshold sources and the tools that produced your inputs, and the skill separately; see
[references/citations.md](references/citations.md) for references and copy-paste methods text. Thresholds come from the
ENCODE WGBS standards, NEB EM-seq control documentation, Liu et al. 2019 (TAPS), Illumina DRAGEN 5-base documentation,
Ziller et al. 2015 and CAB practice; input formats from Bismark (Krueger & Andrews 2011), MethylDackel, Biscuit, Picard,
Qualimap and MultiQC. Skill: CAB-aiSkills `methylation-qc-evaluation` (author: Wojciech Rosikiewicz; see
[AUTHORS.md](../AUTHORS.md)).

## License

[CC BY-NC-SA 4.0](../LICENSE.txt). Changes: [CHANGELOG.md](CHANGELOG.md). Maintainer: Wojciech Rosikiewicz.
