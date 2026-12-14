#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: nfm_sweep.py
# Description:
# Search section placements for an nf-metro map and rank the renders.
# Part of the CAB-aiSkills `nf-metro-workflow-diagram` skill; copied unchanged into redraw kits.
#########################################################################
"""Search section placements for an nf-metro map and rank the renders.

nf-metro's automatic layout often aborts or draws spirals for pipelines with
fan-outs. Pinning sections to grid cells with derived entry/exit hints fixes
most of that, but the best placement is not obvious. This tool renders many
placements in parallel and ranks them by (renders ok, not "visibly broken",
fewest guard warnings, aspect ratio closest to a target).

Usage:
  nfm_sweep.py SPEC.json --outDir DIR --cols 4 --rows 3 [--samples 3000]
               [--workers 16] [--targetAspect 1.8] [--top 8] [--seed 1] [--previewTop 4]

Sections listed in the spec's ``fixedCells`` keep their cell; ``stacked`` groups
share one cell. Writes DIR/results.json, DIR/ranking.md (ranking, cells and the failure
categories seen) and, for the top candidates, DIR/best/rankN.mmd plus
rankN.placement.json (rebuild with nfm_build.py --placement). ``--previewTop N`` also
renders light-mode PNG previews of the first N candidates (rankN.png): LOOK at them, because
the warning count alone can rank a visually poor layout first (sections in distant corners,
long loops).
"""
from __future__ import annotations

import argparse
import itertools
import json
import random
import re
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nfm_build as build  # noqa: E402
import nfm_render as render  # noqa: E402


def unitsOf(spec: dict) -> tuple[list[list[str]], dict[int, tuple[int, int]]]:
    """Group sections into placement units (a stacked group is one unit)."""
    grouped: dict[str, list[str]] = {}
    for group in spec.get("stacked", []):
        for sid in group:
            grouped[sid] = group
    seen: set[str] = set()
    units: list[list[str]] = []
    for section in spec["sections"]:
        sid = section["id"]
        if sid in seen:
            continue
        members = grouped.get(sid, [sid])
        seen.update(members)
        units.append(list(members))
    fixed = {}
    for index, members in enumerate(units):
        for sid in members:
            if sid in spec.get("fixedCells", {}):
                fixed[index] = tuple(spec["fixedCells"][sid])
    return units, fixed


def candidatePlacements(spec: dict, cols: int, rows: int, samples: int, seed: int):
    units, fixed = unitsOf(spec)
    freeIndexes = [i for i in range(len(units)) if i not in fixed]
    taken = set(fixed.values())
    cells = [(c, r) for r in range(rows) for c in range(cols) if (c, r) not in taken]
    if len(cells) < len(freeIndexes):
        raise SystemExit(f"grid {cols}x{rows} has too few free cells for {len(freeIndexes)} free sections")
    total = 1
    for k in range(len(freeIndexes)):
        total *= len(cells) - k
    rng = random.Random(seed)
    if total <= samples:
        chosen = itertools.permutations(cells, len(freeIndexes))
    else:
        def sampler():
            seenKeys = set()
            for _ in range(samples * 4):
                pick = tuple(rng.sample(cells, len(freeIndexes)))
                if pick not in seenKeys:
                    seenKeys.add(pick)
                    yield pick
                if len(seenKeys) >= samples:
                    break
        chosen = sampler()
    for pick in chosen:
        placement: dict[str, tuple[int, int]] = {}
        for index, cell in fixed.items():
            for sid in units[index]:
                placement[sid] = cell
        for index, cell in zip(freeIndexes, pick):
            for sid in units[index]:
                placement[sid] = cell
        yield placement


def failureCategory(error: str, ok: bool, broken: bool) -> str:
    """Normalize a candidate's outcome into a short category for the failure summary."""
    if ok and broken:
        return "rendered but visibly broken"
    if ok:
        return "usable"
    text = re.sub(r"^Error:\s*", "", error or "no error text")
    text = re.sub(r"\S+\.mmd:\s*", "", text)  # drop the candidate path
    text = re.sub(r"[0-9.]+", "N", re.sub(r"'[^']*'", "'X'", text))
    return text[:100].strip()


def previewCandidate(source: Path, target: Path, args) -> bool:
    """Render a light-mode PNG preview of a candidate; return True when it was written."""
    command = [args.nfMetro, "render", str(source), "-o", str(target), "--scale", "1.5", "--mode", "light",
               "--font-scale", str(args.fontScale), "--stroke-scale", str(args.strokeScale)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=args.timeout)
    return result.returncode == 0 and target.exists()


