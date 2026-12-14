# Layout playbook

What was learned about getting nf-metro 2.1.0 to lay out a map with a trunk and several
parallel branches. Read this before changing hints or running a sweep.

## Contents

- Decision order
- Hint semantics
- Derived hints and the two modes
- Running the sweep
- Reading the ranking
- Rendering for slides
- Dead ends

## Decision order

1. Build the unpinned map and render it. Keep it only if it renders with zero warnings
   (small linear pipelines usually do).
2. If it aborts, draws spirals or warns, pin sections to a grid (`%%metro grid:`) with
   derived `entry:`/`exit:` hints and sweep placements.
3. If every candidate is broken or too wide: read the failure categories the sweep prints. Routing
   aborts and "visibly broken" renders mean the topology is too tangled: put parallel analyses that
   start from one stage into ONE section with a rail per analysis, shorten labels, split sections
   where lines only meet at the end, add a grid column or row, or reduce lines and fan-outs.
4. Only then consider a hand-placed fallback (with user approval).

## Hint semantics

- `%%metro grid: a,b | col,row` pins sections; comma-joined ids share one cell and stack
  top to bottom.
- `%%metro entry: left | l1, l2` / `%%metro exit: bottom | l1` declare which lines cross which
  side. nf-metro may keep only one entry side per section and drop the rest ("entry hints name
  multiple sides; keeping LEFT"); this happened with and without a grid, although gallery
  examples show several sides. Always check the picture of a candidate that triggered it.
- `%%metro direction: RL` (or `TB`) must be written inside the subgraph, not at top level.
- A same-row edge that runs against the row's flow is an error ("feeds ... backward against
  its LR flow in the same row"): use `direction: RL` for that row or move the section to a
  different row.
- Sections flow left to right by default.

## Derived hints and the two modes

`nfm_build.py` derives hints from relative cells so nothing is tuned by hand:

- neighbour to the right: exit `right`, entry `left`;
- same column, below: exit `bottom`, entry `top`;
- `lr` mode: every section flows left to right; edges to a column further left leave through the bottom;
- `serp` mode: odd rows flow right to left (those sections get `direction: RL`); a same-row edge that
  runs against the row's direction makes the placement invalid and it is skipped.

## Running the sweep

```bash
python scripts/nfm_sweep.py SPEC.json --outDir OUT/sweep --cols 4 --rows 3 --samples 3000 --workers 16
```

- Put the trunk in `fixedCells` (and `stacked` for sections sharing a cell) so the search only
  places the remaining sections. In the worked example (five free sections, 4x3 grid) 600 samples
  already found zero-warning layouts; the default is 3000. Renders take under a second each; use
  many workers.
- Keep at least four columns for the fan-out sections: restricting them to three columns made
  every candidate "visibly broken" in the worked example.
- Placements that put a section to the left of its source in the same row cannot be routed; the
  builder skips them before rendering (the sweep prints how many).
- Use `--previewTop 4` to get `best/rankN.png` previews, and read the "Outcome categories" at the end of
  `ranking.md` (counts of usable, visibly broken, and each abort message).
- Rebuild a winner with `nfm_build.py SPEC OUT/map.mmd --placement OUT/sweep/best/rank1.placement.json`.

## Reading the ranking

Candidates rank by: rendered without abort, not flagged "visibly broken", fewest guard issues,
aspect ratio closest to `--targetAspect` (default 1.8). Guard issues are the sum of 1+N over
every warning line ("(+N more)" hides repeats). Zero issues is not always the most compact
layout: in the worked example the clean layouts were 3.2:1, a 2.3:1 layout carried four
issues, and the compact 2.65:1 layout had a dangling stub. Look at the top three images before choosing,
and report the trade-off. The warning count can also rank a visually poor layout first (in a second
pipeline the best-ranked layout put preprocessing and delivery in opposite corners with long loops);
prefer layouts where the trunk sections sit on one row in flow order, and a loop back to the left for
the last section is fine. An automatic detour-length score (to rank loops and zigzags) was suggested but
has not been tested; until it is, the preview check stays manual. If the top candidates are poor, pin only the first two or three trunk
sections in `fixedCells` and sweep again; pinning too many (a full four-section trunk row) left no usable
layout in that pipeline.

## Rendering for slides

```bash
python scripts/nfm_render.py OUT/map.mmd OUT/map --formats svg png html --mode light
```

`--mode light --font-scale 1.3 --stroke-scale 1.3` gave readable output; PNG uses `--scale 2`.
The wrapper writes `OUT/map.render.json` with per-format exit status, warning counts, the
broken flag and aspect ratio; do not ship a format that is missing or flagged.

## Dead ends

Several bundles that leave one section toward different sections run collinear and render "visibly
broken"; limiting a through-line to its own branch did not fix it, and neither did a shared anchor alone.
Merging the parallel analyses into one rails section did. These also did not help on a single station that
forks into a core line plus several branch lines:
line spread `rails` or `centered`, `diamond_style: symmetric`, reordering line declarations,
and `fold_threshold` (the render size did not change). A shared anchor station plus grid pinning
did.
