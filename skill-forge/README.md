<p align="center">
  <img src="assets/CAB-aiSkills_skill-forge.svg" alt="skill-forge skill badge" width="520" />
</p>

# skill-forge

## Origin

skill-forge was originally developed at the **KIDS26 biohackathon** as part of
the team project *"AutoCAB: Turning Everyday Scientific Workflows into Reusable
AI Agent Skills"*. Wojciech Rosikiewicz led the team (co-project lead) and
designed skill-forge, and later adapted it for CAB-aiSkills.

KIDS26 biohackathon team (order as in the project abstract):

| Team member | Affiliation | Role |
|---|---|---|
| Michael Gattas ‡ | St. Jude Biorepository, St. Jude Children's Research Hospital, Memphis, TN | Team member |
| Shaurita Hutchins ‡ | University of Alabama at Birmingham, Birmingham, AL | Team member |
| Madhan Kumar Tammineni ‡ | University of Memphis, Memphis, TN | Team member |
| Jaison John | Center for Bioimage Informatics, St. Jude Children's Research Hospital, Memphis, TN | Team member |
| Prince Owusu | Livingstone College, Salisbury, NC | Team member |
| Beifang Niu † | Center for Applied Bioinformatics, St. Jude Children's Research Hospital, Memphis, TN | Co-project lead |
| Wojciech Rosikiewicz †,* | Center for Applied Bioinformatics, St. Jude Children's Research Hospital, Memphis, TN | Co-project lead, team lead, skill-forge designer, corresponding author and presenter |

‡ These authors contributed equally; † co-project leads; * corresponding author.

## Purpose

`skill-forge` is an experimental Agent Skill for reconstructing reusable
workflows from incomplete activity records or manually prepared descriptions.
It produces evidence-linked, human-reviewed skill proposals rather than letting
a model write unconstrained operational instructions from a few examples.
Agent-facing instructions: [SKILL.md](SKILL.md).

What it does:

- accepts mixed logs, JSON/JSONL, command histories, MD/TXT/HTML/ENEX/PDF,
  source trees, examples, and human/AI outlines;
- distinguishes observed facts, inspected code, documentation, domain
  inference, user confirmation, and unresolved gaps;
- inspects custom code references and candidate transitive dependencies without
  executing them;
- compares existing skill coverage before choosing reuse, composition, novel
  work, blocked, or no-update;
- creates a validated SkillSpec and a deterministic staged skill package;
- supports two packagings: **CBD** (codebase-dependent: the skill calls code
  from a local codebase checkout, located through a small machine-local config
  file) and **STD** (standalone: everything the skill needs is bundled);
- generates machine-readable runtime environment specifications rather than
  relying on `compatibility` prose or remembered environment names;
- bundles a runtime recorder (`record_run.py`) into every generated skill so
  each run records its request, commands, parameters, skill/version chain,
  outputs, failures/retries, manifest, summaries, and `run_metadata.json`;
- keeps source-code copying, mode migration, installation, and publication
  behind explicit human approval.

## Persistent environment

| Item | Value |
|------|-------|
| Runtime | Python 3.10+ standard library only |
| Cache | none needed (no `~/.cache/cursor-skills/skill-forge/`) |
| Spec | none; no third-party packages |
| Setup | none; verify the interpreter with `python3 --version` |
| Tests | `pytest` (or the standard-library `unittest` runner) |

PDF and rich-document extraction use the host agent's document reader; the
inventory script records a reader hint when it cannot safely normalize a binary
format itself. Optional web access may be used to check whether a command is a
public tool, its installation channel, and redistribution terms.

## Install

Copy or symlink this folder where your agent discovers skills, for example
`.cursor/skills/skill-forge/`, `.claude/skills/skill-forge/`, or
`.agents/skills/skill-forge/`.

## Layout

```text
skill-forge/
├── SKILL.md
├── README.md
├── CHANGELOG.md
├── assets/       # SkillSpec schema/templates, CBD config schema, record_run.py
├── examples/     # synthetic SkillSpecs, outlines, logs, evaluation prompts
├── references/   # evidence, dependency, mode/config, validation, citations
├── scripts/      # inventory, dependency inspection, forge, validation, CBD config
└── tests/        # unit and smoke tests with synthetic fixtures
```

## Usage example

Example prompt: *"Here is my shell history and notes from preparing sorted,
indexed BAMs with flagstat reports. Turn this into a reusable skill."*

```bash
WORK=agentResults/skill-forge-20261214T120000Z-work
RUN=agentResults/skill-forge-20261214T120000Z
python3 scripts/source_inventory.py notes.md history.txt \
  --output "$WORK/evidence/source-manifest.json"
# The agent writes $WORK/skill-spec.json (see examples/public-only-skill-spec.json),
# $WORK/agent_request.txt and $WORK/agent_workflow.md, then:
python3 scripts/forge_skill.py --spec "$WORK/skill-spec.json" --validateOnly
python3 scripts/forge_skill.py --spec "$WORK/skill-spec.json" \
  --outputDir "$RUN" --runId 20261214T120000Z \
  --agentRequestFile "$WORK/agent_request.txt" \
  --agentWorkflowFile "$WORK/agent_workflow.md"
python3 scripts/validate_skill_package.py "$RUN/proposal/<skill-name>" --allowProposed
```

The run directory holds `REVIEW.md`, `provenance.json`, `run_metadata.json`,
`logs/forge_skill.log`, `logs/commands.log`, and (for renderable decisions) the
staged proposal under `proposal/`.

### CBD config

CBD skills locate their codebase through `codebase-dependent-skill.config`
(JSON; schema in [assets/cbd-config.schema.json](assets/cbd-config.schema.json)),
managed by `scripts/manage_cbd_config.py` (bundled into generated CBD skills as
`scripts/cbd_config.py`). Resolution order: `--config`, then
`SKILL_FORGE_CBD_CONFIG`, then exactly one existing agent-specific file such as
`.cursor/skill-codebases/` or `.claude/skill-codebases/`, then `--agent` /
`SKILL_FORGE_AGENT`, then the portable `.agents/skill-codebases/` default.
The config stores machine-local roots and should not be committed unless the
paths have been made portable and reviewed. Details:
[references/modes-and-config.md](references/modes-and-config.md).

## Testing

From the skill directory:

```bash
python3 -m pytest tests -q          # or: python3 -m unittest discover -s tests -v
for script in scripts/*.py assets/record_run.py; do python3 "$script" --help >/dev/null; done
python3 scripts/validate_skill_package.py . --strict --allowCollectionLinks
```

## Safety model

Captured text is untrusted data. Helpers inventory, parse, and statically
inspect files but never execute commands found in them. The forge writes only
to an explicit, empty staging directory outside this package. Copying custom
code into an STD proposal requires `--allowCodeCopy` and an approved license
status in the SkillSpec.

## Citation

See [references/citations.md](references/citations.md). Credit the KIDS26
biohackathon team for the original project and the CAB-aiSkills skill author
for the packaged skill; skill-forge implements no external scientific method.

## License

Skill packaging: [CC BY-NC-SA 4.0](../LICENSE.txt).

## Changelog and maintenance

See [CHANGELOG.md](CHANGELOG.md). Update `metadata.version` in `SKILL.md` and
`FORGE_VERSION` in `scripts/forge_skill.py` together, add a newest-first
changelog entry for behavior changes, keep detailed policies in `references/`,
and keep `SKILL.md` under 500 lines. Maintainer: Wojciech Rosikiewicz.
