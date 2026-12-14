#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: mqc_refcount.py
# Description:
# Count CpG sites in a reference FASTA or BED panel.
#########################################################################
"""Count CpG sites in a reference FASTA (and optionally inside BED intervals).

Used once to build assets/reference_cpg_counts.json; the evaluator then reads that table instead of recomputing.
A CpG site is one CG dinucleotide on the forward strand (soft-masked lowercase counted); strand-split pipelines treat the C and the G
as two sites, which the evaluator handles with a factor of 2. "nuclear" = chr1..chrN, chrX, chrY; chrM is reported separately.

  python mqc_refcount.py --fasta genome.fa [--bed panel.bed] > counts.json
"""

import argparse
import json
import re
import sys
from pathlib import Path


def count_cg(seq: bytes) -> int:
    return seq.upper().count(b"CG")


def genome_counts(fasta: Path) -> dict:
    out, name, buf = {}, None, []

    def flush():
        if name is not None:
            out[name] = {"length": sum(len(b) for b in buf), "cg": count_cg(b"".join(buf))}
    with open(fasta, "rb") as fh:
        for line in fh:
            if line.startswith(b">"):
                flush()
                name, buf = line[1:].split()[0].decode(), []
            else:
                buf.append(line.strip())
    flush()
    return out


def read_fai(fasta: Path) -> dict:
    fai = Path(str(fasta) + ".fai")
    return {r[0]: (int(r[1]), int(r[2]), int(r[3]), int(r[4])) for r in (ln.split("\t") for ln in fai.read_text().splitlines())}


def bed_cpg_count(fasta: Path, bed: Path) -> dict:
    """CpG sites inside the merged BED intervals (a CG straddling an interval edge is counted only when both bases lie inside)."""
    fai, iv = read_fai(fasta), {}
    for ln in open(bed):
        f = ln.split("\t")
        if len(f) >= 3 and not ln.startswith(("#", "track", "browser")) and f[0] in fai:
            iv.setdefault(f[0], []).append((int(f[1]), int(f[2])))
    total, bases = 0, 0
    with open(fasta, "rb") as fh:
        for chrom, spans in iv.items():
            spans.sort()
            merged = []
            for s, e in spans:
                if merged and s <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], e)
                else:
                    merged.append([s, e])
            length, off, lw, lb = fai[chrom]
            for s, e in merged:
                e = min(e, length)
                a = off + s // lw * lb + s % lw
                b = off + (e - 1) // lw * lb + (e - 1) % lw + 1
                fh.seek(a)
                total += count_cg(fh.read(b - a).replace(b"\n", b"").replace(b"\r", b""))
                bases += e - s
    return {"cpg_sites": total, "bases": bases}


def summarise(per_chrom: dict) -> dict:
    nuclear = {c: v for c, v in per_chrom.items() if re.fullmatch(r"chr([0-9]+|X|Y)", c)}
    return {"nuclear_cpg_sites": sum(v["cg"] for v in nuclear.values()), "nuclear_bases": sum(v["length"] for v in nuclear.values()),
            "chrM_cpg_sites": per_chrom.get("chrM", {}).get("cg"), "n_nuclear_contigs": len(nuclear),
            "chr1_length": per_chrom.get("chr1", {}).get("length")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fasta", type=Path, required=True)
    ap.add_argument("--bed", type=Path, default=None)
    a = ap.parse_args()
    res = summarise(genome_counts(a.fasta))
    if a.bed:
        res["bed"] = bed_cpg_count(a.fasta, a.bed)
    json.dump(res, sys.stdout, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
