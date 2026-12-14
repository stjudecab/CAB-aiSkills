#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: pqc_peaks.py
# Description:
# Peak-set arithmetic used for replicate concordance (numpy only, no bedtools needed).
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Peak-set arithmetic used for replicate concordance (numpy only, no bedtools needed).

All functions treat intervals as half-open [start, end) in 0-based BED coordinates and work per chromosome.
"""

from __future__ import annotations

import gzip
from pathlib import Path

import numpy as np
import pandas as pd

NARROWPEAK_SCORE_COL = 7  # -log10(p) in narrowPeak (0-based column index)
BED_SCORE_COL = 4         # score column of SICER/BED5+


def read_peaks(path: Path | str, ptype: str | None = None) -> pd.DataFrame:
    """Read a BED-like peak file into chrom, start, end, score.

    Args:
        path (Path | str): BED, narrowPeak, broadPeak or SEACR BED file, plain or gzip-compressed ('.gz').
        ptype (str | None): 'narrow' or 'broad'. A narrowPeak ranks by column 8 (-log10 p value); a BED with a
            numeric 5th column ranks by that score; otherwise the score is NaN and rank-based comparisons are skipped.

    Returns:
        pd.DataFrame: Columns chrom (str), start (int64), end (int64), score (float, NaN when unavailable).

    Raises:
        FileNotFoundError: If the file is missing.
        ValueError: If an interval has end <= start; the message names the file and the first offending line.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Expected a peak file at '{path}'.")
    with (gzip.open(path, "rt") if path.name.endswith(".gz") else open(path)) as handle:
        skip = 0
        for line in handle:
            if line.startswith(("track", "browser", "#")) or not line.strip():
                skip += 1
            else:
                break
    try:
        rows = pd.read_csv(path, sep="\t", header=None, skiprows=skip, dtype=str, keep_default_na=False)
    except pd.errors.EmptyDataError:
        rows = pd.DataFrame()
    if rows.empty or rows.shape[1] < 3:
        return pd.DataFrame({"chrom": pd.Series(dtype=str), "start": pd.Series(dtype="int64"), "end": pd.Series(dtype="int64"), "score": pd.Series(dtype=float)})
    out = pd.DataFrame({"chrom": rows[0].astype(str), "start": rows[1].astype("int64"), "end": rows[2].astype("int64")})
    bad = out[out["end"] <= out["start"]]
    if len(bad):
        raise ValueError(f"'{path}' has an interval with end <= start (first: {bad.iloc[0].to_dict()}).")
    score = np.full(len(out), np.nan)
    col = NARROWPEAK_SCORE_COL if (ptype == "narrow" or path.name.removesuffix(".gz").endswith("narrowPeak")) else BED_SCORE_COL
    if rows.shape[1] > col:
        score = pd.to_numeric(rows[col], errors="coerce").to_numpy(dtype=float)
    out["score"] = score
    return out.reset_index(drop=True)


