#!/usr/bin/env python3
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
# File Name: make_skill_map.py
# Description:
# Draw the CAB-aiSkills category mind map (assets/CAB-aiSkills_skill-map.svg)
# shown in the main README. Edit CATEGORIES when a skill is added; the script
# fails if a skill folder in the repository is missing from the map.
#########################################################################
"""Generate the CAB-aiSkills skill mind map as a standalone SVG (stdlib only)."""

import argparse
import sys
from pathlib import Path
from xml.sax.saxutils import escape

REPO = Path(__file__).resolve().parents[2]

# (title, subtitle, colour, skills); first three go left, last three right.
CATEGORIES = [
    ("QC & benchmarking", "per-sample verdicts, method comparison", "#d1495b",
     ["peak-qc-evaluation", "expression-qc-evaluation", "methylation-qc-evaluation", "methylation-benchmark"]),
    ("Peaks & genomic regions", "replicates, overlaps, annotation, motifs", "#2e86ab",
     ["reproducible-peaks", "genomic-set-analysis", "genomic-regions-annotation",
      "genomic-regions-correlation", "motif-seqkit-locate"]),
    ("Data, references & tracks", "public data, genomes, signal, batches", "#3b8b5a",
     ["chip-atlas-explorer", "igenomes-reference", "merge-bigwig-average", "batch-effect-correction"]),
    ("Pathways & enrichment", "Enrichr, GSEA enrichment plots", "#e08e0b",
     ["pathway-enrichment-enrichr", "custom-ES-plot-GSEApy"]),
    ("Figures & visualization", "plots, accessibility, diagrams", "#7b4fa0",
     ["volcano-grid-plot", "kde-correlation-scatter", "tornado-plots",
      "nf-metro-workflow-diagram", "colorblind-sim"]),
    ("Reporting & AI tooling", "reports, tables, models, skill building", "#4a5a6a",
     ["bioinformatics-reporting", "tables-to-excel", "bio-model-comparison", "skill-forge"]),
]

ASSAYS = ["ChIP-seq", "ATAC-seq", "CUT&RUN / CUT&Tag", "RNA-seq", "DNA methylation (WGBS, EM-seq, TAPS)", "Gene sets"]

FONT = "Helvetica Neue, Helvetica, Arial, Liberation Sans, sans-serif"
WIDTH = 1240
LEAF_W, LEAF_H, LEAF_STEP = 200, 26, 33
CAT_W, CAT_H = 210, 50
GROUP_GAP = 30
TOP = 70


def findSkills(repo):
    """Return the sorted skill folder names (folders holding a SKILL.md)."""
    return sorted(p.parent.name for p in repo.glob("*/SKILL.md"))


def checkCoverage(repo):
    """Fail when the map and the repository disagree on the skill list."""
    mapped = [s for c in CATEGORIES for s in c[3]]
    present = findSkills(repo)
    missing = sorted(set(present) - set(mapped))
    stale = sorted(set(mapped) - set(present))
    dup = sorted({s for s in mapped if mapped.count(s) > 1})
    if missing or stale or dup:
        sys.exit(f"skill map out of date: unmapped={missing} not-in-repo={stale} duplicated={dup}")
    return len(present)


def curve(x1, y1, x2, y2, colour, width):
    """Horizontal S-curve between two points."""
    mx = (x1 + x2) / 2
    return (f'<path d="M{x1:.1f},{y1:.1f} C{mx:.1f},{y1:.1f} {mx:.1f},{y2:.1f} {x2:.1f},{y2:.1f}" '
            f'fill="none" stroke="{colour}" stroke-width="{width}" stroke-linecap="round" opacity="0.75"/>')


