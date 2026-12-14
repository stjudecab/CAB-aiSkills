#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: nfm_build.py
# Description:
# Build an nf-metro .mmd map from a JSON diagram spec (validation, grid hints).
# Part of the CAB-aiSkills `nf-metro-workflow-diagram` skill; copied unchanged into redraw kits.
#########################################################################
"""Build an nf-metro ``.mmd`` map from a JSON diagram spec.

The spec describes lines, sections, stations and per-line edges once. This tool
validates it (including "island" sections that nothing connects), derives the
``%%metro entry:/exit:/direction:`` hints that nf-metro needs when sections are
pinned to a grid, and writes the Mermaid-style source.

Usage:
  nfm_build.py SPEC.json OUT.mmd [--placement PLACEMENT.json] [--hintMode lr|serp]
  nfm_build.py SPEC.json --check

Exit codes: 0 ok, 2 invalid spec or placement.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
BAD_LABEL_CHARS = set('[]()|"\n')


def lineList(value: Any) -> list[str]:
    """Normalize an edge line field ("a, b" or ["a", "b"]) to a list."""
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return [str(part).strip() for part in value]


def loadSpec(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def stationIndex(spec: dict[str, Any]) -> dict[str, str]:
    """Map station id -> owning section id."""
    owner: dict[str, str] = {}
    for section in spec["sections"]:
        for station in section["stations"]:
            owner[station["id"]] = section["id"]
    return owner


def validateSpec(spec: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Errors block building."""
    errors: list[str] = []
    warnings: list[str] = []
    lineIds = [line["id"] for line in spec.get("lines", [])]
    if not lineIds:
        errors.append("spec.lines is empty")
    if len(set(lineIds)) != len(lineIds):
        errors.append("duplicate line ids")
    for line in spec.get("lines", []):
        if not ID_RE.match(line["id"]):
            errors.append(f"line id '{line['id']}' is not a valid identifier")
        if not COLOR_RE.match(line.get("color", "")):
            errors.append(f"line '{line['id']}' needs a #RRGGBB color")
    sectionIds = [section["id"] for section in spec.get("sections", [])]
    if len(set(sectionIds)) != len(sectionIds):
        errors.append("duplicate section ids")
    owner: dict[str, str] = {}
    for section in spec.get("sections", []):
        if not ID_RE.match(section["id"]):
            errors.append(f"section id '{section['id']}' is not a valid identifier")
        for station in section["stations"]:
            sid = station["id"]
            if not ID_RE.match(sid):
                errors.append(f"station id '{sid}' is not a valid identifier")
            if sid in owner:
                errors.append(f"station id '{sid}' is declared twice")
            owner[sid] = section["id"]
            label = station.get("label", "")
            if BAD_LABEL_CHARS & set(label):
                errors.append(f"station '{sid}' label contains one of [ ] ( ) | \" or a newline")
    known = set(lineIds)
    touched: set[str] = set()
    for section in spec.get("sections", []):
        for src, lines, dst in section.get("edges", []):
            for end in (src, dst):
                if owner.get(end) != section["id"]:
                    errors.append(f"edge {src}->{dst} in {section['id']}: '{end}' is not a station of that section")
            for line in lineList(lines):
                if line not in known:
                    errors.append(f"edge {src}->{dst}: undeclared line '{line}'")
            touched.update((src, dst))
    crossPairs: dict[tuple[str, str], set[str]] = defaultdict(set)
    for src, lines, dst in spec.get("crossEdges", []):
        for end in (src, dst):
            if end not in owner:
                errors.append(f"cross edge {src}->{dst}: unknown station '{end}'")
        if src in owner and dst in owner:
            if owner[src] == owner[dst]:
                errors.append(f"cross edge {src}->{dst} stays inside section {owner[src]}; move it to that section")
            crossPairs[(owner[src], owner[dst])].update(lineList(lines))
        for line in lineList(lines):
            if line not in known:
                errors.append(f"cross edge {src}->{dst}: undeclared line '{line}'")
        touched.update((src, dst))
    for sid in owner:
        if sid not in touched:
            warnings.append(f"station '{sid}' has no edges")
    # island check: every section must be reachable from the others through cross edges
    adjacency: dict[str, set[str]] = {sid: set() for sid in sectionIds}
    for (a, b) in crossPairs:
        if a in adjacency and b in adjacency:
            adjacency[a].add(b)
            adjacency[b].add(a)
    if sectionIds:
        seen = {sectionIds[0]}
        frontier = [sectionIds[0]]
        while frontier:
            for nxt in adjacency[frontier.pop()]:
                if nxt not in seen:
                    seen.add(nxt)
                    frontier.append(nxt)
        for sid in sectionIds:
            if sid not in seen:
                errors.append(f"section '{sid}' is not connected to the rest by any cross edge (an island)")
    for group in spec.get("stacked", []):
        for sid in group:
            if sid not in sectionIds:
                errors.append(f"stacked group references unknown section '{sid}'")
    for sid in spec.get("fixedCells", {}):
        if sid not in sectionIds:
            errors.append(f"fixedCells references unknown section '{sid}'")
    return errors, warnings


