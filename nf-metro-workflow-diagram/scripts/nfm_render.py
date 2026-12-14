#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: nfm_render.py
# Description:
# Render an nf-metro .mmd to SVG/PNG/HTML and summarize layout warnings.
# Part of the CAB-aiSkills `nf-metro-workflow-diagram` skill; copied unchanged into redraw kits.
#########################################################################
"""Render an nf-metro ``.mmd`` to SVG/PNG/HTML and summarize layout warnings.

nf-metro can print warnings and still write a file, abort with no file, or write
a file it calls "visibly broken". This wrapper records which of those happened
for every format so an agent never ships an unchecked render.

Usage:
  nfm_render.py MAP.mmd OUT_PREFIX [--formats svg png html] [--mode light|dark]
                [--fontScale 1.3] [--strokeScale 1.3] [--scale 2]
                [--nfMetro nf-metro] [--extra "--legend bl"]

Writes OUT_PREFIX.<fmt> plus OUT_PREFIX.render.json. Exit 0 when every requested
format was written and none is flagged broken; 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import re
import shlex
import struct
import subprocess
import sys
from pathlib import Path

GUARD_RE = re.compile(r"^    \[([^\]]+)\] (.*)$")
MORE_RE = re.compile(r"\(\+(\d+) more\)")


def summarize(text: str) -> dict:
    """Parse nf-metro stderr/stdout into counts a script can act on."""
    guards = []
    notes = []
    for line in text.splitlines():
        match = GUARD_RE.match(line)
        if match:
            more = MORE_RE.search(line)
            guards.append({"tag": match.group(1), "extra": int(more.group(1)) if more else 0})
        elif line.startswith("  - "):
            notes.append(line[4:].strip())
    errors = [line for line in text.splitlines() if line.startswith("Error:")]
    return {
        "guardCount": sum(1 + g["extra"] for g in guards),
        "guardTags": sorted({g["tag"] for g in guards}),
        "notes": notes[:12],
        "errors": [e[:300] for e in errors],
        "brokenFlag": "visibly broken" in text,
    }


def pngSize(path: Path) -> tuple[int, int] | None:
    try:
        header = path.read_bytes()[:24]
        return struct.unpack(">II", header[16:24])
    except (OSError, struct.error):
        return None


def renderOne(args, fmt: str, prefix: Path) -> dict:
    target = Path(f"{prefix}.{fmt}")
    command = [args.nfMetro, "render", str(args.mmd), "-o", str(target),
               "--mode", args.mode, "--font-scale", str(args.fontScale), "--stroke-scale", str(args.strokeScale)]
    if fmt == "png":
        command += ["--scale", str(args.scale)]
    if fmt == "html":
        command += ["--format", "html"]
    if args.extra:
        command += shlex.split(args.extra)
    target.unlink(missing_ok=True)
    result = subprocess.run(command, capture_output=True, text=True, timeout=args.timeout)
    text = result.stdout + result.stderr
    info = summarize(text)
    info.update({"format": fmt, "exitCode": result.returncode, "written": target.exists(),
                 "command": " ".join(shlex.quote(c) for c in command)})
    if fmt == "png" and target.exists():
        size = pngSize(target)
        if size:
            info["pixels"] = list(size)
            info["aspect"] = round(size[0] / size[1], 2)
    return info


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mmd", type=Path)
    parser.add_argument("outPrefix", type=Path)
    parser.add_argument("--formats", nargs="+", default=["svg", "png"], choices=["svg", "png", "html"])
    parser.add_argument("--mode", default="light", choices=["light", "dark"])
    parser.add_argument("--fontScale", type=float, default=1.3)
    parser.add_argument("--strokeScale", type=float, default=1.3)
    parser.add_argument("--scale", type=float, default=2.0, help="PNG pixel multiplier")
    parser.add_argument("--nfMetro", default="nf-metro")
    parser.add_argument("--extra", default="", help="extra nf-metro render flags, quoted as one string")
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args(argv)
    args.outPrefix.parent.mkdir(parents=True, exist_ok=True)
    results = [renderOne(args, fmt, args.outPrefix) for fmt in args.formats]
    summary = {"input": str(args.mmd), "results": results}
    Path(f"{args.outPrefix}.render.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    bad = False
    for item in results:
        state = "ok" if item["written"] and not item["brokenFlag"] and item["exitCode"] == 0 else "PROBLEM"
        bad |= state != "ok"
        extra = f" aspect={item['aspect']}" if "aspect" in item else ""
        print(f"{item['format']:4s} {state} exit={item['exitCode']} guards={item['guardCount']} "
              f"broken={item['brokenFlag']}{extra}")
        for message in item["errors"]:
            print(f"     {message}")
    return 1 if bad else 0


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
