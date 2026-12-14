#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: mqc_reference.py
# Description:
# Reference CpG baselines, genome and strand-mode detection.
#########################################################################
"""Reference CpG denominators for the coverage metrics: which genome, how CpGs are counted, and how many CpGs make up "1".

Order of preference for the denominator of "fraction of CpGs":
  1. --refCpgCount given by the user (any design);
  2. targeted designs: the panel CpG count delivered by the pipeline (summary table column on_target_cpg_reference_count);
  3. genome-wide designs: the reference count stored in assets/reference_cpg_counts.json for the detected or given genome
     (hg19, hg38, mm10, mm39), doubled when the CpG table is strand-split (C and G are separate sites);
  4. otherwise (custom panel, unknown genome, chromosome subset): the CpGs seen in this run (union), which is a *relative* baseline
     and is labelled as such everywhere it is shown; rules that need a true baseline are then not judged.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from mqc_common import is_missing

CHR1_TO_GENOME = {248956422: "hg38", 249250621: "hg19", 195471971: "mm10", 195154279: "mm39"}
GENOMES = ("hg19", "hg38", "mm10", "mm39")


def load_counts(assets: Path) -> dict:
    return json.loads((assets / "reference_cpg_counts.json").read_text(encoding="utf-8"))


def detect_genome(delivery: Path) -> tuple[str | None, str]:
    """Genome build from the chr1 length in additionalFiles/target.chrom.sizes (spike mode), else from a build name in the run's config folder."""
    cs = delivery / "additionalFiles" / "target.chrom.sizes"
    if cs.exists():
        for ln in cs.read_text().splitlines():
            f = ln.split("\t")
            if len(f) == 2 and f[0] == "chr1" and f[1].isdigit() and int(f[1]) in CHR1_TO_GENOME:
                return CHR1_TO_GENOME[int(f[1])], "chr1 length in additionalFiles/target.chrom.sizes"
    for cfg in (delivery.parent / "config", delivery / "config"):
        if cfg.is_dir():
            for p in cfg.iterdir():
                m = re.search(r"(hg19|hg38|mm10|mm39)", p.name)
                if m:
                    return m.group(1), f"name of {p.name} in the config folder"
    return None, "not detected"


def strand_mode(table_path: Path | None) -> str:
    """'merged' when CpG rows span two bases (one row per CpG), 'both' when they span one base (C and G are separate sites)."""
    if table_path is None:
        return "merged"
    df = pd.read_csv(table_path, sep="\t", header=None, usecols=[1, 2], nrows=100000, names=["s", "e"])
    w = (df["e"] - df["s"]).median()
    return "merged" if w >= 2 else "both"


def resolve(scope: str, sample_panel_count: float, genome: str | None, mode: str, counts: dict, user_count: int | None, chrom_subset: bool, union_n: int) -> dict:
    """Denominator for one sample: {n, basis, absolute}. absolute False means a relative (run-union) baseline."""
    if user_count:
        return {"n": int(user_count), "basis": f"user-supplied reference count ({int(user_count):,} CpGs)", "absolute": True}
    if scope == "targeted" and not is_missing(sample_panel_count) and sample_panel_count > 0:
        return {"n": int(sample_panel_count), "basis": f"panel CpG count delivered by the pipeline ({int(sample_panel_count):,} CpGs)", "absolute": True}
    if scope == "wgs" and genome in counts["genomes"] and not chrom_subset:
        g = counts["genomes"][genome]["nuclear_cpg_sites"] * (2 if mode == "both" else 1)
        return {"n": int(g), "basis": f"{genome} reference, nuclear {'strand-split C and G sites' if mode == 'both' else 'CpG sites'} ({g:,})", "absolute": True}
    why = "chromosome subset" if chrom_subset else ("custom or unknown panel" if scope == "targeted" else "genome not detected")
    return {"n": int(union_n), "basis": f"run union of covered CpGs ({union_n:,}; relative baseline: {why})", "absolute": False}
