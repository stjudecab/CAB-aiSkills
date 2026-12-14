---
name: merge-bigwig-average
description: Average two or more bigWig coverage tracks into one mean bigWig with UCSC bigWigMerge and bedGraphToBigWig, through an audited Python wrapper around the bundled merge_bigwig.sh. Includes chrom.sizes for hg38, hg19, mm10 and mm9, an auto mode that derives chromosome sizes from the inputs, sort memory and temp-dir options, and an optional generic LSF (bsub) pattern for large merges. Use when the user asks to merge, average, pool or combine replicate bigWigs (RNA-seq strand tracks, ChIP-seq, ATAC-seq, CUT&RUN) into one track for genome browsers or plots.
license: CC-BY-NC-SA-4.0
compatibility: Conda-family tool (micromamba, mamba, or conda) for the persistent environment at ~/.cache/cursor-skills/merge-bigwig-average/conda-env/ (Python >=3.9, bioconda ucsc-bigwigmerge, ucsc-bedgraphtobigwig, ucsc-bigwiginfo, GNU coreutils sort, gawk). Existing kent utilities can be used instead via PATH or UCSC_BINDIR. First build needs network. Linux or macOS; local filesystem; disk for an intermediate bedGraph.
metadata:
  author: Wojciech Rosikiewicz <rosikiewicz@gmail.com>
  version: "0.2.0"
  status: draft
  generated_by: skill-forge
  last_reviewed: "2026-12-14"
allowed-tools: shell python
---

# Average merge of bigWig replicates

## Purpose

Produce one bigWig whose value at every base is the **arithmetic mean** of N input bigWigs. `bigWigMerge` sums
the inputs (a base absent from a track contributes 0), the sum is multiplied by 1/N, sorted, and written with
`bedGraphToBigWig`. The Python wrapper validates inputs and writes the audit trail.

## When to Use

- Merge or average replicate bigWigs into one track (STAR/RNA-seq strand tracks, ChIP-seq, ATAC-seq, CUT&RUN).
- Build a group-mean track for genome-browser screenshots, heatmaps, or profile plots.
- Merge RNA-seq tracks whose chromosome sets differ (use `--chromSizes auto`).

## When Not to Use

- BAM to bigWig conversion (deepTools `bamCoverage` or an RNA-seq pipeline).
- Ratios, differences, log2 fold-change, or median/max merges (deepTools `bigwigCompare` / `bigwigAverage`, WiggleTools).
- Inputs on different assemblies or with incompatible chromosome naming (`chr1` vs `1`): harmonize first.
- Unequal weighting: every input counts once; pre-scale tracks if depth normalization is required.
- Locus plots from existing tracks: use the `visualize-genome-tracks` skill if available.

## Required Inputs

- **Input bigWigs**: two or more files, same assembly and normalization.
- **Chrom sizes**: `auto`, a bundled assembly (`hg38`, `hg19`, `mm10`, `mm9`), or a `chrom<TAB>length` file.
  Never guess the assembly: ask if it is not stated or visible from the inputs.
- **Output path**: inside a new run directory.

## Optional Inputs

- `--sortMemGb` (default 1): memory for GNU sort.
- `--tmpDir` (default `<runDir>/tmp`, removed afterwards): location of the intermediate bedGraph and sort spill files.
- `--overwrite`: replace an existing output.

## Persistent runtime environment (CRITICAL)

```bash
bash scripts/ensure_env.sh                  # creates/reuses ~/.cache/cursor-skills/merge-bigwig-average/conda-env/
bash scripts/ensure_env.sh --force-rebuild  # only when environment.yml changed or the cache is broken
```

`merge_bigwig_average.py` calls `skill_env.bootstrap()`, re-executes with the cached Python and puts the kent tools on
`PATH`. To use kent utilities you already have, set `UCSC_BINDIR` (or `PATH`) and
`MERGE_BIGWIG_AVERAGE_SKIP_ENV_BOOTSTRAP=1`.

## Workflow

1. **Inventory inputs**: confirm each bigWig exists, the assembly, strand, and normalization; optionally list
   candidates with `find <dir> -name '*<pattern>*.bw'`. Do not mix strands or normalizations without the user's consent.
2. **Choose chrom sizes**: bundled assembly when the inputs match it; `auto` for RNA-seq or custom references (the
   union of chromosomes, largest length per chromosome, written to `<output>.chromSizes.txt`).
3. **Prepare the run directory** `agentResults/merge-bigwig-average-<runId>/`; write `agent_request.txt` (verbatim
   prompt) and `agent_workflow.md` (inputs, assembly decision, exact command).
4. **Run the wrapper**:
   ```bash
   python scripts/merge_bigwig_average.py \
     --output agentResults/merge-bigwig-average-<runId>/<label>.mean.bw \
     --chromSizes hg38 \
     --inputs rep1.bw rep2.bw rep3.bw \
     --sortMemGb 4 \
     --runId <runId> \
     --agentRequestFile agentResults/merge-bigwig-average-<runId>/agent_request.txt \
     --agentWorkflowFile agentResults/merge-bigwig-average-<runId>/agent_workflow.md
   ```
