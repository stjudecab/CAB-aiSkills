# Output layout and run_metadata.json

## Contents

- Run directory tree
- File formats
- run_metadata.json fields
- Coordinate convention

## Run directory tree

```text
agentResults/motif-seqkit-locate-<runId>/
├── <prefix>.bed              # sorted BED6 of every hit
├── <prefix>.merged.bed       # only with --merge stranded|unstranded
├── <prefix>.summary.tsv      # hits per motif / chromosome / strand
├── <prefix>.seqkit.tsv       # only with --keepRawTsv (raw seqkit locate output)
├── motifs.fa                 # the motif set actually searched (seqkit -f input)
├── agent_request.txt         # verbatim user request
├── agent_workflow.md         # agent notes and exact CLI
├── run_metadata.json         # script-written reproducibility record
└── logs/
    ├── motif_locate.log      # full script log
    └── commands.log          # append-only CLI record
```

## File formats

- **`<prefix>.bed`** — BED6, tab-separated, no header: `chrom`, `start` (0-based), `end` (exclusive),
  `name` (motif name), `score` (always `0`), `strand` (`+`/`-`). Sorted with
  `LC_ALL=C sort -k1,1 -k2,2n -k3,3n -k6,6` (default) or `bedtools sort`.
  Palindromic motifs (for example `GATC`, `GAATTC`) produce one `+` and one `-` row at the same interval.
- **`<prefix>.merged.bed`** — BED6 from `bedtools merge`: `name` = distinct motif names
  (comma-separated), `score` = number of merged hits, `strand` = strand (`stranded`) or `.` (`unstranded`).
  Overlapping and book-ended hits are merged (bedtools default `-d 0`).
- **`<prefix>.summary.tsv`** — header `motif pattern chrom strand hits`; motifs with no hit get one
  row with `chrom` and `strand` = `NA` and `hits` = `0`.

## run_metadata.json fields

| Field | Content |
|-------|---------|
| `skill`, `skill_version`, `script` | `motif-seqkit-locate`, version, `motif_locate.py` |
| `run_id`, `timestamp_utc`, `started_utc` | UTC run ID and timestamps |
| `command` | exact Python CLI; `external_commands` lists the seqkit / sort / merge commands |
| `inputs` | FASTA and optional motif file paths |
| `parameters` | motifs (name + pattern), strand mode, merge mode, sort tool, threads, coordinate convention |
| `tool_versions` | Python, seqkit, bedtools, sort (resolved at runtime) and script path |
| `summary` | `hits_per_motif`, `total_hits`, `bed_rows`, `merged_bed_rows` |
| `outputs` | files that exist after the run |
| `logs` | absolute paths of `motif_locate.log` and `commands.log` |
| `attribution` | method credit and agent/script split |

## Coordinate convention

`seqkit locate` (TSV mode) reports `start`/`end` as 1-based, inclusive positions on the forward
strand for both strands. The script writes `bedStart = start - 1`, `bedEnd = end`, which is identical
to `seqkit locate --bed`; the pytest suite checks this on a synthetic FASTA.
