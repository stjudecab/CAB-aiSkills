---
name: motif-seqkit-locate
description: "Locate exact or IUPAC-degenerate DNA motifs (for example GATC, GAATTC, WGATAR) genome-wide in a FASTA with seqkit locate, on both strands or the forward strand only, and export sorted 0-based BED6 plus optional merged intervals and a hits-per-chromosome/strand summary. Use when the user asks to find, map or count motif or restriction-site occurrences in a genome or sequence file and wants BED for downstream overlap analyses. Not for PWM scanning or motif enrichment."
license: CC-BY-NC-SA-4.0
compatibility: "Requires a Conda-family tool (micromamba, mamba or conda) to build the persistent environment at ~/.cache/cursor-skills/motif-seqkit-locate/conda-env/ from environment.yml (Python >=3.10, seqkit >=2.3, bedtools >=2.30, pytest); the bootstrap needs a host python3 >=3.7. Local filesystem only; network only for the first environment build."
metadata:
  author: Wojciech Rosikiewicz <rosikiewicz@gmail.com>
  version: "0.2.0"
  status: experimental
  generated_by: skill-forge
  last_reviewed: "2026-12-14"
allowed-tools: shell python
---

# Motif genome locate with seqkit

## Purpose

Find every occurrence of one or more short DNA motifs (literal or IUPAC-degenerate) in a reference
FASTA and deliver a sorted BED6 with correct 0-based coordinates, an optional merged BED, and a
per-motif hit-count summary, with a full audit trail.

## When to Use

- "Find all WGATAR / GATC / GAATTC sites in `genome.fa` and give me a BED."
- Count motif or restriction-site occurrences per chromosome and strand.
- Build a motif-location BED to intersect with peaks, CpG islands or genes downstream.

## When Not to Use

- De novo motif discovery or known-motif enrichment in peak sets: use a motif enrichment tool such as HOMER or MEME-ChIP.
- PWM scanning with score / p-value thresholds: use FIMO or HOMER `scanMotifGenomeWide.pl`.
- Regex patterns, mismatches or protein motifs: call `seqkit locate` directly (`-r`, `-m`); this script only supports IUPAC DNA with zero mismatches.

## Required Inputs

- **`--fasta`**: reference FASTA (plain or `.gz`). Ask for it; never guess a genome build or path.
- **Motifs**: one or more `--motif PATTERN` or `--motif NAME=PATTERN` (IUPAC DNA: `ACGTURYSWKMBDHVN`),
  and/or `--motifFile` (FASTA; header first word = name). Names become the BED `name` column and must be unique.
- **`--outputPrefix`**: path without extension inside the run directory, for example
  `agentResults/motif-seqkit-locate-<runId>/motifs`.

## Optional Inputs

- `--onlyPositiveStrand`: search the + strand only (`seqkit -P`). Default: both strands.
- `--merge none|stranded|unstranded`: also write `<prefix>.merged.bed` with `bedtools merge`. Default `none`.
- `--sortTool sort|bedtools`: default `sort` (`LC_ALL=C sort -k1,1 -k2,2n -k3,3n -k6,6`).
- `--threads N` (seqkit `-j`, default 1), `--keepRawTsv`, `--overwrite`, `--seqkit`, `--bedtools`.

## Workflow

1. **Validate inputs**: confirm the FASTA exists, the motifs are IUPAC DNA, and the strand choice. Note that
   palindromic motifs (GATC, GAATTC) give one `+` and one `-` row per site; suggest `--merge unstranded` or
   `--onlyPositiveStrand` if the user wants one row per site.
2. **Environment**: run `bash scripts/ensure_env.sh` once (builds or reuses
   `~/.cache/cursor-skills/motif-seqkit-locate/conda-env/`). `scripts/motif_locate.py` also bootstraps itself
   and re-executes with the cached interpreter. If the host `python3` is older than 3.7, invoke through
   `bash scripts/run_with_skill_env.sh scripts/motif_locate.py ...`.
3. **Run directory**: create `agentResults/motif-seqkit-locate-<runId>/` (`runId` = UTC `YYYYMMDDTHHMMSSZ`),
   write the verbatim user prompt to `agent_request.txt` and the plan plus the exact CLI to `agent_workflow.md`.
4. **Run**:

   ```bash
   python scripts/motif_locate.py \
     --fasta <REF.fa> --motif GATA=WGATAR --motif EcoRI=GAATTC \
     --outputPrefix agentResults/motif-seqkit-locate-<runId>/motifs \
     --merge stranded --runId <runId> \
     --agentRequestFile agentResults/motif-seqkit-locate-<runId>/agent_request.txt \
     --agentWorkflowFile agentResults/motif-seqkit-locate-<runId>/agent_workflow.md
   ```

   Internally: `seqkit locate -i -d -f motifs.fa [-P] <REF.fa>` → BED6 (`start-1`, `end`) → sort →
   optional `bedtools merge` → summary TSV → `run_metadata.json`.
