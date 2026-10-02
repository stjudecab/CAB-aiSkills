# chip-atlas-explorer

Agent skill for exploring, retrieving, validating, and lightly analyzing [ChIP-Atlas](https://chip-atlas.org) epigenomic data via the official HTTP API (and MCP tools when configured in the agent runtime).

## Setup

```bash
bash scripts/ensure_env.sh
```

| Item | Location |
|------|----------|
| Conda prefix | `~/.cache/cursor-skills/chip-atlas-explorer/conda-env/` |
| Run outputs | `${SKILL_RUN_ROOT:-~/.cache/cursor-skill-runs}/chip-atlas-explorer/` |

Run scripts through the cached environment:

```bash
bash scripts/run_with_skill_env.sh scripts/chipatlas_client.py health
```

Force rebuild: `bash scripts/ensure_env.sh --force-rebuild`

## Quick examples

```bash
# List genomes
bash scripts/run_with_skill_env.sh scripts/chipatlas_client.py list-genomes

# Search experiments (requires network)
bash scripts/run_with_skill_env.sh scripts/chipatlas_client.py search-experiments \
  --query "H3K27ac AML" --genome hg38 --limit 10

# Resolve assembled H3K27ac peaks
bash scripts/run_with_skill_env.sh scripts/resolve_chipatlas_urls.py assembled-bed \
  --genome hg38 --agClass Histone --agSubClass H3K27ac \
  --clClass "All cell types" --clSubClass - --qval 05

# Intersect user BED with a peak file
bash scripts/run_with_skill_env.sh scripts/intersect_bed.py \
  --queryBed my_regions.bed --chipAtlasBed peaks.bed --genome hg38 \
  --outputPrefix my_overlap
```

See `examples/` for agent-oriented walkthroughs and `SKILL.md` for operational instructions.

## Tests

```bash
PY=$(bash scripts/ensure_env.sh --print-python)
CHIP_ATLAS_EXPLORER_SKIP_ENV_BOOTSTRAP=1 PYTHONPATH=scripts "$PY" -m pytest tests
```

## License

Apache-2.0 (skill package). See repository `LICENSE.txt` for CAB-aiSkills collection terms when distributed with the monorepo.
