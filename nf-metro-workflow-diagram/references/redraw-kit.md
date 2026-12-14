# Redraw kit

Every delivered map is specific to one pipeline, and pipelines change. Deliver, next to the images, a
small kit that redraws the same map without this skill, so the user or their AI agent can regenerate it
after the pipeline is updated.

## Contents

- When to create it
- Command
- What goes into the kit README
- Redrawing later

## When to create it

By default, for every finished map. Skip only when the user declines or the map was a throw-away sketch.
Do not ship a hand-drawn SVG fallback script: each pipeline needs a different one.

## Command

```bash
python scripts/make_redraw_kit.py --spec <OUT>/diagram-spec.json --placement <OUT>/placement.json \
  --outDir <OUT> --pipelineName "<pipeline name>" --readmeExtra <OUT>/kit-notes.md --skillVersion <VERSION>
```

It creates `<OUT>/redraw_kit/` with `diagram-spec.json`, `placement.json`, `redraw.sh`, `scripts/`
(`nfm_build.py`, `nfm_render.py`, `nfm_sweep.py`), `requirements.txt`, `python-requirement.txt`,
`README.md` and `kit.json` (spec and placement hashes, nf-metro pin, skill version, time). It validates the
spec first (no island sections) and refuses to overwrite an existing kit unless `--overwrite` is given.
The placement is the one of the delivered layout (for a sweep winner, `best/rankN.placement.json`).

## What goes into the kit README

Pass `--readmeExtra` a markdown file with what a future reader needs and cannot guess:

- a table mapping every station to the pipeline process(es) it stands for;
- the simplifications made (merged stations, shortened labels, shared anchors, optional or default-off
  branches drawn always, dependencies not drawn);
- the layout warnings that remain in the delivered render and the sweep parameters used.

## Redrawing later

`./redraw.sh` rebuilds and renders with the stored placement. After adding or removing sections, run
`./redraw.sh --sweep`, view `sweep/best/rank*.png`, copy the chosen placement over `placement.json`, and
rerun `./redraw.sh`. The kit needs Python 3.11+ and installs nf-metro 2.1.0 into `.venv` on first use.
Tell the user where the kit is and that the map must be inspected after every redraw.