def sideLayout(cats, left, cx, cy):
    """Place one side's categories and leaves; return SVG pieces."""
    heights = [len(c[3]) * LEAF_STEP for c in cats]
    total = sum(heights) + GROUP_GAP * (len(cats) - 1)
    y = cy - total / 2
    catX = cx - 240 if left else cx + 240
    leafX = 20 if left else WIDTH - 20 - LEAF_W
    links, nodes = [], []
    for (title, sub, colour, skills), h in zip(cats, heights):
        catY = y + h / 2
        edgeC = cx - 95 if left else cx + 95
        catInner = catX + CAT_W / 2 if left else catX - CAT_W / 2
        catOuter = catX - CAT_W / 2 if left else catX + CAT_W / 2
        links.append(curve(edgeC, cy, catInner, catY, colour, 4))
        for i, skill in enumerate(skills):
            ly = y + i * LEAF_STEP + LEAF_STEP / 2
            leafEdge = leafX + LEAF_W if left else leafX
            links.append(curve(catOuter, catY, leafEdge, ly, colour, 2))
            nodes.append(f'<rect x="{leafX}" y="{ly - LEAF_H / 2:.1f}" width="{LEAF_W}" height="{LEAF_H}" rx="13" '
                         f'fill="#ffffff" stroke="{colour}" stroke-width="1.6"/>')
            nodes.append(f'<text x="{leafX + LEAF_W / 2}" y="{ly + 4.5:.1f}" text-anchor="middle" '
                         f'font-size="13" fill="#1f2933">{escape(skill)}</text>')
        nodes.append(f'<rect x="{catX - CAT_W / 2}" y="{catY - CAT_H / 2:.1f}" width="{CAT_W}" height="{CAT_H}" '
                     f'rx="12" fill="{colour}"/>')
        nodes.append(f'<text x="{catX}" y="{catY - 3:.1f}" text-anchor="middle" font-size="14.5" '
                     f'font-weight="bold" fill="#ffffff">{escape(title)}</text>')
        nodes.append(f'<text x="{catX}" y="{catY + 14:.1f}" text-anchor="middle" font-size="10.5" '
                     f'fill="#ffffff" opacity="0.92">{escape(sub)}</text>')
        y += h + GROUP_GAP
    return links, nodes, total


def buildSvg(nSkills):
    """Return the complete SVG document."""
    leftCats, rightCats = CATEGORIES[:3], CATEGORIES[3:]
    sideH = max(sum(len(c[3]) * LEAF_STEP for c in s) + GROUP_GAP * (len(s) - 1) for s in (leftCats, rightCats))
    cx, cy = WIDTH / 2, TOP + sideH / 2
    height = int(TOP + sideH + 95)
    l1, n1, _ = sideLayout(leftCats, True, cx, cy)
    l2, n2, _ = sideLayout(rightCats, False, cx, cy)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" '
        f'font-family="{FONT}" role="img" aria-label="CAB-aiSkills skill map: {nSkills} skills in 6 categories">',
        f'<title>CAB-aiSkills skill map ({nSkills} skills)</title>',
        f'<rect width="{WIDTH}" height="{height}" rx="18" fill="#ffffff"/>',
        f'<text x="{cx}" y="38" text-anchor="middle" font-size="20" font-weight="bold" fill="#042755">'
        f'What CAB-aiSkills covers</text>',
        *l1, *l2, *n1, *n2,
        f'<circle cx="{cx}" cy="{cy}" r="92" fill="#042755"/>',
        f'<circle cx="{cx}" cy="{cy}" r="84" fill="none" stroke="#186fd5" stroke-width="3"/>',
        f'<text x="{cx}" y="{cy - 6}" text-anchor="middle" font-size="22" font-weight="bold" fill="#ffffff">'
        f'CAB-aiSkills</text>',
        f'<text x="{cx}" y="{cy + 20}" text-anchor="middle" font-size="14" fill="#cfe3fb">{nSkills} skills · 6 areas</text>',
    ]
    # assay strip
    ay = height - 42
    parts.append(f'<text x="{cx}" y="{ay - 14}" text-anchor="middle" font-size="12" fill="#52606d">'
                 f'Data types covered</text>')
    widths = [len(a) * 7.0 + 26 for a in ASSAYS]
    x = cx - (sum(widths) + 10 * (len(ASSAYS) - 1)) / 2
    for a, w in zip(ASSAYS, widths):
        parts.append(f'<rect x="{x:.1f}" y="{ay - 3}" width="{w:.1f}" height="24" rx="12" fill="#eef4fc" '
                     f'stroke="#186fd5" stroke-width="1"/>')
        parts.append(f'<text x="{x + w / 2:.1f}" y="{ay + 13}" text-anchor="middle" font-size="12" '
                     f'fill="#042755">{escape(a)}</text>')
        x += w + 10
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outFile", default=str(REPO / "assets" / "CAB-aiSkills_skill-map.svg"),
                        help="output SVG (default: assets/CAB-aiSkills_skill-map.svg)")
    args = parser.parse_args()
    nSkills = checkCoverage(REPO)
    Path(args.outFile).write_text(buildSvg(nSkills))
    print(f"wrote {args.outFile} ({nSkills} skills)")


if __name__ == "__main__":
    main()