def sectionEdges(spec: dict[str, Any]) -> dict[tuple[str, str], set[str]]:
    owner = stationIndex(spec)
    pairs: dict[tuple[str, str], set[str]] = defaultdict(set)
    for src, lines, dst in spec.get("crossEdges", []):
        pairs[(owner[src], owner[dst])].update(lineList(lines))
    return pairs


def deriveHints(spec: dict[str, Any], cells: dict[str, tuple[int, int]], mode: str):
    """Derive entry/exit/direction hints from relative grid cells.

    mode ``lr``: every section flows left to right; a same-row edge that runs leftwards makes the
    placement invalid (returns None) because nf-metro aborts on it.
    mode ``serp``: odd rows flow right to left (serpentine); same-row edges that
    would run against the row direction make the placement invalid (returns None).
    """
    hints: dict[str, dict[str, dict[str, set[str]]]] = {
        section["id"]: {"entry": {}, "exit": {}} for section in spec["sections"]
    }
    rightToLeft = {sid for sid, cell in cells.items() if mode == "serp" and cell[1] % 2 == 1}
    for (src, dst), lines in sectionEdges(spec).items():
        a, b = cells[src], cells[dst]
        if a == b:
            continue
        if mode == "serp" and a[1] == b[1]:
            if a[1] % 2 == 1:
                if b[0] >= a[0]:
                    return None
                exitSide, entrySide = "left", "right"
            else:
                if b[0] <= a[0]:
                    return None
                exitSide, entrySide = "right", "left"
        elif mode == "serp":
            if b[0] == a[0]:
                exitSide, entrySide = ("bottom", "top") if b[1] > a[1] else ("top", "bottom")
            elif b[1] > a[1]:
                exitSide, entrySide = "bottom", "top"
            else:
                exitSide, entrySide = ("right", "left") if b[0] > a[0] else ("left", "right")
        else:  # lr
            if b[0] > a[0]:
                exitSide, entrySide = "right", "left"
            elif b[0] == a[0]:
                exitSide, entrySide = ("bottom", "top") if b[1] > a[1] else ("top", "bottom")
            elif a[1] == b[1]:
                return None  # same-row edge against the flow: nf-metro cannot route it, skip early
            else:
                exitSide, entrySide = "bottom", "top"
        hints[src]["exit"].setdefault(exitSide, set()).update(lines)
        hints[dst]["entry"].setdefault(entrySide, set()).update(lines)
    return hints, rightToLeft


def expandCells(spec: dict[str, Any], unitCells: dict[str, tuple[int, int]]) -> dict[str, tuple[int, int]]:
    """Give every member of a stacked group the cell of its first member."""
    cells = dict(unitCells)
    for group in spec.get("stacked", []):
        head = next((sid for sid in group if sid in cells), None)
        if head is not None:
            for sid in group:
                cells[sid] = cells[head]
    return cells