5. **Large merges on a cluster (optional)**: submit the same command to your scheduler, sized from the inputs
   (the intermediate bedGraph can be several times the total bigWig size). Generic LSF shape:
   ```bash
   bsub -J merge_bw -n 1 -R "rusage[mem=16000]" -o <runDir>/logs/bsub.%J.out -e <runDir>/logs/bsub.%J.err \
     "python scripts/merge_bigwig_average.py --output <runDir>/<label>.mean.bw --chromSizes auto \
      --inputs rep1.bw rep2.bw --sortMemGb 12 --tmpDir <scratchDir> --runId <runId>"
   ```
   Add the queue (`-q`) and project (`-P`) your site requires; the `lsf-job-submission` skill can help if installed.
6. **Verify**: exit code 0; output exists and is non-empty; `run_metadata.json` and `logs/merge_bigwig_average.log`
   exist; check `summary.output_bigwiginfo` (chromCount, basesCovered, mean, max) is plausible; scan the log for `ERROR`.

## Scripts

- `scripts/merge_bigwig_average.py` (entry point): flags above plus `--outputDir`, `--runId`, `--agentRequest[File]`,
  `--agentWorkflow[File]`. Refuses fewer than two inputs, duplicate inputs, output among inputs, and existing output
  without `--overwrite`. Writes the output bigWig, optional `<output>.chromSizes.txt`, `run_metadata.json`, `logs/`.
- `scripts/merge_bigwig.sh`: the merge itself; usable alone as
  `bash scripts/merge_bigwig.sh [-g GB] [-T TMPDIR] OUT.bw CHROM_SIZES|auto IN1.bw IN2.bw ...` (no audit trail).
- `scripts/run_logging.py`: logging and `run_metadata.json` helpers.
- `scripts/ensure_env.sh`, `scripts/skill_env.py`, `scripts/run_with_skill_env.sh`: persistent environment helpers.

## Output Format

```text
agentResults/merge-bigwig-average-<runId>/
├── <label>.mean.bw                 # mean of N inputs
├── <label>.mean.bw.chromSizes.txt  # only with --chromSizes auto
├── run_metadata.json
├── agent_request.txt
├── agent_workflow.md
└── logs/
    ├── merge_bigwig_average.log
    └── commands.log
```

Values are in the units of the inputs (for example CPM if the inputs were CPM-normalized). Bases covered by only some
inputs are averaged with zeros for the others; regions covered by no input are absent.

## Reproducibility and documentation (CRITICAL)

The run directory must contain `run_metadata.json` (run ID, command, inputs, resolved chrom sizes, parameters, kent tool
versions and paths, sort version, bigWigInfo summary, outputs, citation keys), `logs/merge_bigwig_average.log`,
`logs/commands.log`, `agent_request.txt`, and `agent_workflow.md`. Report the run directory, output path, inputs, chrom
sizes choice, and tool versions from `run_metadata.json`.

## Quality Checks

- Two or more distinct inputs on one assembly; chrom sizes stated, not guessed.
- Output bigWig non-empty; `chromCount` and `basesCovered` plausible versus the inputs; max not above the largest input max.
- `run_metadata.json`, `logs/merge_bigwig_average.log`, `logs/commands.log` exist; no `ERROR` in the log.

## Failure and Escalation

- `UCSC tools not found` / `Required UCSC utility ... not on PATH`: `bash scripts/ensure_env.sh`, or set `UCSC_BINDIR`.
- `bedGraphToBigWig ... not found in chrom.sizes` (or similar): the inputs use chromosomes missing from the chosen
  file (alt contigs, spike-ins, `chr1` vs `1`); use `--chromSizes auto` or the correct assembly.
- `sort: write failed` / `No space left on device` / OOM: point `--tmpDir` at a larger scratch area, raise `--sortMemGb`,
  or run on a cluster node with more memory.
- `Output exists`: choose a new run directory or pass `--overwrite` deliberately.
- Environment creation killed (exit 137/143): follow the `ensure_env.sh` message (more memory, mamba/micromamba).

## Resources

- [references/citations.md](references/citations.md): kent utilities paper, script origin, chrom.sizes sources.
- [examples/evaluation-prompts.md](examples/evaluation-prompts.md): trigger and behaviour cases.
- `examples/rep1.bedGraph`, `examples/rep2.bedGraph`, `examples/toy.chrom.sizes`: toy data used by the tests.
- `assets/chrSizes/`: bundled UCSC chrom.sizes (hg38, hg19, mm10, mm9).

## Attribution

Report the **method** (UCSC `bigWigMerge` / `bedGraphToBigWig`, Kent et al. 2010; merge recipe after W. Resch) separately
from the **skill package** (CAB-aiSkills `merge-bigwig-average`, author in `metadata.author` and AUTHORS.md). Details:
[references/citations.md](references/citations.md).