5. **Verify**: exit code 0; BED and summary exist; `run_metadata.json` and `logs/motif_locate.log` exist;
   scan the log for `WARNING`/`ERROR` (a zero-hit warning means the motif was not found).
6. **Report** the run directory, deliverables, motifs and strand/merge settings, total hits per motif from
   `run_metadata.json` `summary`, and seqkit/bedtools versions.

## Resources

- [references/output-layout.md](references/output-layout.md): run directory tree, file formats,
  `run_metadata.json` fields, coordinate convention. Read when explaining outputs.
- [references/citations.md](references/citations.md): SeqKit and BEDTools citations and a methods paragraph.
- `examples/synthetic_genome.fa`, `examples/motifs.fa`: hand-made test data (not from any real genome).

## Scripts

- `scripts/motif_locate.py`: main CLI (argparse; `--help`). Writes only under `--outputDir` (default: parent
  of `--outputPrefix`); refuses to overwrite existing outputs without `--overwrite`; exit 2 on input or tool errors.
- `scripts/ensure_env.sh`: create/reuse the Conda prefix; `--print-python`, `--print-prefix`, `--force-rebuild`.
- `scripts/skill_env.py`: `bootstrap()` re-exec helper; skip with `MOTIF_SEQKIT_LOCATE_SKIP_ENV_BOOTSTRAP=1`.
- `scripts/run_with_skill_env.sh`: run any command (`python`, `seqkit`, `bedtools`, a `.py` script) inside the env.

## Output Format

- `<prefix>.bed`: BED6 `chrom start end motifName 0 strand`, 0-based half-open, sorted.
- `<prefix>.merged.bed` (with `--merge`): BED6 `chrom start end names count strand|.`.
- `<prefix>.summary.tsv`: `motif pattern chrom strand hits`.
- `motifs.fa`: the motif set actually searched. `<prefix>.seqkit.tsv` with `--keepRawTsv`.

## Reproducibility and documentation (CRITICAL)

Every run directory must contain:

1. **`run_metadata.json`** — written by `motif_locate.py` (the only writer): run ID, exact command, seqkit /
   sort / merge commands, inputs, parameters, resolved tool versions, hit summary, outputs, log paths.
2. **`logs/motif_locate.log`** — full script log.
3. **`logs/commands.log`** — append-only CLI record.
4. **`agent_request.txt`** — verbatim user prompt (`--agentRequestFile` or `--agentRequest`).
5. **`agent_workflow.md`** — agent decisions and the exact CLI (`--agentWorkflowFile` or `--agentWorkflow`).

## Quality Checks

- Exit code 0 and `<prefix>.bed`, `<prefix>.summary.tsv` (and `.merged.bed` if requested) exist.
- `run_metadata.json`, `logs/motif_locate.log`, `logs/commands.log`, `agent_request.txt`, `agent_workflow.md` exist.
- No `WARNING`/`ERROR` in the script log, or the warning is explained to the user.
- Spot-check one hit: `bedtools getfasta -s` on a BED row returns the motif (reverse complement handled by `-s`).
- Report that both-strand searches double-count palindromic sites unless merged.

## Failure and Escalation

- **No conda/mamba/micromamba**: `ensure_env.sh` stops; install micromamba or provide `seqkit`/`bedtools`
  on `PATH` and pass `--seqkit`/`--bedtools` with `MOTIF_SEQKIT_LOCATE_SKIP_ENV_BOOTSTRAP=1`.
- **Environment build killed (exit 137/143) or OOM**: request more memory, prefer mamba/micromamba, then
  `bash scripts/ensure_env.sh --force-rebuild`.
- **`environment.yml` changed**: the env is rebuilt automatically (sha256 check).
- **Host python3 < 3.7 (`SyntaxError: future feature annotations`)**: use `scripts/run_with_skill_env.sh`.
- **Invalid motif or duplicate names**: the script exits 2 with the offending value; fix the motif list.
- **Huge hit counts** (short or highly degenerate motifs on a large genome): warn the user about output size
  before running; consider a longer motif, `--onlyPositiveStrand`, or `--merge`.
- **Missing FASTA or genome build**: ask the user; do not substitute a different reference.

## Attribution

- **Skill package (Layer 1)**: CAB-aiSkills `motif-seqkit-locate`, Wojciech Rosikiewicz.
- **Bundled scripts (Layer 2)**: `scripts/motif_locate.py` and helpers, Copyright Wojciech Rosikiewicz && St Jude.
- **Methods (Layer 3)**: motif matching by **SeqKit** (Shen et al. 2016 *PLoS One*; SeqKit2, Shen et al. 2024
  *iMeta*); merging/sorting by **BEDTools** (Quinlan & Hall 2010 *Bioinformatics*). Full references in
  [references/citations.md](references/citations.md).
