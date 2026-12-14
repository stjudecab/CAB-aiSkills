# From pipeline to stages

A raw Nextflow DAG is not a good diagram: converting one with `nf-metro convert` gave a
single section and line with about 130 edges (almost every process receives the parsed
configuration channel) and truncated labels. Build the spec from the pipeline's structure
instead.

## Contents

- Read the pipeline
- Choose stages (sections)
- Choose lines
- Choose labels
- Forks, joins and anchors
- What to leave out and what to disclose
- Optional: dump the DAG to cross-check

## Read the pipeline

1. Open the entry workflow (`main.nf`) and list process calls in order, with the channel
   each consumes and emits. Include statements and module file names often reveal stages
   (numeric prefixes such as `02_detect`, `05_counts` are strong hints).
2. Note which processes only publish, validate or collect values; they rarely deserve a station.
3. Find the real joins: processes that consume several upstream outputs, and "gate" or
   "done marker" channels that make the final delivery wait for several branches.

## Choose stages (sections)

- Aim for 6-10 sections of 2-5 stations each; one stage per coherent unit of work
  (setup, peak sets, counts, differential, visualization, downstream branches, delivery).
- Do not mix a stage's own steps with branch hand-offs: a section where parallel lines
  only meet at the end should be split so lines pass through unrelated stations nowhere
  (a combined delivery section had branch lines crossing the preparation stations; splitting
  "preparation" from "delivery" fixed it).
- Feeder steps that join the trunk mid-section (a mapping table feeding a merge) can stay
  in the section; they draw as short side branches.

## Choose lines

- One line per parallel branch or optional configuration that the reader needs to follow
  (core path, optional conversion branch, each downstream analysis). Up to five lines stayed
  readable here; the nf-core rnaseq gallery map uses six.
- Lines that run together share edges; list all of them on the edge (`"deeptools, motif, gsea"`).
- A branch that rejoins a later stage needs a cross edge from its last station to the
  joining station. Omitting it hides a real dependency; the original attempt dropped the
  branch-to-delivery edges and had to restore them.

## Choose labels

- One or two words, no process prefixes or verbs that add nothing: "Prepare reproducible
  input" becomes "Prepare input". Shorter labels let nf-metro pack stations closer: the
  best clean layout went from at least 3.85:1 to 2.7-3.2:1 wide.
- Disambiguate only where lines share a section (for example "Motif setup", "GSEA setup").

## Several parallel analyses after a shared stage: one rails section

When three or more analyses all start from the same stage (tracks and signal comparison, peak calling and
FRiP, optional QC; or deepTools, motif and GSEA), do not give each its own section. Several bundles leaving
one section toward different sections ran collinear and nf-metro aborted or drew the map "visibly broken"
in both worked examples. Put the analyses in ONE section instead: a shared anchor station (empty label)
first, then one rail (a chain of stations) per analysis, each carrying its own line; a mid-rail join (for
example a spike-scaled track joining the signal-comparison rail) is a station fed by two lines. Send the
upstream stage into the anchor with one bundled edge and let every rail end feed the delivery section.
The second worked example (`assets/example-peakqc-spec.json`) went from eight sections with no clean layout to
five sections with usable layouts this way.

## Forks, joins and anchors

- A single station fanning out into several lines aborted nf-metro's automatic layout.
  Start the branches from a shared anchor station (empty label) inside the section that
  receives them, and send one bundled edge into it (`-->|a, b, c|`).
- Let lines rejoin only in the last section.

## What to leave out and what to disclose

Merge or drop channel plumbing, collectors and publish steps; say so. State every
simplification in the final report: merged stations, shortened labels, shared anchors,
steps drawn in sequence that actually run in parallel. A diagram that silently hides a
dependency is worse than a busier one.

## Optional: dump the DAG to cross-check

```bash
cd <SCRATCH> && PATH=<JAVA17_ENV>/bin:$PATH JAVA_HOME=<JAVA17_ENV> \
  nextflow run <PIPELINE>/main.nf -preview -with-dag dag.mmd -work-dir <SCRATCH>/work <required parameters>
```

Run from a scratch directory so `.nextflow/` and `work/` stay out of the repository. The
pipeline may refuse to start without its required inputs even in preview; use a minimal
valid config from the pipeline's own generator. Nextflow 25.x needs Java 17+ (the system
Java 1.8 failed). Use the dump only to check dependencies; do not render it directly.