def merge_intervals(starts: np.ndarray, ends: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Merge overlapping or touching intervals of one chromosome.

    Args:
        starts (np.ndarray): Interval starts.
        ends (np.ndarray): Interval ends (> starts).

    Returns:
        tuple[np.ndarray, np.ndarray]: Disjoint, sorted merged starts and ends.
    """
    if len(starts) == 0:
        return starts.astype("int64"), ends.astype("int64")
    order = np.argsort(starts, kind="stable")
    s, e = starts[order].astype("int64"), ends[order].astype("int64")
    run_end = np.maximum.accumulate(e)
    new = np.empty(len(s), dtype=bool)
    new[0] = True
    new[1:] = s[1:] > run_end[:-1]
    idx = np.flatnonzero(new)
    ms = s[idx]
    me = np.maximum.reduceat(e, idx)
    return ms, me


def by_chrom(df: pd.DataFrame) -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Split a peak table by chromosome.

    Args:
        df (pd.DataFrame): Output of read_peaks.

    Returns:
        dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]: chrom -> (starts, ends, scores).
    """
    out = {}
    for chrom, g in df.groupby("chrom", sort=False):
        out[chrom] = (g["start"].to_numpy("int64"), g["end"].to_numpy("int64"), g["score"].to_numpy(float))
    return out


def fraction_overlapping(a: pd.DataFrame, b: pd.DataFrame) -> float:
    """Fraction of intervals in a that overlap any interval of b by at least 1 bp.

    Args:
        a (pd.DataFrame): Query peaks.
        b (pd.DataFrame): Target peaks.

    Returns:
        float: Fraction in [0, 1]; NaN when a is empty (undefined, never coerced to 0).
    """
    if len(a) == 0:
        return float("nan")
    bb = by_chrom(b)
    hit = 0
    for chrom, (s, e, _) in by_chrom(a).items():
        if chrom not in bb:
            continue
        ms, me = merge_intervals(*bb[chrom][:2])
        idx = np.searchsorted(ms, e, side="left") - 1  # last merged interval starting before e
        ok = idx >= 0
        hit += int(np.count_nonzero(ok & (me[np.clip(idx, 0, None)] > s)))
    return hit / len(a)


def bp_jaccard(a: pd.DataFrame, b: pd.DataFrame) -> tuple[float, int, int, int]:
    """Base-pair Jaccard index between two peak sets.

    Args:
        a (pd.DataFrame): First peak set.
        b (pd.DataFrame): Second peak set.

    Returns:
        tuple[float, int, int, int]: (jaccard, intersection_bp, union_bp, bp_in_a); NaN jaccard when the union is empty.
    """
    inter = 0
    total_a = total_b = 0
    ca, cb = by_chrom(a), by_chrom(b)
    for chrom in set(ca) | set(cb):
        sa, ea = merge_intervals(*ca[chrom][:2]) if chrom in ca else (np.zeros(0, "int64"), np.zeros(0, "int64"))
        sb, eb = merge_intervals(*cb[chrom][:2]) if chrom in cb else (np.zeros(0, "int64"), np.zeros(0, "int64"))
        total_a += int((ea - sa).sum())
        total_b += int((eb - sb).sum())
        if len(sa) == 0 or len(sb) == 0:
            continue
        pos = np.concatenate([sa, ea, sb, eb])
        da = np.concatenate([np.ones(len(sa), int), -np.ones(len(ea), int), np.zeros(len(sb) + len(eb), int)])
        db = np.concatenate([np.zeros(len(sa) + len(ea), int), np.ones(len(sb), int), -np.ones(len(eb), int)])
        order = np.argsort(pos, kind="stable")
        pos, da, db = pos[order], da[order], db[order]
        width = np.diff(pos)
        both = (np.cumsum(da)[:-1] > 0) & (np.cumsum(db)[:-1] > 0)
        inter += int(width[both].sum())
    union = total_a + total_b - inter
    return (inter / union if union > 0 else float("nan")), inter, union, total_a


def top_n(df: pd.DataFrame, n: int) -> pd.DataFrame | None:
    """Return the n highest-scoring peaks, or None when scores are unavailable.

    Args:
        df (pd.DataFrame): Peaks with a score column.
        n (int): Number of peaks to keep.

    Returns:
        pd.DataFrame | None: Top-n peaks sorted by decreasing score, or None if any score is NaN.
    """
    if df["score"].isna().any() or len(df) == 0:
        return None
    return df.sort_values("score", ascending=False, kind="stable").head(n)


def support_counts(sets: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Count in how many samples each merged region is supported.

    Overlapping intervals of all samples are merged on each chromosome; the support of a merged region is the
    number of distinct samples that contribute at least one interval to it. Chained overlaps (A overlaps B, B
    overlaps C, A does not overlap C) form one region, which slightly favours broad peaks.

    Args:
        sets (dict[str, pd.DataFrame]): Sample name -> peak table.

    Returns:
        pd.DataFrame: Columns chrom, start, end, support (int), samples (comma-joined).
    """
    frames = []
    for name, df in sets.items():
        if len(df):
            f = df[["chrom", "start", "end"]].copy()
            f["sample"] = name
            frames.append(f)
    if not frames:
        return pd.DataFrame(columns=["chrom", "start", "end", "support", "samples"])
    allp = pd.concat(frames, ignore_index=True)
    out = []
    for chrom, g in allp.groupby("chrom", sort=False):
        g = g.sort_values("start", kind="stable")
        s, e = g["start"].to_numpy("int64"), g["end"].to_numpy("int64")
        run_end = np.maximum.accumulate(e)
        new = np.empty(len(s), dtype=bool)
        new[0] = True
        new[1:] = s[1:] >= run_end[:-1]  # half-open: touching intervals share no base, so they are separate regions
        cid = np.cumsum(new) - 1
        gg = pd.DataFrame({"cid": cid, "sample": g["sample"].to_numpy(), "start": s, "end": e})
        agg = gg.groupby("cid").agg(start=("start", "min"), end=("end", "max"))
        sup = gg.groupby("cid")["sample"].agg(lambda x: sorted(set(x)))
        agg["support"] = sup.map(len)
        agg["samples"] = sup.map(",".join)
        agg["chrom"] = chrom
        out.append(agg.reset_index(drop=True))
    return pd.concat(out, ignore_index=True)[["chrom", "start", "end", "support", "samples"]]


def cluster_summary(df: pd.DataFrame, gap: int = 1000, min_members: int = 3) -> dict:
    """Measure how strongly narrow peaks cluster into groups (narrow calls tiling a broad domain).

    Peaks on the same chromosome whose gap is at most `gap` bp are chained into one cluster. A broad domain called
    with narrow peaks shows up as clusters of several peaks; isolated sharp peaks form singletons.

    Args:
        df (pd.DataFrame): Peaks with chrom, start, end (see read_peaks).
        gap (int): Maximum distance between neighbouring peaks in one cluster (bp).
        min_members (int): Cluster size that counts as clustered.

    Returns:
        dict: n_peaks, n_clusters, frac_in_clusters (fraction of peaks in clusters of min_members or more), and
        mean_per_cluster. Values are None when there are no peaks.
    """
    if df is None or len(df) == 0:
        return {"n_peaks": 0, "n_clusters": 0, "frac_in_clusters": None, "mean_per_cluster": None}
    sizes = []
    for _, g in df.sort_values(["chrom", "start"]).groupby("chrom", sort=False):
        starts = g["start"].to_numpy()
        ends = g["end"].to_numpy()
        size, reach = 1, ends[0]
        for i in range(1, len(starts)):
            if starts[i] - reach <= gap:
                size += 1
                reach = max(reach, ends[i])
            else:
                sizes.append(size)
                size, reach = 1, ends[i]
        sizes.append(size)
    n = int(len(df))
    in_clusters = sum(s for s in sizes if s >= min_members)
    return {"n_peaks": n, "n_clusters": len(sizes), "frac_in_clusters": in_clusters / n, "mean_per_cluster": n / len(sizes)}