def runCandidate(job):
    name, mmdPath, args = job
    png = mmdPath.with_suffix(".png")
    command = [args.nfMetro, "render", str(mmdPath), "-o", str(png), "--scale", "1",
               "--mode", "light", "--font-scale", str(args.fontScale), "--stroke-scale", str(args.strokeScale)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=args.timeout)
    except subprocess.TimeoutExpired:
        return {"name": name, "ok": False, "broken": False, "issues": 99, "aspect": None, "error": "timeout"}
    text = result.stdout + result.stderr
    info = render.summarize(text)
    ok = result.returncode == 0 and png.exists()
    aspect = None
    if ok:
        size = render.pngSize(png)
        aspect = round(size[0] / size[1], 3) if size else None
    png.unlink(missing_ok=True)
    return {"name": name, "ok": ok, "broken": info["brokenFlag"], "issues": info["guardCount"],
            "tags": info["guardTags"], "aspect": aspect, "error": (info["errors"] or [""])[0][-160:]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec")
    parser.add_argument("--outDir", required=True, type=Path)
    parser.add_argument("--cols", type=int, default=4)
    parser.add_argument("--rows", type=int, default=3)
    parser.add_argument("--samples", type=int, default=3000)
    parser.add_argument("--hintModes", nargs="+", default=["lr", "serp"], choices=["lr", "serp"])
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--targetAspect", type=float, default=1.8)
    parser.add_argument("--top", type=int, default=8)
    parser.add_argument("--previewTop", type=int, default=0, help="render PNG previews of the first N ranked candidates")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--nfMetro", default="nf-metro")
    parser.add_argument("--fontScale", type=float, default=1.3)
    parser.add_argument("--strokeScale", type=float, default=1.3)
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args(argv)
    spec = build.loadSpec(args.spec)
    errors, _ = build.validateSpec(spec)
    if errors:
        print("\n".join(f"error: {e}" for e in errors), file=sys.stderr)
        return 2
    candDir = args.outDir / "candidates"
    candDir.mkdir(parents=True, exist_ok=True)
    jobs, meta = [], {}
    skipped = 0
    for index, placement in enumerate(candidatePlacements(spec, args.cols, args.rows, args.samples, args.seed)):
        for mode in args.hintModes:
            text = build.buildMmd(spec, placement, mode)
            if text is None:
                skipped += 1
                continue
            name = f"{mode}{index}"
            path = candDir / f"{name}.mmd"
            path.write_text(text, encoding="utf-8")
            jobs.append((name, path, args))
            meta[name] = {"hintMode": mode, "cells": {k: list(v) for k, v in placement.items()}}
    print(f"{len(jobs)} candidate maps written ({skipped} placements skipped early: same-row edge against the flow); "
          f"rendering with {args.workers} workers", flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(runCandidate, jobs))
    for item in results:
        item.update(meta[item["name"]])
    good = [r for r in results if r["ok"] and not r["broken"]]
    good.sort(key=lambda r: (r["issues"], abs((r["aspect"] or 99) - args.targetAspect)))
    (args.outDir / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    bestDir = args.outDir / "best"
    bestDir.mkdir(exist_ok=True)
    lines = ["| rank | candidate | issues | aspect | hint mode | cells |", "|---|---|---|---|---|---|"]
    for rank, item in enumerate(good[: args.top], 1):
        source = candDir / f"{item['name']}.mmd"
        (bestDir / f"rank{rank}.mmd").write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        (bestDir / f"rank{rank}.placement.json").write_text(
            json.dumps({"hintMode": item["hintMode"], "cells": item["cells"]}, indent=2), encoding="utf-8")
        cells = " ".join(f"{sid}({c[0]},{c[1]})" for sid, c in item["cells"].items())
        lines.append(f"| {rank} | {item['name']} | {item['issues']} | {item['aspect']} | {item['hintMode']} | {cells} |")
    categories: dict[str, list[str]] = {}
    for item in results:
        categories.setdefault(failureCategory(item.get("error", ""), item["ok"], item["broken"]), []).append(item["name"])
    summary = ["", "Outcome categories (count, example candidate):"]
    for category, names in sorted(categories.items(), key=lambda kv: -len(kv[1]))[:8]:
        summary.append(f"- {len(names)} x {category} (e.g. {names[0]})")
    (args.outDir / "ranking.md").write_text("\n".join(lines + summary) + "\n", encoding="utf-8")
    for rank in range(1, min(args.previewTop, len(good)) + 1):
        previewCandidate(bestDir / f"rank{rank}.mmd", bestDir / f"rank{rank}.png", args)
    clean = sum(1 for r in good if r["issues"] == 0)
    print(f"{len(results)} rendered, {len(good)} usable (not aborted, not broken), {clean} with zero warnings")
    print("\n".join(lines + summary))
    if args.previewTop:
        print(f"previews: {bestDir}/rank1..{min(args.previewTop, len(good))}.png - view them before choosing")
    if not good:
        print("no usable layout: simplify the diagram (merge stations, fewer lines, fewer fan-outs) and retry",
              file=sys.stderr)
        return 1
    return 0


def maybeBootstrap() -> None:
    """Switch to the skill's persistent nf-metro venv when run from the skill folder.

    ``skill_env.py`` exists only inside the skill package; in a redraw kit (which manages its
    own ``.venv`` through ``redraw.sh``) the import fails and the current interpreter is used.
    """
    try:
        from skill_env import bootstrap  # noqa: PLC0415
    except ImportError:
        return
    bootstrap()


if __name__ == "__main__":
    maybeBootstrap()
    sys.exit(main())
