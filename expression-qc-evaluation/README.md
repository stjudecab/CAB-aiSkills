<p align="center">
  <img src="assets/CAB-aiSkills_expression-qc-evaluation.svg" alt="expression-qc-evaluation skill badge" width="520" />
</p>

# Expression QC evaluation: Agent Skill

Per-sample QC verdicts (POOR, CAUTION, ACCEPTABLE, GOOD, INCONCLUSIVE) for bulk RNA-seq runs from any pipeline, with an
interactive self-contained HTML report. Inputs: CAB Automapper deliveries and nf-core/rnaseq results folders (auto-detected),
or a sample sheet plus a count/TPM matrix, per-sample quantification files (Salmon, kallisto, RSEM, HTSeq, featureCounts) and
metric tables (MultiQC, STAR, Picard, RSeQC, Qualimap, RNA-SeQC). Agent-facing instructions: [SKILL.md](SKILL.md); input
contract: [references/input-contract.md](references/input-contract.md).

Maintainer: Wojciech Rosikiewicz (CAB-aiSkills).

## Persistent environment

| Item | Value |
|------|-------|
| Cache | `~/.cache/cursor-skills/expression-qc-evaluation/venv/` |
| Spec | [requirements.txt](requirements.txt) (numpy, pandas, scipy, matplotlib, adjustText; pinned) |
| Setup | `bash scripts/ensure_env.sh` |
| Rebuild | `bash scripts/ensure_env.sh --force-rebuild` or `rm -rf ~/.cache/cursor-skills/expression-qc-evaluation` |
| Backend | `python -m venv` (pure Python; needs Python 3.10-3.12 on the host and network for the first install) |

`scripts/expr_qc.py` re-executes itself with the cached interpreter (`scripts/skill_env.py`); other commands can be run with
`bash scripts/run_with_skill_env.sh <command>`. RSeQC is optional and run by the user outside the skill.

## Install

Copy or symlink this folder where your agent discovers skills (e.g. `.cursor/skills/expression-qc-evaluation/` or
`.claude/skills/expression-qc-evaluation/`), then run `bash scripts/ensure_env.sh` once.

## Layout

```text
expression-qc-evaluation/
├── SKILL.md                 agent instructions
├── requirements.txt         pinned Python dependencies
├── skill-package.json       package metadata (read by scripts/record_run.py)
├── assets/                  rules.json, metric_synonyms.json, dashboard core + expression module, logo, badge
├── references/              input-contract, qc-rules (generated), citations, runtime-reproducibility, forge-provenance
├── examples/                sample sheets, generic manifest, column_renames, targets, run-summary template, prompts
├── scripts/                 expr_qc.py (CLI) and modules, record_run.py, env helpers, render_rules_reference.py, tests
└── tests/                   universal-input tests (synthetic fixtures)
```

## Usage

```bash
RUN=agentResults/expression-qc-evaluation-20261214T120000Z
mkdir -p "$RUN"
# nf-core/rnaseq or CAB Automapper folder: layout auto-detected
python scripts/expr_qc.py --sampleSheet "$RUN/sample_sheet.tsv" --inputDir /path/to/results \
  --outDir "$RUN" --runId 20261214T120000Z \
  --agentRequestFile "$RUN/agent_request.txt" --agentWorkflowFile "$RUN/agent_workflow.md"

# any pipeline: explicit matrix and metric tables
python scripts/expr_qc.py --sampleSheet "$RUN/sample_sheet.tsv" --matrix counts.tsv \
  --metrics multiqc_data/multiqc_general_stats.txt --metrics multiqc_data/multiqc_rseqc_infer_experiment.txt \
  --columnRenames "$RUN/column_renames.tsv" --outDir "$RUN"
```

Open `$RUN/QC_report.html`. The log (`$RUN/logs/expr_qc.log`) names the detected layout, the source of every metric and
every rule that could not be assessed.

## Testing

```bash
EXPRESSION_QC_EVALUATION_SKIP_ENV_BOOTSTRAP=1 "$(bash scripts/ensure_env.sh --print-python)" -m unittest discover -s tests -p 'test_*.py'
EXPRESSION_QC_EVALUATION_SKIP_ENV_BOOTSTRAP=1 "$(bash scripts/ensure_env.sh --print-python)" scripts/test_expr_qc.py
# or, with pytest available: python -m pytest scripts tests -q
```

All fixtures are synthetic and written to temporary folders. After editing `assets/rules.json`, run
`python scripts/render_rules_reference.py` (a test checks that `references/qc-rules.md` is current). The shared dashboard
core files are byte-identical across the CAB-aiSkills QC skills and checked against `assets/core_manifest.json`.

## Citation

If you use this skill, cite the CAB-aiSkills repository (Wojciech Rosikiewicz, St. Jude Children's Research Hospital) and
the standards and tools behind the rules: ENCODE bulk RNA-seq standards, GTEx criteria (PanKbase), RSeQC (Wang et al. 2012,
doi:10.1093/bioinformatics/bts356) and the tools whose outputs you supplied. Full list: [references/citations.md](references/citations.md).

## License

[CC BY-NC-SA 4.0](../LICENSE.txt)

## Changelog

See [CHANGELOG.md](CHANGELOG.md).
