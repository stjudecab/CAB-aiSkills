# Troubleshooting

## Contents

- Messages and fixes
- Visual defects the warning counts miss

## Messages and fixes

| Message or symptom | Cause | Fix |
|---|---|---|
| `Every edge must specify which line(s) it belongs to` / "Ignored unrecognised line" | chained edges (`a --> b --> c`) or edges without `-->|line|` | build with `nfm_build.py`, which writes one labelled edge per line |
| sections float unconnected in the picture | cross-section edges missing | `nfm_build.py --check` reports "island"; add the stage hand-off edges |
| `render aborted: a routing handler produced defective bundle curves` | fan-out or bundle the router cannot lay out | pin sections on a grid and sweep; use a shared anchor for forks |
| `planned fan ...` or `envelope settlement changed route topology` | same: several lines forking from one station, or an explicit bottom exit combined with branch edges into a neighbouring section | sweep placements; change cells rather than adding hints by hand |
| `feeds ... backward against its LR flow in the same row` | same-row edge against the flow | `serp` hint mode (odd rows RL) or move the section to another row |
| `entry hints name multiple sides; keeping LEFT` | nf-metro keeps one entry side per section and drops the others (seen with and without a grid) | check the picture; prefer placements where all lines enter one side, or let the sweep rank the result |
| `%%metro direction: must appear inside a subgraph` | directive written at top level | put it inside the section |
| `collinear overlay` / `fused co-travelling lines` | distinct lines drawn on one track | change the placement or hint mode; lines listed together on an edge are drawn as parallel tracks, distinct routes can still coincide |
| `route hanging in open space` | a line stub starts beside a port | prefer another placement; note it in the report if kept |
| `crosses non-consumer station` | branch lines pass through stations that do not use them | split the section so lines only meet in the last one |
| `visibly broken` | Tier-A layout invariants violated; very often several bundles leave one section toward different sections and run collinear | do not ship; pick another candidate, or merge the parallel analyses into one rails section |
| `section ... carrier ... has an empty lane gap` | seen on an unpinned layout of a diamond whose lines start mid-section | sweep placements; if every candidate still fails, simplify the lines on that diamond |
| `convergence system route-system ...` | one station sends two lines to different stations of a neighbouring section | put those targets in one section with an anchor and rails, or sweep placements |
| `unregistered compatibility reason exit-turn-plan ...` or `bridge gap ... interchanges must not be bridged` | a placement nf-metro cannot draw | skip that candidate; it is not a spec error |
| `ERROR: versionCommand is not represented in the source command` (recorder) | the version command text is not in the recorded command | capture versions with `bash -o pipefail -c 'tool --version > "$1"' _ <file>` and pass `--versionCommand 'tool --version'` |
| `Summary input was not declared on a recorder command` (recorder) | an input in the run summary was never passed as `--consumes` | declare every input with `--consumes` on the command that read it |
| PNG export aborts but an SVG written earlier succeeded | the two renders used different flags (scaled fonts and strokes change the geometry and can trigger a layout guard) | render every format with identical flags via `nfm_render.py`; if one aborts, pick another candidate |
| Nextflow `Cannot find Java or it's a wrong version` | Java older than 17 | use a Java 17+ environment (set `PATH` and `JAVA_HOME`) |
| `Missing required parameter` in preview | the pipeline validates inputs before preview | pass a minimal valid config from the pipeline's own generator |
| `python3: ... capture_output` TypeError | host default python is 3.6 | run the scripts through `bash scripts/run_with_skill_env.sh` (Python 3.11+ venv) |

## Visual defects the warning counts miss

Always open the PNG: labels sitting on a line bundle, sections joined only by a long detour
that crosses the whole map, a large empty quadrant, branch outputs that no longer reach the
delivery stage. Fix by shortening labels, moving a section next to the one it feeds, or
splitting a section, then rebuild and re-render.