def buildMmd(spec: dict[str, Any], cells: dict[str, tuple[int, int]] | None = None, hintMode: str = "lr") -> str | None:
    """Return the .mmd text, or None when the placement is invalid for the hint mode."""
    lineOrder = [line["id"] for line in spec["lines"]]
    key = lambda name: lineOrder.index(name)
    out = [f"%%metro title: {spec.get('title', 'workflow')}",
           f"%%metro style: {spec.get('style', 'nfcore')}",
           f"%%metro line_order: {spec.get('lineOrder', 'span')}"]
    out += [f"%%metro line: {line['id']} | {line['name']} | {line['color']}" for line in spec["lines"]]
    out.append(f"%%metro legend: {spec.get('legend', 'bl')}")
    out += [f"%%metro {directive}" for directive in spec.get("directives", [])]
    perSection: dict[str, list[str]] = {}
    if cells is not None:
        cells = expandCells(spec, cells)
        derived = deriveHints(spec, cells, hintMode)
        if derived is None:
            return None
        hints, rightToLeft = derived
        byCell: dict[tuple[int, int], list[str]] = defaultdict(list)
        order = [section["id"] for section in spec["sections"]]
        for sid, cell in cells.items():
            byCell[tuple(cell)].append(sid)
        for cell, members in byCell.items():
            members.sort(key=order.index)
            out.append(f"%%metro grid: {','.join(members)} | {cell[0]},{cell[1]}")
        for sid in order:
            items = []
            if sid in rightToLeft:
                items.append("direction: RL")
            items += [f"entry: {side} | {', '.join(sorted(lines, key=key))}" for side, lines in hints[sid]["entry"].items()]
            items += [f"exit: {side} | {', '.join(sorted(lines, key=key))}" for side, lines in hints[sid]["exit"].items()]
            perSection[sid] = items
    out += ["", "graph LR"]
    for section in spec["sections"]:
        out.append(f"    subgraph {section['id']} [{section['title']}]")
        hintItems = perSection.get(section["id"], section.get("hints", []) if cells is None else [])
        out += [f"        %%metro {item}" for item in hintItems]
        for station in section["stations"]:
            label = station.get("label", "")
            out.append(f"        {station['id']}([{label}])" if label else f"        {station['id']}[ ]")
        for src, lines, dst in section.get("edges", []):
            out.append(f"        {src} -->|{', '.join(lineList(lines))}| {dst}")
        out.append("    end")
    out.append("")
    for src, lines, dst in spec.get("crossEdges", []):
        out.append(f"    {src} -->|{', '.join(lineList(lines))}| {dst}")
    return "\n".join(out) + "\n"


def loadPlacement(path: str | Path | None, spec: dict[str, Any]):
    if path is None:
        fixed = spec.get("fixedCells")
        return (None, "lr") if not fixed else ({k: tuple(v) for k, v in fixed.items()}, "lr")
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k: tuple(v) for k, v in data["cells"].items()}, data.get("hintMode", "lr")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec")
    parser.add_argument("output", nargs="?")
    parser.add_argument("--placement", help="JSON with {'cells': {section: [col,row]}, 'hintMode': 'lr'|'serp'}")
    parser.add_argument("--hintMode", choices=["lr", "serp"], help="override the placement file's hint mode")
    parser.add_argument("--check", action="store_true", help="validate the spec and exit")
    args = parser.parse_args(argv)
    spec = loadSpec(args.spec)
    errors, warnings = validateSpec(spec)
    for message in warnings:
        print(f"warning: {message}", file=sys.stderr)
    for message in errors:
        print(f"error: {message}", file=sys.stderr)
    if errors:
        return 2
    if args.check or not args.output:
        print(f"spec ok: {len(spec['sections'])} sections, {sum(len(s['stations']) for s in spec['sections'])} stations")
        return 0
    cells, mode = loadPlacement(args.placement, spec)
    if cells is not None:
        missing = [s["id"] for s in spec["sections"] if s["id"] not in expandCells(spec, cells)]
        if missing:
            print(f"error: placement lacks cells for sections: {', '.join(missing)}", file=sys.stderr)
            return 2
    text = buildMmd(spec, cells, args.hintMode or mode)
    if text is None:
        print("error: placement is invalid for the serpentine hint mode (same-row edge against the row direction)", file=sys.stderr)
        return 2
    Path(args.output).write_text(text, encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
