#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: pqc_replicates.py
# Description:
# Signal and peak reproducibility between replicates, plus per-sample signal profiles.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Signal and peak reproducibility between replicates, plus per-sample signal profiles.

What is computed
----------------
* Binned bigWig signal (fixed-width, non-overlapping bins on primary chromosomes) for every sample with a bigWig.
* Per target: Spearman and Pearson (log2 and raw) correlation matrices and PCA, each on two bin sets:
  ``genomewide`` (bins with any signal, comparable with deepTools multiBigwigSummary/plotCorrelation) and
  ``peak_bins`` (bins overlapping the union of the target's IP peak calls, the more sensitive set).
* Per replicate group: pairwise correlations, replicate-versus-other-condition and IP-versus-control contrasts,
  outlier detection (leave-one-out, only for three or more replicates), a concordance verdict.
* Per pair of peak sets (same target and condition only): containment fractions, base-pair Jaccard, top-N rank-matched
  overlap, imbalance.
* Per target and condition with two or more IP peak files: reproducible peaks from ChIP-R, run through the
  reproducible-peaks skill (see pqc_chipr.py). Groups are never pooled across targets or conditions.
* Per sample: signal Gini coefficient, share of signal in the top 1% of bins, and the share in own-peak bins.

Not computed: IDR, pseudoreplicate self-consistency or rescue ratios (they need BAMs); hand off to
the reproducible-peaks skill or an IDR pipeline.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

if __name__ == "__main__":  # bootstrap the cached skill environment before third-party imports
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from skill_env import bootstrap

    bootstrap()

import numpy as np
import pandas as pd
from scipy.stats import rankdata

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pqc_common as pc  # noqa: E402
import pqc_peaks as pk  # noqa: E402
import pqc_chipr  # noqa: E402

PRIMARY_CHROM_RE = re.compile(r"^(chr)?([0-9]+|X)$")
BLOCK_BP = 1_000_000


def primary_chroms(sizes: dict[str, int], requested: list[str] | None) -> list[str]:
    """Select chromosomes for binning.

    Args:
        sizes (dict[str, int]): Chromosome lengths from the first bigWig.
        requested (list[str] | None): Explicit list; all must exist.

    Returns:
        list[str]: Chromosomes in natural order. Default is the numbered autosomes plus X; chrY, chrM and
        unplaced/alt contigs are excluded because they distort between-sample correlation (sex differences,
        mappability, copy number).

    Raises:
        ValueError: If a requested chromosome is absent from the bigWig.
    """
    if requested:
        missing = [c for c in requested if c not in sizes]
        if missing:
            raise ValueError(f"Requested chromosomes missing from the bigWig header: {missing}")
        return requested
    chroms = [c for c in sizes if PRIMARY_CHROM_RE.match(c)]
    return sorted(chroms, key=lambda c: (0, int(re.sub(r"\D", "", c))) if re.sub(r"\D", "", c) else (1, 0))


def plan_blocks(sizes: dict[str, int], chroms: list[str], bin_size: int, fraction: float, seed: int) -> list[tuple[str, int, int]]:
    """Plan genomic blocks to read.

    The genome is cut into blocks of about 1 Mb (a multiple of the bin size). With fraction < 1 a random subset
    of blocks is read, which is a statistically fair way to speed up correlation estimates.

    Args:
        sizes (dict[str, int]): Chromosome lengths.
        chroms (list[str]): Chromosomes to include.
        bin_size (int): Bin width in bp.
        fraction (float): Fraction of blocks to keep, in (0, 1].
        seed (int): Seed of the block-selection random generator (recorded in the output).

    Returns:
        list[tuple[str, int, int]]: (chrom, start, end) with start and end multiples of bin_size.
    """
    if not 0 < fraction <= 1:
        raise ValueError(f"--genomeFraction must be in (0, 1], got {fraction}.")
    rng = np.random.default_rng(seed)
    block = bin_size * max(1, math.ceil(BLOCK_BP / bin_size))
    blocks = []
    for c in chroms:
        usable = (sizes[c] // bin_size) * bin_size
        for start in range(0, usable, block):
            if fraction < 1 and rng.random() >= fraction:
                continue
            blocks.append((c, start, min(start + block, usable)))
    if not blocks:
        # A very small fraction can select nothing; keep one random block so the analysis is defined.
        every = plan_blocks(sizes, chroms, bin_size, 1.0, seed)
        blocks = [every[int(rng.integers(len(every)))]]
    return blocks


def read_blocks(args: tuple[str, str, list[tuple[str, int, int]], int]) -> tuple[str, np.ndarray, float]:
    """Read mean signal per bin for one sample (runs in a worker process).

    Args:
        args (tuple): (sample, bigWig path, blocks, bin size).

    Returns:
        tuple[str, np.ndarray, float]: Sample name, float32 vector over all bins of all blocks, and the fraction of
        bins with no bigWig record. Bins without a record carry no coverage, so they are 0.0 by definition of the
        bigWig format; the fraction is reported, not hidden.
    """
    import pyBigWig
    sample, path, blocks, bin_size = args
    bw = pyBigWig.open(path)
    if bw is None:
        raise OSError(f"pyBigWig could not open '{path}'.")
    parts, missing, total = [], 0, 0
    for chrom, start, end in blocks:
        n = (end - start) // bin_size
        # type="sum" / bin width = mean over the whole bin with uncovered bases counted as 0 (pyBigWig's "mean" would average
        # only the covered bases of a partly covered bin and inflate it).
        vals = bw.stats(chrom, start, end, type="sum", nBins=n, exact=True)
        arr = np.array([np.nan if v is None else v / bin_size for v in vals], dtype=np.float64)
        missing += int(np.isnan(arr).sum())
        total += n
        parts.append(np.nan_to_num(arr, nan=0.0))
    bw.close()
    vec = np.concatenate(parts).astype(np.float32)
    if not np.isfinite(vec).all():
        raise ValueError(f"Non-finite bin values in '{path}' after reading bins; refusing to continue.")
    return sample, vec, missing / max(total, 1)


def cache_key(path: str, bin_size: int, blocks: list[tuple[str, int, int]]) -> str:
    """Key identifying one sample's bin vector: file identity (path, mtime, size) plus bin width and block plan.

    Args:
        path (str): bigWig path.
        bin_size (int): Bin width.
        blocks (list[tuple[str, int, int]]): Block plan (chrom, start, end).

    Returns:
        str: Hex digest.
    """
    st = os.stat(path)
    h = hashlib.sha256(f"{os.path.realpath(path)}|{st.st_mtime_ns}|{st.st_size}|{bin_size}|{len(blocks)}".encode())
    h.update(json.dumps(blocks).encode())
    return h.hexdigest()[:24]


def read_bin_matrix(paths: dict[str, str], bin_size: int, chroms_req: list[str] | None, fraction: float, seed: int,
                    threads: int, blacklist: Path | None, log, cache_dir: Path | None = None) -> tuple[np.ndarray, pd.DataFrame, dict]:
    """Build the bins x samples signal matrix.

    Args:
        paths (dict[str, str]): Sample -> bigWig path.
        bin_size (int): Bin width in bp.
        chroms_req (list[str] | None): Explicit chromosomes or None for the default set.
        fraction (float): Fraction of genomic blocks to read.
        seed (int): Block-selection seed.
        threads (int): Worker processes.
        blacklist (Path | None): BED of regions whose bins are dropped.
        log: Logger.
        cache_dir (Path | None): Directory for per-sample bin vectors. A vector is reused only when the bigWig (path, mtime,
            size), bin width and block plan are identical, so a rerun that changes only the sample sheet or thresholds
            does not reread the bigWigs.

    Returns:
        tuple[np.ndarray, pd.DataFrame, dict]: Matrix [bins, samples] (float32, columns ordered as paths),
        bin table (chrom, start), and metadata (bins, chromosomes, missing fractions, seed, fraction).

    Raises:
        ValueError: If bigWigs disagree on chromosome lengths.
    """
    import pyBigWig
    names = list(paths)
    ref = None
    for n in names:
        bw = pyBigWig.open(paths[n])
        if bw is None:
            raise OSError(f"pyBigWig could not open '{paths[n]}' (sample {n}).")
        ch = bw.chroms()
        bw.close()
        if ref is None:
            ref = ch
        else:
            diff = [c for c in ref if PRIMARY_CHROM_RE.match(c) and ch.get(c) != ref[c]]
            if diff:
                raise ValueError(f"bigWigs disagree on chromosome lengths (e.g. {diff[:3]}) between '{names[0]}' and '{n}'. Samples must share one reference build.")
    chroms = primary_chroms(ref, chroms_req)
    blocks = plan_blocks(ref, chroms, bin_size, fraction, seed)
    n_bins = sum((e - s) // bin_size for _, s, e in blocks)
    log.info("Reading %d samples x %d bins (%d blocks, bin %d bp, genomeFraction %.2f)", len(names), n_bins, len(blocks), bin_size, fraction)
    cols: dict[str, np.ndarray] = {}
    missing: dict[str, float] = {}
    keys: dict[str, str] = {}
    to_read = []
    for n in names:
        hit = None
        if cache_dir is not None:
            keys[n] = cache_key(paths[n], bin_size, blocks)
            f = cache_dir / f"{keys[n]}.npz"
            if f.is_file():
                try:
                    z = np.load(f)
                    if z["vec"].shape[0] == n_bins and np.isfinite(z["vec"]).all():
                        hit = (z["vec"], float(z["missing"]))
                except (OSError, ValueError, KeyError):
                    hit = None
        if hit is not None:
            cols[n], missing[n] = hit
            log.info("  cached %s (%.1f%% bins without a record)", n, 100 * missing[n])
        else:
            to_read.append(n)
    jobs = [(n, paths[n], blocks, bin_size) for n in to_read]
    if threads > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(max_workers=min(threads, len(jobs))) as ex:
            for name, vec, miss in ex.map(read_blocks, jobs):
                cols[name], missing[name] = vec, miss
                log.info("  read %s (%.1f%% bins without a record)", name, 100 * miss)
    else:
        for j in jobs:
            name, vec, miss = read_blocks(j)
            cols[name], missing[name] = vec, miss
            log.info("  read %s (%.1f%% bins without a record)", name, 100 * miss)
    if cache_dir is not None and jobs:
        cache_dir.mkdir(parents=True, exist_ok=True)
        for n in to_read:
            np.savez(cache_dir / f"{keys[n]}.npz", vec=cols[n], missing=np.float64(missing[n]))
    matrix = np.column_stack([cols[n] for n in names])
    chrom_col = np.concatenate([np.full((e - s) // bin_size, c, dtype=object) for c, s, e in blocks])
    start_col = np.concatenate([np.arange(s, e, bin_size, dtype=np.int64) for _, s, e in blocks])
    table = pd.DataFrame({"chrom": chrom_col, "start": start_col})
    meta = {"bin_size": bin_size, "n_bins_read": int(n_bins), "chromosomes": chroms, "genome_fraction": fraction, "seed": seed,
            "missing_bin_fraction": missing, "blacklist": str(blacklist) if blacklist else None}
    if blacklist is not None:
        bl = pk.read_peaks(blacklist)
        mask = np.zeros(len(table), dtype=bool)
        for chrom, (s, e, _) in pk.by_chrom(bl).items():
            sel = np.flatnonzero(table["chrom"].to_numpy() == chrom)
            if len(sel) == 0:
                continue
            starts = table["start"].to_numpy()[sel]
            ms, me = pk.merge_intervals(s, e)
            idx = np.searchsorted(ms, starts + bin_size, side="left") - 1
            ok = idx >= 0
            hit = np.zeros(len(sel), dtype=bool)
            hit[ok] = me[idx[ok]] > starts[ok]
            mask[sel] = hit
        meta["blacklisted_bins"] = int(mask.sum())
        matrix, table = matrix[~mask], table[~mask].reset_index(drop=True)
    return matrix, table, meta


def peak_bin_mask(table: pd.DataFrame, bin_size: int, peak_sets: list[pd.DataFrame]) -> np.ndarray:
    """Flag bins that overlap any peak of the given sets.

    Args:
        table (pd.DataFrame): Bin table (chrom, start).
        bin_size (int): Bin width in bp.
        peak_sets (list[pd.DataFrame]): Peak tables to union.

    Returns:
        np.ndarray: Boolean vector over table rows.
    """
    mask = np.zeros(len(table), dtype=bool)
    chrom = table["chrom"].to_numpy()
    start = table["start"].to_numpy()
    if not peak_sets:
        return mask
    allp = pd.concat([p[["chrom", "start", "end"]] for p in peak_sets if len(p)], ignore_index=True) if any(len(p) for p in peak_sets) else None
    if allp is None:
        return mask
    for c, g in allp.groupby("chrom", sort=False):
        sel = np.flatnonzero(chrom == c)
        if len(sel) == 0:
            continue
        ms, me = pk.merge_intervals(g["start"].to_numpy("int64"), g["end"].to_numpy("int64"))
        b0 = start[sel]
        idx = np.searchsorted(ms, b0 + bin_size, side="left") - 1
        ok = idx >= 0
        hit = np.zeros(len(sel), dtype=bool)
        hit[ok] = me[idx[ok]] > b0[ok]
        mask[sel] = hit
    return mask


def gini(x: np.ndarray) -> float:
    """Gini coefficient of non-negative values.

    Args:
        x (np.ndarray): Non-negative signal values.

    Returns:
        float: 0 for perfectly even signal, towards 1 when signal sits in few bins. NaN if the total is 0.
    """
    x = np.sort(x.astype(np.float64))
    n, total = len(x), x.sum()
    if n == 0 or total <= 0:
        return float("nan")
    idx = np.arange(1, n + 1)
    return float((2.0 * (idx * x).sum()) / (n * total) - (n + 1) / n)


def top_share(v: np.ndarray, fraction: float) -> float:
    """Share of the total signal held by the top ``fraction`` of bins.

    Args:
        v (np.ndarray): Non-negative bin signal.
        fraction (float): Fraction of bins (0-1), at least one bin is always used.

    Returns:
        float: Share in 0-1, NaN if the total is 0.
    """
    tot = float(v.sum())
    if tot <= 0:
        return float("nan")
    k = max(1, int(fraction * len(v)))
    return float(np.partition(v, -k)[-k:].sum() / tot)


def signal_profile(matrix: np.ndarray, names: list[str], own_peak_masks: dict[str, np.ndarray]) -> pd.DataFrame:
    """Per-sample concentration statistics.

    Args:
        matrix (np.ndarray): Bins x samples signal.
        names (list[str]): Sample names (columns).
        own_peak_masks (dict[str, np.ndarray]): Boolean bin masks of each sample's own peak calls.

    Returns:
        pd.DataFrame: sample, gini, top1_share (signal share of the top 1% bins), top01_share, top5_share, top10_share
        (same for 0.1%, 5%, 10%), sip (signal share in own peak bins; NaN without peaks), mean_signal,
        nonzero_fraction (fraction of bins with signal > 0).
    """
    rows = []
    for j, n in enumerate(names):
        v = matrix[:, j].astype(np.float64)
        tot = v.sum()
        mask = own_peak_masks.get(n)
        sip = float(v[mask].sum() / tot) if mask is not None and mask.any() and tot > 0 else float("nan")
        rows.append({"sample": n, "gini": gini(v), "top1_share": top_share(v, 0.01), "top01_share": top_share(v, 0.001),
                     "top5_share": top_share(v, 0.05), "top10_share": top_share(v, 0.10), "sip": sip,
                     "mean_signal": float(v.mean()), "nonzero_fraction": float((v > 0).mean())})
    return pd.DataFrame(rows)


def signal_curves(matrix: np.ndarray, names: list[str], points: int = 300) -> pd.DataFrame:
    """Cumulative signal curves (fingerprint-style) for plotting and for the report.

    Bins are ranked from highest to lowest signal. For each sample, the cumulative share of the total signal is
    sampled at log-spaced ranks, so a concentrated sample rises steeply on the left and a background-like sample
    follows the diagonal.

    Args:
        matrix (np.ndarray): Bins x samples signal.
        names (list[str]): Sample names (columns).
        points (int): Number of log-spaced ranks per sample.

    Returns:
        pd.DataFrame: sample, bin_fraction (top-ranked fraction of bins), cum_signal_fraction (share of signal).
    """
    rows = []
    for j, n in enumerate(names):
        v = np.sort(matrix[:, j].astype(np.float64))[::-1]
        size, tot = len(v), v.sum()
        if size == 0 or tot <= 0:
            continue
        cum = np.cumsum(v) / tot
        ranks = np.unique(np.round(np.logspace(0, np.log10(size), points)).astype(int)) - 1
        for r in ranks:
            rows.append({"sample": n, "bin_fraction": float((r + 1) / size), "cum_signal_fraction": float(cum[r])})
    return pd.DataFrame(rows)


def log_transform(m: np.ndarray, pseudo: float) -> np.ndarray:
    """Return log2(x + pseudo).

    Args:
        m (np.ndarray): Non-negative signal.
        pseudo (float): Positive pseudocount.

    Returns:
        np.ndarray: log2-transformed float32 matrix.
    """
    return np.log2(m.astype(np.float64) + pseudo).astype(np.float32)


def corr_set(m: np.ndarray, pseudo: float) -> dict[str, np.ndarray]:
    """Compute correlation matrices over bins.

    Args:
        m (np.ndarray): Bins x samples raw signal.
        pseudo (float): Pseudocount for the log2 transform.

    Returns:
        dict[str, np.ndarray]: 'spearman', 'pearson_log2', 'pearson_raw' (samples x samples). Constant columns yield NaN.
    """
    if m.shape[0] < 3:
        nan = np.full((m.shape[1], m.shape[1]), np.nan)
        return {"spearman": nan, "pearson_log2": nan, "pearson_raw": nan}
    ranks = rankdata(m, axis=0)
    with np.errstate(invalid="ignore"):
        return {"spearman": np.corrcoef(ranks, rowvar=False), "pearson_log2": np.corrcoef(log_transform(m, pseudo), rowvar=False),
                "pearson_raw": np.corrcoef(m.astype(np.float64), rowvar=False)}


def pca_scores(m: np.ndarray, pseudo: float, n_comp: int = 3) -> tuple[np.ndarray, np.ndarray]:
    """PCA of samples on centred log2 signal.

    Args:
        m (np.ndarray): Bins x samples raw signal.
        pseudo (float): Pseudocount.
        n_comp (int): Components requested (limited to samples - 1).

    Returns:
        tuple[np.ndarray, np.ndarray]: Scores [samples, comps] and explained-variance fractions [comps].
    """
    x = log_transform(m, pseudo).astype(np.float64).T  # samples x bins
    x = x - x.mean(axis=0, keepdims=True)
    k = min(n_comp, x.shape[0] - 1)
    if k < 1 or x.shape[1] < 2:
        return np.zeros((x.shape[0], 0)), np.zeros(0)
    u, s, _ = np.linalg.svd(x, full_matrices=False)
    var = s ** 2
    return (u[:, :k] * s[:k]), (var[:k] / var.sum())


def pair_key(a: str, b: str) -> tuple[str, str]:
    """Order-independent key for a sample pair.

    Args:
        a (str): First sample.
        b (str): Second sample.

    Returns:
        tuple[str, str]: Sorted pair.
    """
    return (a, b) if a <= b else (b, a)


def peak_pair_stats(a: pd.DataFrame, b: pd.DataFrame, cap: int) -> dict:
    """Peak concordance between two sets.

    Args:
        a (pd.DataFrame): Peaks of sample 1.
        b (pd.DataFrame): Peaks of sample 2.
        cap (int): Upper bound for the top-N comparison.

    Returns:
        dict: n_a, n_b, imbalance (max/min), frac_a_in_b, frac_b_in_a, jaccard_bp, top_n, top_overlap (mean of both
        directions among the top-N peaks, NaN when scores are missing).
    """
    out = {"n_a": len(a), "n_b": len(b)}
    out["imbalance"] = (max(len(a), len(b)) / min(len(a), len(b))) if min(len(a), len(b)) > 0 else float("inf")
    out["frac_a_in_b"] = pk.fraction_overlapping(a, b)
    out["frac_b_in_a"] = pk.fraction_overlapping(b, a)
    out["jaccard_bp"] = pk.bp_jaccard(a, b)[0]
    n = min(len(a), len(b), cap)
    ta, tb = (pk.top_n(a, n), pk.top_n(b, n)) if n > 0 else (None, None)
    out["top_n"] = n
    out["top_overlap"] = float(np.nanmean([pk.fraction_overlapping(ta, tb), pk.fraction_overlapping(tb, ta)])) if ta is not None and tb is not None else float("nan")
    return out


def band(value: float, high: float, moderate: float) -> str:
    """Assign HIGH / MODERATE / LOW to a statistic.

    Args:
        value (float): Statistic.
        high (float): Lower bound of HIGH.
        moderate (float): Lower bound of MODERATE.

    Returns:
        str: 'HIGH', 'MODERATE', 'LOW' or 'NA' when value is NaN.
    """
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "NA"
    return "HIGH" if value >= high else "MODERATE" if value >= moderate else "LOW"


BAND_RANK = {"NA": -1, "LOW": 0, "MODERATE": 1, "HIGH": 2}


def analyse_group(gname: str, members: list[str], idx: dict[str, int], corr: dict[str, dict[str, np.ndarray]],
                  other_ip: list[str], controls: list[str], cfg: dict, nonzero: dict[str, dict[str, float]] | None = None) -> dict:
    """Judge one replicate group from correlation matrices.

    The verdict uses the better of the two bin sets ('genomewide' and 'peak_bins'). Genome-wide Spearman is what the lab
    calibrated on ChIP-seq, but it is depressed when background is sparse (CUT&Tag, CUT&RUN, ATAC) even for replicates that
    agree where the signal is; peak-bin Spearman separates enrichment from background directly. A group can therefore only be
    called discordant when replicates disagree in both views. Outliers are detected in either view; when outliers are
    found, the remaining replicates are judged on their own.

    Args:
        gname (str): Group label.
        members (list[str]): Replicate samples (>= 2).
        idx (dict[str, int]): Sample -> row/column index in the correlation matrices.
        corr (dict): Bin-set name -> {'spearman': matrix, ...}.
        other_ip (list[str]): IP samples of the same target in other conditions.
        controls (list[str]): Resolved controls of the members that have signal.
        cfg (dict): thresholds['replicates'].
        nonzero (dict | None): bin-set -> {sample: fraction of non-zero bins}; sets whose median fraction among the
            members is below cfg['minNonzeroFraction'] are treated as uninformative (band NA).

    Returns:
        dict: pairs, per-bin-set medians and bands, outliers, contrasts, verdict and notes.
    """
    bands = cfg["spearmanBands"]
    delta = cfg.get("outlierDelta", 0.2)
    pairs = []
    for i, a in enumerate(members):
        for b in members[i + 1:]:
            row = {"group": gname, "a": a, "b": b}
            for setname, mats in corr.items():
                for kind, mat in mats.items():
                    row[f"{kind}_{setname}"] = float(mat[idx[a], idx[b]])
            pairs.append(row)
    result: dict = {"group": gname, "members": members, "pairs": pairs, "notes": []}
    min_nz = cfg.get("minNonzeroFraction", 0.0)
    uninformative: dict[str, float] = {}
    for setname in corr:
        vals = [nonzero[setname][m] for m in members if nonzero and setname in nonzero and m in nonzero[setname]]
        if vals and float(np.median(vals)) < min_nz:
            uninformative[setname] = float(np.median(vals))
            result["notes"].append(f"Spearman in the '{setname}' bins is not interpreted: only {100 * uninformative[setname]:.1f}% of those bins carry signal (limit {100 * min_nz:.0f}%), so sampling noise dominates. This is a depth limitation, not evidence of discordance.")
    result["uninformative_bin_sets"] = uninformative
    outliers: list[dict] = []
    if len(members) >= 3:
        for setname, mats in corr.items():
            if setname in uninformative:
                continue
            spx = mats["spearman"]
            with np.errstate(all="ignore"):
                peers_x = {s: float(np.nanmean([spx[idx[s], idx[t]] for t in members if t != s])) if np.isfinite([spx[idx[s], idx[t]] for t in members if t != s]).any() else float("nan") for s in members}
            cands = []
            for s in members:
                others = [spx[idx[a], idx[b]] for i, a in enumerate(members) if a != s for b in members[i + 1:] if b != s]
                ref = float(np.nanmedian(others)) if np.isfinite(others).any() else float("nan")
                if np.isnan(peers_x[s]):
                    # No defined correlation to any peer (for example an all-zero bigWig): the sample carries no signal.
                    cands.append({"sample": s, "mean_r_to_peers": 0.0, "median_r_among_others": ref, "no_signal": True})
                elif peers_x[s] <= ref - delta:
                    cands.append({"sample": s, "mean_r_to_peers": peers_x[s], "median_r_among_others": ref})
            if cands:
                # When two replicates each disagree with the third, flag only the worst candidate; naming both would
                # call a group concordant while blaming two of its members.
                worst = min(cands, key=lambda c: c["mean_r_to_peers"])
                prev = next((o for o in outliers if o["sample"] == worst["sample"]), None)
                if prev is None:
                    outliers.append({**worst, "bin_sets": [setname]})
                else:
                    prev["bin_sets"].append(setname)
                    prev["mean_r_to_peers"] = max(prev["mean_r_to_peers"], worst["mean_r_to_peers"])
    result["outliers"] = outliers
    out_names = {o["sample"] for o in outliers}
    keep = [m for m in members if m not in out_names]
    judged = keep if (outliers and len(keep) >= 2) else members
    result["judged_members"] = judged
    med_by_set, band_by_set, ctrl_by_set = {}, {}, {}
    ctrl = [c for c in controls if c in idx]
    for setname, mats in corr.items():
        spx = mats["spearman"]
        pr_ = [spx[idx[a], idx[b]] for i, a in enumerate(judged) for b in judged[i + 1:]]
        med_by_set[setname] = float(np.nanmedian(pr_)) if pr_ and np.isfinite(pr_).any() else float("nan")
        band_by_set[setname] = "NA" if setname in uninformative else band(med_by_set[setname], bands["high"], bands["moderate"])
        if ctrl:
            ctrl_by_set[setname] = float(np.nanmedian([spx[idx[s], idx[c]] for s in judged for c in ctrl]))
    # Driver: the bin set with the best band; ties go to genome-wide (the calibrated view).
    order = sorted(corr, key=lambda k: (-BAND_RANK[band_by_set[k]], 0 if k == "genomewide" else 1, -(med_by_set[k] if med_by_set[k] == med_by_set[k] else -9)))
    primary = order[0]
    other = next((k for k in corr if k != primary), None)
    result.update({"primary_bin_set": primary, "other_bin_set": other, "median_r": med_by_set[primary], "median_r_other_bin_set": med_by_set.get(other, float("nan")) if other else float("nan"),
                   "median_r_by_bin_set": med_by_set, "band_by_bin_set": band_by_set, "min_r": float(np.nanmin([p[f"spearman_{primary}"] for p in pairs])),
                   "median_r_all_members": float(np.nanmedian([p[f"spearman_{primary}"] for p in pairs]))})
    sp = corr[primary]["spearman"]
    result["mean_r_to_peers"] = {s: float(np.nanmean([sp[idx[s], idx[t]] for t in members if t != s])) for s in members}
    contrasts = {}
    if other_ip:
        contrasts["median_r_other_conditions"] = float(np.nanmedian([sp[idx[s], idx[o]] for s in judged for o in other_ip]))
    if ctrl:
        contrasts["median_r_control"] = ctrl_by_set[primary]
    result["contrasts"] = contrasts
    med = med_by_set[primary]
    verdict = {"HIGH": "CONCORDANT", "MODERATE": "MODERATE", "LOW": "DISCORDANT", "NA": "INSUFFICIENT_DATA"}[band_by_set[primary]]
    if outliers:
        result["notes"].append(f"{', '.join(o['sample'] + ' [' + '+'.join(o['bin_sets']) + ']' for o in outliers)} disagree(s) with the other replicates (leave-one-out rule: mean Spearman to peers at least {delta:g} below the median of the others, in the listed bin set)." + (f" The remaining {len(keep)} replicates have a median Spearman of {med:.2f} ({primary})." if len(keep) >= 2 else ""))
    if "median_r_control" in contrasts and med <= contrasts["median_r_control"] + 0.05 and verdict != "INSUFFICIENT_DATA":
        verdict = "DISCORDANT"
        result["notes"].append(f"Replicates are not more similar to each other (median Spearman {med:.2f}, {primary}) than to the matched control ({contrasts['median_r_control']:.2f}): the enrichment is not reproducible in these bins.")
    elif outliers and len(keep) >= 2 and verdict in {"CONCORDANT", "MODERATE"}:
        verdict = "OUTLIER_PRESENT"
    if "median_r_other_conditions" in contrasts and med <= contrasts["median_r_other_conditions"]:
        result["notes"].append(f"Replicates are no more similar to each other ({med:.2f}) than to samples of other conditions of the same target ({contrasts['median_r_other_conditions']:.2f}). Either the conditions barely differ for this target or replicate variability (batch, depth) exceeds the condition effect; inspect the PCA.")
    if len(members) == 2 and verdict in {"DISCORDANT", "MODERATE"}:
        result["notes"].append("With only two replicates it is not possible to tell which one is atypical; a third replicate, or an independent check at known target loci, is needed.")
    result["verdict"] = verdict
    return result


def run(args: argparse.Namespace) -> int:
    """Run the replicate analysis from a samples table.

    Args:
        args (argparse.Namespace): Parsed command-line arguments.

    Returns:
        int: Exit status.
    """
    import pqc_plots as plots
    plots.set_label_mode(getattr(args, "labelMode", "sample"))
    log = pc.get_logger("pqc_replicates", args.verbose)
    doc = pc.load_thresholds(args.thresholds)
    cfg = doc["replicates"]
    df = pd.read_csv(args.samples, sep="\t", na_values=["NA"], keep_default_na=False, dtype={"control_sample": str, "bigwig": str, "peak_files": str, "lab_id": str})
    pc.set_lab_ids(pc.lab_ids_from_frame(df))
    df["is_control"] = df["is_control"].astype(bool)
    df = df[~df["excluded_by_user"].astype(bool)] if "excluded_by_user" in df.columns else df
    out = args.outDir
    out.mkdir(parents=True, exist_ok=True)
    assessment = None
    if args.assessment and Path(args.assessment).is_file():
        assessment = pc.load_json(args.assessment)
    peaks_cache: dict[str, pd.DataFrame | None] = {}

    def peak_path_of(sample: str) -> str | None:
        """Peak file of a sample used for concordance and ChIP-R: the controlled call for IPs, the no-control call for controls."""
        row = df[df["sample"] == sample].iloc[0]
        files = json.loads(row["peak_files"]) if isinstance(row.get("peak_files"), str) and row["peak_files"] else {}
        if not isinstance(row.get("peak_type"), str):
            return None
        key = f"{row['peak_type']}_{'noc' if row['is_control'] else 'ctrl'}"
        if key not in files:
            key = f"{row['peak_type']}_noc"
        return files.get(key)

    def peaks_of(sample: str) -> pd.DataFrame | None:
        if sample in peaks_cache:
            return peaks_cache[sample]
        path = peak_path_of(sample)
        row = df[df["sample"] == sample].iloc[0]
        peaks_cache[sample] = pk.read_peaks(path, row["peak_type"]) if path else None
        return peaks_cache[sample]

    # --- Peak concordance (needs no bigWigs) -------------------------------------------------------------------
    # Replicates are compared only within one target AND one replicate group (one condition of one antibody).
    # IP samples only: the control is not a replicate of the IPs.
    groups_tc: dict[tuple[str, str], list[str]] = {}
    for (target, g), d in df[~df["is_control"]].groupby(["target", "replicate_group"]):
        if len(d) >= 2:
            groups_tc[(str(target), str(g))] = d["sample"].tolist()
    peak_results, pair_rows = {}, []
    for (target, g), members in groups_tc.items():
        key = f"{target} / {g}"
        have = {m: p for m in members if (p := peaks_of(m)) is not None}
        res = {"key": key, "target": target, "group": g, "members": members, "n_with_peaks": len(have), "pairs": []}
        for i, a in enumerate(have):
            for b in list(have)[i + 1:]:
                st = peak_pair_stats(have[a], have[b], args.topPeaksCap)
                st.update({"target": target, "group": g, "a": a, "b": b})
                st["band"] = band(st["top_overlap"], cfg["peakOverlapBands"]["high"], cfg["peakOverlapBands"]["moderate"])
                res["pairs"].append(st)
                pair_rows.append(st)
        peak_results[key] = res
    pd.DataFrame(pair_rows).to_csv(out / "peak_pairs.tsv", sep="\t", index=False, na_rep="NA")
    chipr_files = {}
    for (target, g), members in groups_tc.items():
        files = {m: peak_path_of(m) for m in members if peak_path_of(m)}
        if len(files) >= 2:
            chipr_files[(target, g)] = files
    if args.noChipr:
        chipr = {"status": "NOT_RUN", "reason": "--noChipr was given; ChIP-R reproducible peaks were not computed.", "groups": []}
    else:
        chipr = pqc_chipr.run_all(chipr_files, out, args.chiprScript, args.chiprBinDir, log)
    for rec in chipr["groups"]:
        if f"{rec['target']} / {rec['group']}" in peak_results:
            peak_results[f"{rec['target']} / {rec['group']}"]["chipr"] = rec

    # --- Signal analysis ---------------------------------------------------------------------------------------
    with_bw = df[(df["bigwig"].astype(str) != "") & df["bigwig"].notna()]
    result: dict = {"parameters": {"binSize": args.binSize, "genomeFraction": args.genomeFraction, "seed": args.seed, "chroms": args.chroms,
                                   "blacklist": str(args.blacklistBed) if args.blacklistBed else None, "thresholds": str(args.thresholds or "bundled")},
                    "peak_concordance": peak_results, "chipr": {k: chipr[k] for k in ("status", "reason") if k in chipr}, "targets": {}, "skipped": []}
    if len(with_bw) < 2 or args.skipSignal:
        result["skipped"].append("signal analysis skipped: " + ("--skipSignal" if args.skipSignal else f"{len(with_bw)} sample(s) have a bigWig"))
        pc.write_json(out / "replicates.json", result)
        log.warning(result["skipped"][-1])
        return 0
    dominant = with_bw[~with_bw["is_control"]]["assay_class"].mode()
    bin_size = args.binSize or cfg["binSizeDefault"].get(dominant.iloc[0] if len(dominant) else "default", cfg["binSizeDefault"]["default"])
    result["parameters"]["binSizeUsed"] = bin_size
    names = with_bw["sample"].tolist()
    matrix, table, meta = read_bin_matrix(dict(zip(names, with_bw["bigwig"])), bin_size, args.chroms.split(",") if args.chroms else None,
                                          args.genomeFraction, args.seed, args.threads, args.blacklistBed, log,
                                          None if args.noCache else out / "bin_cache")
    result["bins"] = meta
    pos = matrix[matrix > 0]
    pseudo = max(1e-3, 0.1 * float(np.median(pos))) if len(pos) else 1.0
    result["parameters"]["pseudocount"] = pseudo
    col = {n: i for i, n in enumerate(names)}
    own_masks = {}
    for n in names:
        p = peaks_of(n)
        if p is not None:
            own_masks[n] = peak_bin_mask(table, bin_size, [p])
    prof = signal_profile(matrix, names, own_masks)
    prof.to_csv(out / "signal_profile.tsv", sep="\t", index=False, na_rep="NA")
    signal_curves(matrix, names).to_csv(out / "signal_curves.tsv", sep="\t", index=False, na_rep="NA")
    ctrl_of = {}
    if assessment:
        ctrl_of = {s: e.get("resolved_control") for s, e in assessment["samples"].items()}
    all_pairs, pca_rows, group_rows = [], [], []
    for target, tdf in with_bw[~with_bw["is_control"]].groupby("target"):
        ip = tdf["sample"].tolist()
        if len(ip) < 2:
            result["skipped"].append(f"target {target}: only one IP sample with a bigWig; no replicate or condition comparison possible")
            continue
        ctrls = sorted({ctrl_of.get(s) for s in ip if ctrl_of.get(s) in col})
        cols_t = [col[s] for s in ip + ctrls]
        names_t = ip + ctrls
        sub = matrix[:, cols_t]
        peaks_ip = [peaks_of(s) for s in ip if peaks_of(s) is not None]
        pmask = peak_bin_mask(table, bin_size, peaks_ip)
        sets = {"genomewide": sub[(sub > 0).any(axis=1)]}
        if pmask.sum() >= cfg.get("minPeakBins", 200):
            sets["peak_bins"] = sub[pmask]
        else:
            result["skipped"].append(f"target {target}: fewer than {cfg.get('minPeakBins', 200)} bins overlap IP peaks; peak-bin statistics not computed")
        nz = {k: {n: float((v[:, i] > 0).mean()) for i, n in enumerate(names_t)} for k, v in sets.items()}
        nz["genomewide"] = {n: float((matrix[:, col[n]] > 0).mean()) for n in names_t}
        idx = {n: i for i, n in enumerate(names_t)}
        corr = {k: corr_set(v, pseudo) for k, v in sets.items()}
        tinfo = {"samples": names_t, "n_bins": {k: int(v.shape[0]) for k, v in sets.items()}, "groups": {}, "pca": {}, "notes": []}
        n_groups = tdf["replicate_group"].nunique()
        if n_groups > 1:
            tinfo["notes"].append(f"{n_groups} replicate groups of target {target} are shown together (different conditions or antibodies): correlations between groups are not replicate concordance")
        sparse = [n for n in ip if nz["genomewide"].get(n, 1.0) < cfg.get("minNonzeroFraction", 0.0)]
        if sparse:
            tinfo["notes"].append("sparse signal (<" + f"{cfg.get('minNonzeroFraction', 0.0):.0%}" + " non-zero bins) in " + ", ".join(pc.display_label(n, 30) for n in sparse) + ": bin-level correlation is uninformative for them")
        for k, v in sets.items():
            sc, ev = pca_scores(v, pseudo)
            tinfo["pca"][k] = {"explained": ev.tolist(), "scores": {n: sc[i].tolist() for i, n in enumerate(names_t)}}
            for i, n in enumerate(names_t):
                pca_rows.append({"target": target, "bin_set": k, "sample": n, **{f"PC{j + 1}": float(sc[i, j]) for j in range(sc.shape[1])}})
            for kind, mat in corr[k].items():
                pd.DataFrame(mat, index=names_t, columns=names_t).to_csv(out / f"corr.{re.sub(r'[^A-Za-z0-9_.-]+', '_', str(target))}.{k}.{kind}.tsv", sep="\t", na_rep="NA")
        for g, gdf in tdf.groupby("replicate_group"):
            members = gdf["sample"].tolist()
            others = [s for s in ip if s not in members]
            gctrl = sorted({ctrl_of.get(s) for s in members if ctrl_of.get(s) in idx})
            if len(members) < 2:
                tinfo["groups"][g] = {"group": g, "members": members, "verdict": "NO_REPLICATE", "notes": ["a single sample; reproducibility cannot be assessed"]}
                continue
            gr = analyse_group(g, members, idx, corr, others, gctrl, cfg, nz)
            pr = peak_results.get(f"{target} / {g}")
            if pr and pr["pairs"]:
                tops = [p["top_overlap"] for p in pr["pairs"] if not math.isnan(p["top_overlap"])]
                gr["peak_top_overlap_median"] = float(np.median(tops)) if tops else float("nan")
                gr["peak_band"] = band(gr["peak_top_overlap_median"], cfg["peakOverlapBands"]["high"], cfg["peakOverlapBands"]["moderate"])
                if max((p["imbalance"] for p in pr["pairs"]), default=1) > 3:
                    gr["notes"].append("Peak counts of the replicates differ more than 3-fold; peak-overlap fractions are then asymmetric and depend on the caller's sensitivity, so the signal correlation is the more reliable statement.")
                if gr["verdict"] == "INSUFFICIENT_DATA" and gr["peak_band"] in {"HIGH", "MODERATE"}:
                    gr["notes"].append(f"Signal correlation could not be interpreted, but the strongest peaks overlap {gr['peak_band'].lower()}ly (median rank-matched top-peak overlap {gr['peak_top_overlap_median']:.2f}); this supports reproducibility of the strongest regions only.")
                if gr["verdict"] == "CONCORDANT" and gr["peak_band"] == "LOW":
                    gr["notes"].append("Signal correlates well but the called peaks overlap poorly: usually a calling-threshold or depth effect, not a signal disagreement.")
            all_pairs += gr["pairs"]
            group_rows.append({"target": target, "group": g, "n": len(members), "verdict": gr["verdict"], "median_spearman": gr["median_r"], "min_spearman": gr["min_r"],
                               "bin_set": gr["primary_bin_set"], "outliers": ",".join(o["sample"] for o in gr["outliers"]),
                               "peak_band": gr.get("peak_band", "NA")})
            tinfo["groups"][g] = gr
        result["targets"][str(target)] = tinfo
        if not args.noPlots:
            plots.replicate_figures(out, str(target), names_t, df.set_index("sample"), corr, tinfo, set(ctrls))
    pd.DataFrame(all_pairs).to_csv(out / "replicate_pairs.tsv", sep="\t", index=False, na_rep="NA")
    pd.DataFrame(group_rows).to_csv(out / "replicate_groups.tsv", sep="\t", index=False, na_rep="NA")
    pd.DataFrame(pca_rows).to_csv(out / "pca_scores.tsv", sep="\t", index=False, na_rep="NA")
    pc.write_json(out / "replicates.json", result)
    log.info("Wrote replicate analysis for %d target(s) to %s", len(result["targets"]), out)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Args:
        argv (list[str] | None): Argument list; defaults to sys.argv[1:].

    Returns:
        int: Exit status.
    """
    ap = argparse.ArgumentParser(description="Replicate reproducibility from bigWigs and peak files.")
    ap.add_argument("--samples", type=Path, required=True, help="samples.tsv from pqc_inputs.py")
    ap.add_argument("--outDir", type=Path, required=True)
    ap.add_argument("--assessment", type=Path, help="assessment.json (used to resolve controls).")
    ap.add_argument("--thresholds", type=Path, help="Override assets/thresholds.json")
    ap.add_argument("--binSize", type=int, help="Bin width in bp (default depends on the assay class: 500 TF/ATAC, 1500 narrow histone, 5000 broad).")
    ap.add_argument("--chroms", help="Comma-separated chromosomes (default: numbered autosomes + X).")
    ap.add_argument("--genomeFraction", type=float, default=1.0, help="Fraction of 1-Mb blocks to read, for speed (default 1.0 = whole genome).")
    ap.add_argument("--seed", type=int, default=20261104, help="Seed of the block selection (default 20261104).")
    ap.add_argument("--blacklistBed", type=Path, help="BED of regions whose bins are removed.")
    ap.add_argument("--threads", type=int, default=4, help="Worker processes for bigWig reading (default 4).")
    ap.add_argument("--topPeaksCap", type=int, default=20000, help="Upper bound of N in the rank-matched peak overlap (default 20000).")
    ap.add_argument("--skipSignal", action="store_true", help="Only compute peak-based concordance.")
    ap.add_argument("--noPlots", action="store_true")
    ap.add_argument("--noCache", action="store_true", help="Do not reuse or write per-sample bin vectors under <outDir>/bin_cache.")
    ap.add_argument("--labelMode", choices=["sample", "labId", "both"], default="sample",
                    help="Sample names in the figures: full sample name (default), lab ID only, or both.")
    ap.add_argument("--chiprScript", help="reproducible_peaks.py of the reproducible-peaks skill (default: CHIPR_SKILL_SCRIPT or PATH).")
    ap.add_argument("--chiprBinDir", help="Directory holding the chipr executable (default: CHIPR_BIN_DIR or PATH).")
    ap.add_argument("--noChipr", action="store_true", help="Do not run ChIP-R reproducible peaks.")
    ap.add_argument("--verbose", action="store_true")
    return run(ap.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
