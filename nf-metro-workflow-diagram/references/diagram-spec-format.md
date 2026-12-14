# Diagram spec format

The JSON spec is the single source of truth for the map. `scripts/nfm_build.py`
turns it into nf-metro source; never hand-edit the generated `.mmd` (a hand rewrite
once dropped the edges between sections and left whole sections floating).

## Contents

- Minimal example
- Fields
- Rules enforced by `--check`
- Placement file

## Minimal example

```json
{
  "title": "my_pipeline workflow",
  "lines": [{"id": "main", "name": "Main", "color": "#2db572"},
            {"id": "alt", "name": "Optional branch", "color": "#3b82f6"}],
  "sections": [
    {"id": "s_in", "title": "Input", "stations": [{"id": "read", "label": "Read"}, {"id": "trim", "label": "Trim"}],
     "edges": [["read", "main, alt", "trim"]]},
    {"id": "s_out", "title": "Output", "stations": [{"id": "report", "label": "Report"}],
     "edges": []}
  ],
  "crossEdges": [["trim", "main, alt", "report"]]
}
```

A full worked example (nine sections, five lines, 41 stations) is in
`assets/example-diffpeak-spec.json`; its placement is `assets/example-diffpeak-placement.json` and the
generated source is `assets/example-diffpeak-map.mmd`. A second example for a pipeline with three parallel
analyses (one rails section, four lines, five sections) is `assets/example-peakqc-spec.json` with
`assets/example-peakqc-placement.json` and `assets/example-peakqc-map.mmd`.

## Fields

| Field | Meaning |
|---|---|
| `title`, `style` (default `nfcore`), `legend` (default `bl`) | map header and legend position |
| `lineOrder` | `span` (default) or `definition` |
| `directives` | extra global lines written as `%%metro <text>`, e.g. `"line_spread: centered"` |
| `lines[]` | `id` (identifier), `name` (legend text), `color` (`#RRGGBB`); one line per parallel branch or configuration |
| `sections[]` | `id`, `title`, `stations[]` (`id`, `label`), `edges[]`, optional `hints[]` |
| `sections[].edges` | `[source, lines, target]` inside the section; `lines` is `"a, b"` or a list |
| `crossEdges` | `[source, lines, target]` between stations of different sections: every stage hand-off |
| `stacked` | groups of section ids sharing one grid cell, flowing top to bottom |
| `fixedCells` | `{section: [col, row]}` cells the sweep must keep (the trunk) |
| `sections[].hints` | raw `entry:`/`exit:`/`direction:` lines, used only when no placement is given |

## Rules enforced by `nfm_build.py --check`

- Line, section and station ids are identifiers and unique (stations unique across sections).
- Labels contain none of `[ ] ( ) |` or a double quote; an empty label makes an
  anchor station (drawn as a bare junction) for forks, joins and termini.
- Every edge lists at least one declared line; nf-metro rejects edges with no line and
  ignores chained edges, so the builder always writes one edge per line.
- Edges inside a section connect that section's stations; stage hand-offs go in `crossEdges`.
- No island sections: every section must be connected to the others through `crossEdges`.
- A station without any edge is reported as a warning.

## Placement file

`nfm_sweep.py` writes `best/rankN.placement.json`; `nfm_build.py --placement` consumes it:

```json
{"hintMode": "lr", "cells": {"s_in": [0, 0], "s_out": [1, 0]}}
```

`hintMode` is `lr` (all sections flow left to right) or `serp` (odd rows flow right to
left). Stacked sections share the cell of the first listed member.
