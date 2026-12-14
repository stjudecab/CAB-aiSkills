#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: make_redraw_kit.py
# Description:
# Write a self-contained redraw kit next to a delivered workflow map.
# Part of the CAB-aiSkills `nf-metro-workflow-diagram` skill; copied unchanged into redraw kits.
#########################################################################
"""Write a self-contained "redraw kit" next to a delivered workflow map.

The kit lets a user (or their AI agent) redraw the map after the pipeline changes, without this
skill: the pipeline-specific diagram spec and placement, the three helper scripts, the pinned
requirements and a one-command ``redraw.sh``.

Usage:
  make_redraw_kit.py --spec SPEC.json --placement PLACEMENT.json --outDir DIR
                     [--pipelineName NAME] [--readmeExtra NOTES.md] [--skillVersion X.Y.Z]

Creates DIR/redraw_kit/ and refuses to overwrite an existing one unless --overwrite is given.
Exit codes: 0 ok, 2 invalid input or existing kit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = ["nfm_build.py", "nfm_render.py", "nfm_sweep.py"]
NF_METRO_PIN = "nf-metro==2.1.0"
PYTHON_REQUIREMENT = ">=3.11"

REDRAW_SH = """#!/usr/bin/env bash
# Redraw the {name} workflow map from diagram-spec.json and placement.json.
# Usage: ./redraw.sh            rebuild and render with the stored placement
#        ./redraw.sh --sweep    search new placements (use after adding or removing sections), then
#                               look at sweep/best/rank*.png and copy a chosen sweep/best/rankN.placement.json
#                               over placement.json before running ./redraw.sh again
# Environment: PYTHON (default python3.11; needs >= 3.11), NFM_VENV (default ./.venv).
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="${{PYTHON:-python3.11}}"
VENV="${{NFM_VENV:-.venv}}"
if [ ! -x "$VENV/bin/nf-metro" ]; then
  "$PYTHON" -m venv "$VENV"
  "$VENV/bin/python" -m pip install -q -r requirements.txt
fi
export PATH="$VENV/bin:$PATH"
python scripts/nfm_build.py diagram-spec.json --check
if [ "${{1:-}}" = "--sweep" ]; then
  python scripts/nfm_sweep.py diagram-spec.json --outDir sweep --cols 4 --rows 3 --samples 3000 \\
    --workers "${{NFM_WORKERS:-8}}" --previewTop 4
  exit 0
fi
mkdir -p output
python scripts/nfm_build.py diagram-spec.json output/{prefix}.mmd --placement placement.json
python scripts/nfm_render.py output/{prefix}.mmd output/{prefix} --formats svg png html --mode light
echo "wrote output/{prefix}.svg .png .html - open the PNG and check it before using it"
"""

README_MD = """# Redraw kit: {name}

Regenerates the {name} workflow map (nf-metro {pin}) without the skill that produced it.

## Contents

| File | Purpose |
|---|---|
| `diagram-spec.json` | stages (sections), stations, lines and edges; edit this when the pipeline changes |
| `placement.json` | grid cell of every section (and the hint mode) chosen for the delivered layout |
| `redraw.sh` | rebuild and render (`./redraw.sh`), or search new placements (`./redraw.sh --sweep`) |
| `scripts/` | `nfm_build.py` (spec to .mmd), `nfm_render.py` (render with warning capture), `nfm_sweep.py` (placement search) |
| `requirements.txt`, `python-requirement.txt` | pinned `{pin}`, Python {python} |
| `kit.json` | provenance: spec hash, versions, creation time |

## Redrawing after the pipeline changed

1. Edit `diagram-spec.json`: add, remove or rename stations; keep every stage hand-off in `crossEdges`;
   keep labels to one or two words. Run `python scripts/nfm_build.py diagram-spec.json --check`.
2. Run `./redraw.sh`. If you only renamed or added stations inside existing sections, the stored
   placement still works.
3. If you added or removed sections, or the render aborts or looks wrong, run `./redraw.sh --sweep`,
   open `sweep/best/rank1.png` .. `rank4.png`, prefer a layout with the trunk on one row in flow order,
   copy the chosen `sweep/best/rankN.placement.json` over `placement.json`, and run `./redraw.sh`.
4. Always open the PNG: warning counts do not catch every defect (unconnected sections, labels on lines).

The delivered map's layout warnings and the simplifications made when drawing are described in the
results folder's README.
{extra}"""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--placement", required=True, type=Path)
    parser.add_argument("--outDir", required=True, type=Path)
    parser.add_argument("--pipelineName", default=None, help="human-readable name (default: spec title)")
    parser.add_argument("--readmeExtra", type=Path, default=None, help="markdown appended to the kit README")
    parser.add_argument("--skillVersion", default="unknown")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args(argv)

    for path in (args.spec, args.placement):
        if not path.is_file():
            print(f"error: not a file: {path}", file=sys.stderr)
            return 2
    sys.path.insert(0, str(HERE))
    import nfm_build as build  # noqa: E402

    spec = build.loadSpec(args.spec)
    errors, _ = build.validateSpec(spec)
    placement = json.loads(args.placement.read_text(encoding="utf-8"))
    sections = {section["id"] for section in spec["sections"]}
    missing = sorted(sections - set(build.expandCells(spec, {k: tuple(v) for k, v in placement["cells"].items()})))
    if missing:
        errors.append(f"placement lacks cells for sections: {', '.join(missing)}")
    if errors:
        print("\n".join(f"error: {e}" for e in errors), file=sys.stderr)
        return 2
    kit = args.outDir / "redraw_kit"
    if kit.exists() and not args.overwrite:
        print(f"error: {kit} exists; pass --overwrite to replace it", file=sys.stderr)
        return 2
    if kit.exists():
        shutil.rmtree(kit)
    (kit / "scripts").mkdir(parents=True)
    name = args.pipelineName or spec.get("title", "workflow").replace(" workflow", "")
    prefix = "".join(c if c.isalnum() or c in "-_" else "_" for c in name).strip("_") or "workflow"
    shutil.copy2(args.spec, kit / "diagram-spec.json")
    shutil.copy2(args.placement, kit / "placement.json")
    for script in SCRIPTS:
        shutil.copy2(HERE / script, kit / "scripts" / script)
    (kit / "requirements.txt").write_text(NF_METRO_PIN + "\n", encoding="utf-8")
    (kit / "python-requirement.txt").write_text(PYTHON_REQUIREMENT + "\n", encoding="utf-8")
    script = kit / "redraw.sh"
    script.write_text(REDRAW_SH.format(name=name, prefix=prefix), encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP)
    extra = ""
    if args.readmeExtra:
        extra = "\n" + args.readmeExtra.read_text(encoding="utf-8").rstrip() + "\n"
    (kit / "README.md").write_text(README_MD.format(name=name, pin=NF_METRO_PIN, python=PYTHON_REQUIREMENT, extra=extra), encoding="utf-8")
    (kit / "kit.json").write_text(json.dumps({
        "pipelineName": name, "createdUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "skill": "nf-metro-workflow-diagram", "skillVersion": args.skillVersion, "nfMetro": NF_METRO_PIN,
        "specSha256": sha256(args.spec), "placementSha256": sha256(args.placement),
        "hintMode": placement.get("hintMode", "lr")}, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {kit}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
