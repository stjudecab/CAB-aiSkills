# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
# Part of the CAB-aiSkills `methylation-benchmark` skill. Released under the
# CreativeCommons BY-NC-SA 4.0 International License.
# File Name: mbench_compute.py
"""Benchmark statistics computed from projected CpG counts: per sample x arm, per sample pair of arms, per genomic
context, metaprofiles, cross-sample structure and replicate reproducibility.

All CpG-level statistics use the same CpG universe for every arm: the nuclear reference CpGs (chr1-22 and chrX;
chrY and chrM are reported separately). Definitions:
    depth d = nM + nU at a CpG (strands merged).
    beta = nM / d, a fraction in [0, 1], undefined when d = 0.
    weighted methylation = sum(nM) / sum(d) over a CpG set (read-weighted, %).
    site-mean methylation = mean(beta) over CpGs with d >= minCov (site-weighted, %).
    concordance at threshold k: statistics over CpGs with d >= k in both arms.
    Lin's CCC = 2 cov / (var_a + var_b + (mean_a - mean_b)^2) (agreement, not only correlation).
    two-proportion z = (bA - bB) / sqrt(p(1-p)(1/dA + 1/dB)), p = pooled beta; |z| > 3.29 is p < 0.001.
"""

from __future__ import annotations

import itertools
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from mbench_common import (CONTEXTS, CURVE_MAX_DEPTH, DEPTH_THRESHOLDS, GENE_FLANK_MAX, LOG, BenchInputError, check_finite,
                          load_counts)

RNG_SEED = 20261207
SUBSAMPLE_SPEARMAN = 2_000_000
# Tolerance at beta thresholds: betas are float32 ratios, so an exact 0.2 (e.g. 6/10 - 4/10) must not flip sides by rounding.
BETA_EPS = 1e-6
BETA_BINS = np.linspace(0, 1, 51)
HEX_BINS = 50
PROFILE_SPECS = {
    # name: (distance array, lower, upper, bin width bp, label)
    "TSS": ("dist_tss", -5000, 5000, 100, "Distance to TSS (bp, strand-oriented)"),
    "CGI": ("dist_cgi", -5000, 5000, 100, "Distance to CpG island centre (bp)"),
    "CTCF": ("dist_ctcf", -2000, 2000, 50, "Distance to CTCF-bound cCRE centre (bp)"),
}


# ----------------------------------------------------------------------------- loading
class Bench:
    """Container of the projected counts of every design row plus the reference masks.

    Attributes:
        design (pd.DataFrame): Design sheet.
        arms (list[str]): Arm labels in design order.
        depth (dict[tuple[str, str], np.ndarray]): (arm, sample_key) -> depth [n_cpg] uint32.
        meth (dict[tuple[str, str], np.ndarray]): (arm, sample_key) -> nM [n_cpg] uint32.
        nuclear (np.ndarray): bool mask [n_cpg] for chr1-22 + chrX.
        chrom_of (np.ndarray): chromosome code per CpG [n_cpg] (index into chroms).
    """

    def __init__(self, design: pd.DataFrame, counts_dir: Path, chroms: list[str], offsets: np.ndarray,
                 ctx: dict[str, np.ndarray]):
        """Load all counts.

        Args:
            design (pd.DataFrame): Validated design.
            counts_dir (Path): Directory with ``<arm>__<sample_key>.npz`` files.
            chroms (list[str]): Reference chromosomes.
            offsets (np.ndarray): Index offsets.
            ctx (dict[str, np.ndarray]): Context arrays.
        """
        self.design = design[design["INCLUDED"] == "yes"].copy()
        self.arms = list(dict.fromkeys(self.design["ARM"]))
        self.chroms, self.offsets, self.ctx = chroms, offsets, ctx
        n = int(offsets[-1])
        self.chrom_of = np.repeat(np.arange(len(chroms), dtype=np.int16), np.diff(offsets))
        nuc_codes = [i for i, c in enumerate(chroms) if c not in ("chrY", "chrM")]
        self.nuclear = np.isin(self.chrom_of, nuc_codes)
        self.depth, self.meth, self.meta = {}, {}, {}
        self.stem = {}
        self.universe = {"regions": None, "thin_to": None}
        for _, r in self.design.iterrows():
            key = (r["ARM"], r["SAMPLE_KEY"])
            stem = r["COUNTS_ID"] if r.get("COUNTS_ID", "") else f"{r['ARM']}__{r['SAMPLE_KEY']}"
            self.stem[key] = stem
            nm, nu, meta = load_counts(counts_dir / f"{stem}.npz")
            if nm.size != n:
                raise ValueError(f"{key}: counts length {nm.size} != reference {n}")
            self.meth[key], self.depth[key], self.meta[key] = nm, nm + nu, meta
        LOG.info("loaded %d sample x arm count vectors over %d CpGs", len(self.depth), n)

    def restrict(self, mask: np.ndarray, label: str) -> None:
        """Restrict the CpG universe of every statistic to ``mask`` (e.g. CpGs inside a capture panel).

        Args:
            mask (np.ndarray): bool [n_cpg], True for CpGs to keep.
            label (str): Description recorded in the metadata (file name, interval count, bp).

        Returns:
            None.
        """
        before = int(self.nuclear.sum())
        self.nuclear = self.nuclear & mask
        self.universe["regions"] = {"source": label, "n_cpg_nuclear_before": before,
                                    "n_cpg_nuclear_after": int(self.nuclear.sum())}
        LOG.info("CpG universe restricted to %s: %d -> %d nuclear CpGs", label, before, int(self.nuclear.sum()))

    def thin_to(self, target: str | float, rng_seed: int, skip_arms: tuple[str, ...] = ()) -> pd.DataFrame:
        """Binomially down-sample every count vector to a common mean depth over the CpG universe.

        Each read at each CpG is kept with probability target / mean_depth (per-CpG binomial thinning of the
        processed counts, equivalent in expectation to subsampling reads). Vectors already at or below the target
        are left unchanged and flagged. ``auto`` uses the lowest mean depth among ROLE=sample vectors of the arms that
        are thinned. Arms in ``skip_arms`` (e.g. a public reference methylome with low CpG depth) are neither thinned
        nor used for the automatic target.

        Args:
            target (str | float): Mean depth over the universe, or "auto".
            rng_seed (int): Seed of the generator.
            skip_arms (tuple[str, ...]): Arms left at their native depth.

        Returns:
            pd.DataFrame: per vector: mean depth before and after, keep fraction, below_target flag.
        """
        nuc = self.nuclear
        means = {k: float(self.depth[k][nuc].mean()) for k in self.depth}
        unknown = set(skip_arms) - set(self.arms)
        if unknown:
            raise BenchInputError(f"--thinSkipArms: unknown arm(s) {sorted(unknown)}; arms are {self.arms}")
        thinned = [k for k in self.keys("sample") if k[0] not in skip_arms]
        if not thinned:
            raise BenchInputError("--thinSkipArms leaves no arm to thin")
        if str(target) == "auto":
            tgt = min(means[k] for k in thinned)
        else:
            tgt = float(target)
        if tgt < 5:
            LOG.warning("thinning target %.2fx is below 5x; site-level statistics will rest on few CpGs", tgt)
        rng = np.random.default_rng(rng_seed)
        rows = []
        for k in self.depth:
            f = 1.0 if k[0] in skip_arms else min(1.0, tgt / max(means[k], 1e-9))
            if f < 1:
                m2, d2 = thin(self.meth[k], self.depth[k], f, rng)
                self.meth[k], self.depth[k] = m2, d2
            rows.append({"arm": k[0], "sample_key": k[1], "mean_depth_before": means[k], "keep_fraction": f,
                         "mean_depth_after": float(self.depth[k][nuc].mean()), "below_target": means[k] < tgt * 0.999,
                         "skipped": k[0] in skip_arms})
        self.universe["thin_to"] = tgt
        LOG.info("thinned all vectors to a mean depth of %.2fx over %d CpGs", tgt, int(nuc.sum()))
        return pd.DataFrame(rows)

    def beta(self, key: tuple[str, str]) -> np.ndarray:
        """Per-CpG methylation fraction (NaN where depth is 0).

        Args:
            key (tuple[str, str]): (arm, sample_key).

        Returns:
            np.ndarray: float32 [n_cpg].
        """
        d = self.depth[key]
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(d > 0, self.meth[key] / np.maximum(d, 1), np.nan).astype(np.float32)

    def keys(self, role: str | None = "sample") -> list[tuple[str, str]]:
        """Design keys, optionally restricted to a ROLE.

        Args:
            role (str | None): ROLE filter (None = all).

        Returns:
            list[tuple[str, str]]: (arm, sample_key) pairs in design order.
        """
        d = self.design if role is None else self.design[self.design["ROLE"] == role]
        return list(zip(d["ARM"], d["SAMPLE_KEY"]))


# ----------------------------------------------------------------------------- statistics helpers
def gini(depth: np.ndarray) -> float:
    """Gini coefficient of per-CpG depth (0 = perfectly even, 1 = all reads on one CpG).

    Args:
        depth (np.ndarray): Depth per CpG.

    Returns:
        float: Gini coefficient.
    """
    vals, counts = np.unique(np.asarray(depth, dtype=np.int64), return_counts=True)
    total = float((vals * counts).sum())
    if total <= 0:
        return np.nan
    # Exact Gini of the per-CpG depths: 1 - 2 x area under the Lorenz curve. The Lorenz curve is linear within a run
    # of equal values, so trapezoids over the distinct depths are exact (no depth cap, no binning).
    cum_n = np.concatenate([[0.0], np.cumsum(counts) / counts.sum()])
    cum_d = np.concatenate([[0.0], np.cumsum(vals * counts) / total])
    lorenz = float(((cum_d[1:] + cum_d[:-1]) * np.diff(cum_n)).sum() / 2)
    return float(1 - 2 * lorenz)


def agreement(a: np.ndarray, b: np.ndarray, rng: np.random.Generator) -> dict:
    """Agreement statistics of two beta vectors on the same CpGs.

    Args:
        a (np.ndarray): Beta of arm A, shape [n].
        b (np.ndarray): Beta of arm B, shape [n].
        rng (np.random.Generator): Generator for the Spearman subsample.

    Returns:
        dict: n, pearson, spearman, ccc, mae, rmse, mean_diff (B - A, beta units), frac_absdiff_gt_0.2.
    """
    n = a.size
    if n < 3:
        return {"n": n}
    a64, b64 = a.astype(np.float64), b.astype(np.float64)
    ma, mb = a64.mean(), b64.mean()
    va, vb = a64.var(), b64.var()
    cov = ((a64 - ma) * (b64 - mb)).mean()
    diff = b64 - a64
    sub = rng.choice(n, size=min(n, SUBSAMPLE_SPEARMAN), replace=False)
    ra, rb = rankdata(a64[sub]), rankdata(b64[sub])
    out = {"n": n, "pearson": cov / np.sqrt(va * vb) if va > 0 and vb > 0 else np.nan,
           "spearman": float(np.corrcoef(ra, rb)[0, 1]), "ccc": 2 * cov / (va + vb + (ma - mb) ** 2),
           "mae": float(np.abs(diff).mean()), "rmse": float(np.sqrt((diff ** 2).mean())),
           "mean_diff": float(diff.mean()), "frac_absdiff_gt_0.2": float((np.abs(diff) > 0.2 + BETA_EPS).mean())}
    return out


def thin(nm: np.ndarray, d: np.ndarray, fraction: float, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Binomially down-sample reads at every CpG (depth matching between arms).

    Args:
        nm (np.ndarray): Methylated counts.
        d (np.ndarray): Depth.
        fraction (float): Keep probability per read (0-1].
        rng (np.random.Generator): Random generator.

    Returns:
        tuple[np.ndarray, np.ndarray]: thinned nM and depth.
    """
    if fraction >= 1:
        return nm, d
    m2 = rng.binomial(nm, fraction).astype(np.uint32)
    u2 = rng.binomial(d - nm, fraction).astype(np.uint32)
    return m2, m2 + u2


def regions_mask(chroms: list[str], offsets: np.ndarray, pos: np.ndarray, bed: Path) -> tuple[np.ndarray, str]:
    """Mask of reference CpGs whose C lies inside any interval of a BED file (0-based, half-open).

    Args:
        chroms (list[str]): Reference chromosomes.
        offsets (np.ndarray): Index offsets [n_chrom+1].
        pos (np.ndarray): CpG C positions [n_cpg].
        bed (Path): BED file (first three columns used; gzip allowed; track/# lines skipped).

    Returns:
        tuple[np.ndarray, str]: bool mask [n_cpg] and a label (file, intervals, merged bp).

    Raises:
        BenchInputError: When the BED is missing or shares no chromosome with the reference.
    """
    if not Path(bed).exists():
        raise BenchInputError(f"--regions file not found: {bed}")
    import gzip
    opener = gzip.open if str(bed).endswith(".gz") else open
    recs = []
    with opener(bed, "rt") as fh:
        for line in fh:
            if not line.strip() or line.startswith(("#", "track", "browser")):
                continue
            f3 = line.rstrip("\n").split("\t")[:3]
            recs.append((f3[0], int(f3[1]), int(f3[2])))
    t = pd.DataFrame(recs, columns=[0, 1, 2])
    mask = np.zeros(int(offsets[-1]), dtype=bool)
    bp = 0
    for ci, c in enumerate(chroms):
        sub = t[t[0] == c].sort_values(1)
        if sub.empty:
            continue
        s, e = sub[1].to_numpy(), sub[2].to_numpy()
        e = np.maximum.accumulate(e)  # merge overlaps: running end
        a, z = offsets[ci], offsets[ci + 1]
        p = pos[a:z]
        j = np.searchsorted(s, p, side="right") - 1
        mask[a:z] = (j >= 0) & (p < e[np.clip(j, 0, None)])
        starts = np.maximum(s, np.concatenate([[0], e[:-1]]))
        bp += int(np.clip(e - starts, 0, None).sum())
    if not mask.any():
        raise BenchInputError(f"--regions {bed}: no reference CpG inside the intervals (chromosome names?)")
    return mask, f"{Path(bed).name} ({len(t)} intervals, {bp / 1e6:.1f} Mb merged)"


def pool_by_group(b: Bench) -> Bench:
    """Pseudo-bulk view: sum the counts of all ROLE=sample libraries of each (arm, GROUP).

    In protocol mode arms are different libraries, so replicate k of one arm has no natural partner in another arm.
    Pooling pairs arms by biological group (SAMPLE_KEY := GROUP) without an arbitrary replicate matching; per-library
    statistics (coverage, replicate concordance) keep using the unpooled vectors.

    Args:
        b (Bench): Loaded (and possibly restricted/thinned) benchmark.

    Returns:
        Bench: New container sharing masks and context, one vector per (arm, group).
    """
    pb = object.__new__(Bench)
    pb.chroms, pb.offsets, pb.ctx, pb.chrom_of, pb.nuclear = b.chroms, b.offsets, b.ctx, b.chrom_of, b.nuclear
    pb.arms, pb.universe, pb.stem = b.arms, b.universe, {}
    pb.depth, pb.meth, pb.meta = {}, {}, {}
    rows = []
    d = b.design[b.design["ROLE"] == "sample"]
    for (arm, grp), sub in d.groupby(["ARM", "GROUP"], sort=False):
        keys = [(arm, k) for k in sub["SAMPLE_KEY"]]
        pb.depth[(arm, grp)] = np.sum([b.depth[k].astype(np.uint64) for k in keys], axis=0).astype(np.uint32)
        pb.meth[(arm, grp)] = np.sum([b.meth[k].astype(np.uint64) for k in keys], axis=0).astype(np.uint32)
        pb.meta[(arm, grp)] = {"pooled_from": [k[1] for k in keys]}
        rows.append({"ARM": arm, "SAMPLE_KEY": grp, "GROUP": grp, "LABEL": grp, "ROLE": "sample", "INCLUDED": "yes",
                     "N_POOLED": len(keys)})
    pb.design = pd.DataFrame(rows)
    LOG.info("pooled %d libraries into %d (arm, group) vectors", len(d), len(rows))
    return pb


def cross_vs_within(b: Bench, pairs: list[tuple[str, str]], min_cov: int = 10, max_pairs: int = 9) -> pd.DataFrame:
    """Arm-vs-arm agreement of individual libraries compared with within-arm replicate agreement, per GROUP.

    For every GROUP present in both arms of a pair: agreement of library pairs across arms (A_i vs B_j) and of
    library pairs within arm A and within arm B (replicates), all at CpGs >= min_cov in both libraries. An excess
    of cross-arm over within-arm disagreement is the part of the difference attributable to the protocol rather
    than to library noise (rule: compare arm-vs-arm against replicate agreement in protocol mode).

    Args:
        b (Bench): Loaded benchmark (unpooled).
        pairs (list[tuple[str, str]]): Arm pairs.
        min_cov (int): Coverage in both libraries.
        max_pairs (int): Cap on library pairs evaluated per cell (deterministic order).

    Returns:
        pd.DataFrame: per (arm_a, arm_b, group, comparison in {cross, within_a, within_b}) median statistics and
        excess columns on the cross rows (cross MAE - mean of within MAEs; 1 - cross r / mean within r).
    """
    rng = np.random.default_rng(RNG_SEED + 5)
    nuc = b.nuclear
    d = b.design[b.design["ROLE"] == "sample"]
    cache: dict[tuple, dict] = {}

    def stat(k1, k2):
        ck = tuple(sorted([k1, k2]))
        if ck not in cache:
            d1, d2 = b.depth[k1][nuc], b.depth[k2][nuc]
            sel = (d1 >= min_cov) & (d2 >= min_cov)
            x = (b.meth[k1][nuc][sel] / np.maximum(d1[sel], 1)).astype(np.float32)
            y = (b.meth[k2][nuc][sel] / np.maximum(d2[sel], 1)).astype(np.float32)
            cache[ck] = agreement(x, y, rng)
        return cache[ck]

    rows = []
    for arm_a, arm_b in pairs:
        ga = d[d["ARM"] == arm_a].groupby("GROUP")["SAMPLE_KEY"].apply(list).to_dict()
        gb = d[d["ARM"] == arm_b].groupby("GROUP")["SAMPLE_KEY"].apply(list).to_dict()
        for grp in [g for g in ga if g in gb]:
            sets = {"cross": [((arm_a, x), (arm_b, y)) for x in ga[grp] for y in gb[grp]][:max_pairs],
                    "within_a": [((arm_a, x), (arm_a, y)) for x, y in itertools.combinations(ga[grp], 2)][:max_pairs],
                    "within_b": [((arm_b, x), (arm_b, y)) for x, y in itertools.combinations(gb[grp], 2)][:max_pairs]}
            res = {}
            for comp, lst in sets.items():
                if not lst:
                    continue
                st = pd.DataFrame([stat(k1, k2) for k1, k2 in lst])
                res[comp] = {"n_library_pairs": len(lst), **{c: float(st[c].median()) for c in st.columns if c != "n"},
                             "n_cpg_median": float(st["n"].median()) if "n" in st else np.nan}
                rows.append({"arm_a": arm_a, "arm_b": arm_b, "group": grp, "comparison": comp, **res[comp]})
            if "cross" in res and ("within_a" in res or "within_b" in res):
                w = [res[c] for c in ("within_a", "within_b") if c in res]
                rows[-len(res)].update({
                    "excess_mae": res["cross"].get("mae", np.nan) - float(np.mean([x.get("mae", np.nan) for x in w])),
                    "excess_1_minus_r": float(np.mean([x.get("pearson", np.nan) for x in w])) - res["cross"].get("pearson", np.nan)})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- per sample x arm
def sample_arm_stats(b: Bench, min_cov: int) -> tuple[pd.DataFrame, dict]:
    """Coverage and methylation summaries of every sample x arm on the nuclear CpG universe.

    Args:
        b (Bench): Loaded benchmark.
        min_cov (int): Coverage for site-level methylation statistics.

    Returns:
        tuple[pd.DataFrame, dict]: one row per (arm, sample_key); curves (coverage CDF, beta histogram, per-chromosome
        methylation) keyed by "arm|sample_key".
    """
    rows, curves = [], {}
    nuc = b.nuclear
    n_nuc = int(nuc.sum())
    chr_y = np.isin(b.chrom_of, [i for i, c in enumerate(b.chroms) if c == "chrY"])
    chr_m = np.isin(b.chrom_of, [i for i, c in enumerate(b.chroms) if c == "chrM"])
    chr_x = np.isin(b.chrom_of, [i for i, c in enumerate(b.chroms) if c == "chrX"])
    auto = nuc & ~chr_x
    for key in b.keys(None):
        d, m = b.depth[key][nuc], b.meth[key][nuc]
        beta = b.beta(key)[nuc]
        cov = d >= min_cov
        hi = d >= 10
        mean_d = float(d.mean())
        row = {"arm": key[0], "sample_key": key[1], "n_ref_cpg_nuclear": n_nuc, "mean_cpg_depth": mean_d,
               "median_cpg_depth": float(np.median(d)), "cv_cpg_depth": float(d.std() / mean_d) if mean_d else np.nan,
               "gini_cpg_depth": gini(d),
               "frac_depth_within_0.5x_2x_mean": float(((d >= 0.5 * mean_d) & (d <= 2 * mean_d)).mean()),
               "cpg_meth_weighted_pct": 100 * float(m.sum() / max(d.sum(), 1)),
               f"cpg_meth_sitemean_pct_ge{min_cov}x": 100 * float(np.nanmean(beta[cov])) if cov.any() else np.nan,
               "cpg_meth_median_pct_ge10x": 100 * float(np.nanmedian(beta[hi])) if hi.any() else np.nan,
               "frac_low_lt0.2_ge10x": float((beta[hi] < 0.2 - BETA_EPS).mean()) if hi.any() else np.nan,
               "frac_intermediate_0.2_0.8_ge10x": float(((beta[hi] >= 0.2 - BETA_EPS) & (beta[hi] <= 0.8 + BETA_EPS)).mean()) if hi.any() else np.nan,
               "frac_high_gt0.8_ge10x": float((beta[hi] > 0.8 + BETA_EPS).mean()) if hi.any() else np.nan,
               "chrX_to_autosome_depth": float(b.depth[key][chr_x].mean() / max(b.depth[key][auto].mean(), 1e-9)),
               "chrY_to_autosome_depth": float(b.depth[key][chr_y].mean() / max(b.depth[key][auto].mean(), 1e-9)),
               "chrM_mean_depth": float(b.depth[key][chr_m].mean()),
               "chrM_meth_weighted_pct": 100 * float(b.meth[key][chr_m].sum() / max(b.depth[key][chr_m].sum(), 1)),
               "projection_off_reference_calls": b.meta[key].get("calls_off_reference"),
               "projection_other_contig_calls": b.meta[key].get("calls_other_contigs")}
        for k in DEPTH_THRESHOLDS:
            row[f"frac_cpg_ge{k}x"] = float((d >= k).mean())
        rows.append(row)
        cdf = np.bincount(np.minimum(d, CURVE_MAX_DEPTH + 1).astype(np.int64), minlength=CURVE_MAX_DEPTH + 2)
        ge = 1 - np.concatenate([[0], np.cumsum(cdf)[:-1]]) / d.size  # fraction with depth >= k
        hist = np.histogram(beta[hi], bins=BETA_BINS)[0]
        per_chr = {}
        for ci, c in enumerate(b.chroms):
            sel = b.chrom_of == ci
            per_chr[c] = 100 * float(b.meth[key][sel].sum() / max(b.depth[key][sel].sum(), 1))
        curves["|".join(key)] = {"depth_ge": ge[:CURVE_MAX_DEPTH + 1].tolist(),
                                 "beta_hist_ge10x": (hist / max(hist.sum(), 1)).tolist(), "chrom_meth_pct": per_chr}
    return pd.DataFrame(rows), curves


# ----------------------------------------------------------------------------- pairwise between arms
def arm_pairs(b: Bench, reference_arm: str | None) -> list[tuple[str, str]]:
    """Arm pairs to compare: (reference, other) for every other arm, or all unordered pairs without a reference.

    Args:
        b (Bench): Loaded benchmark.
        reference_arm (str | None): Reference arm label.

    Returns:
        list[tuple[str, str]]: (A, B) pairs; differences are reported as B - A.
    """
    if reference_arm:
        return [(reference_arm, a) for a in b.arms if a != reference_arm]
    return list(itertools.combinations(b.arms, 2))


def pairwise_stats(b: Bench, pairs: list[tuple[str, str]], depth_match: bool) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Per-sample comparisons of two arms: coverage overlap and depth agreement, methylation concordance across
    coverage thresholds, Bland-Altman summary, 2D density and statistically discordant CpGs.

    Args:
        b (Bench): Loaded benchmark.
        pairs (list[tuple[str, str]]): Arm pairs (A, B).
        depth_match (bool): Also compute concordance after binomially thinning the deeper arm to the shallower
            arm's mean depth (fair comparison of protocols sequenced to different depths).

    Returns:
        tuple[pd.DataFrame, pd.DataFrame, dict]: summary per (pair, sample); concordance per threshold (long);
        curves (2D histogram, Bland-Altman bins) keyed by "A|B|sample_key".
    """
    rng = np.random.default_rng(RNG_SEED)
    nuc = b.nuclear
    rows, thr_rows, curves = [], [], {}
    for arm_a, arm_b in pairs:
        keys_a = {k for a, k in b.depth if a == arm_a}
        keys_b = {k for a, k in b.depth if a == arm_b}
        for sk in [k for k in dict.fromkeys(b.design["SAMPLE_KEY"]) if k in keys_a and k in keys_b]:
            ka, kb = (arm_a, sk), (arm_b, sk)
            da, db = b.depth[ka][nuc], b.depth[kb][nuc]
            ma, mb = b.meth[ka][nuc], b.meth[kb][nuc]
            row = {"arm_a": arm_a, "arm_b": arm_b, "sample_key": sk}
            for k in (1, 10):
                ca, cb = da >= k, db >= k
                row.update({f"both_ge{k}x": int((ca & cb).sum()), f"a_only_ge{k}x": int((ca & ~cb).sum()),
                            f"b_only_ge{k}x": int((~ca & cb).sum()), f"neither_ge{k}x": int((~ca & ~cb).sum())})
            either = (da > 0) | (db > 0)
            la, lb = np.log1p(da[either].astype(np.float64)), np.log1p(db[either].astype(np.float64))
            row["depth_pearson_log1p"] = float(np.corrcoef(la, lb)[0, 1])
            both1 = (da > 0) & (db > 0)
            row["depth_ratio_b_over_a_median"] = float(np.median(db[both1] / da[both1]))
            row["mean_depth_a"], row["mean_depth_b"] = float(da.mean()), float(db.mean())
            row["identical_calls_frac_ge1x"] = float(((da == db) & (ma == mb))[both1].mean())
            with np.errstate(invalid="ignore", divide="ignore"):
                ba, bb = ma / np.maximum(da, 1), mb / np.maximum(db, 1)
            for k in DEPTH_THRESHOLDS:
                sel = (da >= k) & (db >= k)
                st = agreement(ba[sel].astype(np.float32), bb[sel].astype(np.float32), rng)
                thr_rows.append({"arm_a": arm_a, "arm_b": arm_b, "sample_key": sk, "min_cov": k, "matched": False, **st})
            sel = (da >= 10) & (db >= 10)
            x, y = ba[sel], bb[sel]
            st10 = agreement(x.astype(np.float32), y.astype(np.float32), rng)
            row.update({f"{k}_ge10x": v for k, v in st10.items()})
            # Two-proportion z per CpG: discordance beyond binomial sampling noise (reads assumed independent).
            p = (ma[sel] + mb[sel]) / (da[sel] + db[sel])
            se = np.sqrt(p * (1 - p) * (1 / da[sel] + 1 / db[sel]))
            with np.errstate(invalid="ignore", divide="ignore"):
                z = np.where(se > 0, (bb[sel] - ba[sel]) / se, 0.0)
            row["frac_discordant_z3.29_ge10x"] = float((np.abs(z) > 3.29).mean())
            row["frac_discordant_z3.29_b_higher"] = float((z > 3.29).mean())
            row["frac_discordant_z3.29_a_higher"] = float((z < -3.29).mean())
            h2 = np.histogram2d(x, y, bins=HEX_BINS, range=[[0, 1], [0, 1]])[0]
            mean_ab, diff_ab = (x + y) / 2, y - x
            bins = np.linspace(0, 1, 21)
            idx = np.clip(np.digitize(mean_ab, bins) - 1, 0, 19)
            ba_rows = []
            for i in range(20):
                v = diff_ab[idx == i]
                ba_rows.append([float(np.median(v)) if v.size else None, float(np.quantile(v, 0.05)) if v.size else None,
                                float(np.quantile(v, 0.25)) if v.size else None, float(np.quantile(v, 0.75)) if v.size else None,
                                float(np.quantile(v, 0.95)) if v.size else None, int(v.size)])
            curves[f"{arm_a}|{arm_b}|{sk}"] = {"hist2d_ge10x": h2.astype(np.int64).tolist(),
                                               "bland_altman": ba_rows, "ba_bin_edges": bins.tolist()}
            if depth_match:
                fa, fb = min(1.0, row["mean_depth_b"] / max(row["mean_depth_a"], 1e-9)), min(1.0, row["mean_depth_a"] / max(row["mean_depth_b"], 1e-9))
                tma, tda = thin(ma, da, fa, rng)
                tmb, tdb = thin(mb, db, fb, rng)
                with np.errstate(invalid="ignore", divide="ignore"):
                    thin_ba, thin_bb = tma / np.maximum(tda, 1), tmb / np.maximum(tdb, 1)
                for k in DEPTH_THRESHOLDS:
                    sel = (tda >= k) & (tdb >= k)
                    st = agreement(thin_ba[sel].astype(np.float32), thin_bb[sel].astype(np.float32), rng)
                    thr_rows.append({"arm_a": arm_a, "arm_b": arm_b, "sample_key": sk, "min_cov": k, "matched": True,
                                     "thin_a": fa, "thin_b": fb, "frac_ge10x_a": float((tda >= 10).mean()),
                                     "frac_ge10x_b": float((tdb >= 10).mean()), **st})
            rows.append(row)
            LOG.info("pair %s vs %s, %s: r=%.4f MAE=%.4f n=%d", arm_a, arm_b, sk, st10.get("pearson", np.nan),
                     st10.get("mae", np.nan), st10.get("n", 0))
    return pd.DataFrame(rows), pd.DataFrame(thr_rows), curves


# ----------------------------------------------------------------------------- genomic context
def context_stats(b: Bench, pairs: list[tuple[str, str]], min_cov: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Coverage and methylation per genomic-context class, per sample x arm, and pairwise agreement per class.

    Args:
        b (Bench): Loaded benchmark.
        pairs (list[tuple[str, str]]): Arm pairs.
        min_cov (int): Coverage for site-mean methylation.

    Returns:
        tuple[pd.DataFrame, pd.DataFrame]: per (arm, sample, context, class); per (pair, sample, context, class).
    """
    rng = np.random.default_rng(RNG_SEED + 1)
    nuc = b.nuclear
    rows, prow = [], []
    dims = {k: b.ctx[k][nuc] for k in CONTEXTS}
    dims["ctcf_bound"] = b.ctx["ctcf_bound"][nuc]
    labels = dict(CONTEXTS, ctcf_bound=["not_bound", "CTCF_bound"])
    for key in b.keys(None):
        d, m = b.depth[key][nuc], b.meth[key][nuc]
        genome_mean = max(float(d.mean()), 1e-9)
        with np.errstate(invalid="ignore", divide="ignore"):
            beta = np.where(d >= min_cov, m / np.maximum(d, 1), np.nan)
        for dim, codes in dims.items():
            n_cls = np.bincount(codes, minlength=len(labels[dim]))
            sum_d = np.bincount(codes, weights=d, minlength=len(labels[dim]))
            sum_m = np.bincount(codes, weights=m, minlength=len(labels[dim]))
            ok = ~np.isnan(beta)
            sum_b = np.bincount(codes[ok], weights=beta[ok], minlength=len(labels[dim]))
            n_b = np.bincount(codes[ok], minlength=len(labels[dim]))
            n10 = np.bincount(codes[d >= 10], minlength=len(labels[dim]))
            for i, lab in enumerate(labels[dim]):
                if n_cls[i] == 0:
                    continue
                rows.append({"arm": key[0], "sample_key": key[1], "context": dim, "class": lab, "n_ref_cpg": int(n_cls[i]),
                             "frac_ge10x": n10[i] / n_cls[i], "mean_depth": sum_d[i] / n_cls[i],
                             "relative_depth": sum_d[i] / n_cls[i] / genome_mean,
                             "meth_weighted_pct": 100 * sum_m[i] / max(sum_d[i], 1),
                             f"meth_sitemean_pct_ge{min_cov}x": 100 * sum_b[i] / n_b[i] if n_b[i] else np.nan})
    for arm_a, arm_b in pairs:
        for sk in dict.fromkeys(b.design["SAMPLE_KEY"]):
            ka, kb = (arm_a, sk), (arm_b, sk)
            if ka not in b.depth or kb not in b.depth:
                continue
            da, db = b.depth[ka][nuc], b.depth[kb][nuc]
            sel = (da >= 10) & (db >= 10)
            ba = (b.meth[ka][nuc][sel] / da[sel]).astype(np.float32)
            bb = (b.meth[kb][nuc][sel] / db[sel]).astype(np.float32)
            for dim, codes in dims.items():
                cs = codes[sel]
                for i, lab in enumerate(labels[dim]):
                    w = cs == i
                    if w.sum() < 100:
                        continue
                    st = agreement(ba[w], bb[w], rng)
                    prow.append({"arm_a": arm_a, "arm_b": arm_b, "sample_key": sk, "context": dim, "class": lab, **st})
    return pd.DataFrame(rows), pd.DataFrame(prow)


def profile_stats(b: Bench, min_cov: int, flank_bp: int = 2000, flank_bins: int = 20, body_bins: int = 50) -> dict:
    """Metaprofiles of site-mean methylation and relative depth around TSS, CGI and CTCF sites and along gene bodies.

    The gene-body profile follows the deepTools ``computeMatrix scale-regions`` layout: an upstream flank of
    ``flank_bp`` in ``flank_bins`` equal bins (absolute distance to the TSS), the body TSS -> TES scaled to
    ``body_bins`` bins, and a downstream flank like the upstream one (absolute distance to the TES).

    Args:
        b (Bench): Loaded benchmark.
        min_cov (int): Coverage for a CpG to contribute methylation.
        flank_bp (int): Flank length (bp) up- and downstream of the gene body.
        flank_bins (int): Bins per flank.
        body_bins (int): Bins for the scaled gene body.

    Returns:
        dict: {profile: {"x": bin centres, "xlabel": str, "series": {"arm|sample": {"meth": [...], "depth": [...]}}}};
            the gene-body entry also has ``layout`` (flank_bp, flank_bins, body_bins).

    Raises:
        BenchInputError: When the reference lacks ``dist_gene`` or the layout is invalid.
    """
    if "dist_gene" not in b.ctx:
        raise BenchInputError("reference context has no dist_gene array (built before mbench 0.2.0); rebuild it with "
                              "`mbench.py reference` into a new --refDir")
    if not (0 < flank_bp <= GENE_FLANK_MAX) or flank_bins < 1 or body_bins < 1:
        raise BenchInputError(f"invalid gene-body layout: --geneFlank must be 1..{GENE_FLANK_MAX} bp, bins >= 1")
    nuc = b.nuclear
    out = {}
    bins_by = {}
    for name, (arr, lo, hi, w, lab) in PROFILE_SPECS.items():
        dist = b.ctx[arr][nuc].astype(np.int64)
        edges = np.arange(lo, hi + w, w)
        idx = np.digitize(dist, edges) - 1
        idx[(dist < lo) | (dist >= hi)] = -1
        bins_by[name] = (idx, ((edges[:-1] + edges[1:]) / 2).tolist(), lab, edges.size - 1)
    gb = b.ctx["genebody"][nuc].astype(np.float32)
    dg = b.ctx["dist_gene"][nuc].astype(np.int64)
    F, nf, nbody = int(flank_bp), int(flank_bins), int(body_bins)
    gidx = np.full(gb.size, -1, dtype=np.int64)
    up = (dg < 0) & (dg >= -F)
    gidx[up] = np.minimum((dg[up] + F) * nf // F, nf - 1)
    inside = (dg == 0) & ~np.isnan(gb)
    gidx[inside] = nf + np.minimum((gb[inside] * nbody).astype(np.int64), nbody - 1)
    down = (dg > 0) & (dg <= F)
    gidx[down] = nf + nbody + np.minimum((dg[down] - 1) * nf // F, nf - 1)
    bins_by["gene_body"] = (gidx, list(range(2 * nf + nbody)),
                            f"Scaled gene body: TSS to TES in {nbody} bins; {F / 1000:g} kb flanks in {nf} bins of "
                            f"{F / nf:g} bp", 2 * nf + nbody)
    for name, (idx, centres, lab, nb) in bins_by.items():
        series = {}
        valid = idx >= 0
        for key in b.keys(None):
            d, m = b.depth[key][nuc], b.meth[key][nuc]
            gm = max(float(d.mean()), 1e-9)
            use = valid & (d >= min_cov)
            with np.errstate(invalid="ignore", divide="ignore"):
                beta = m[use] / d[use]
            sb = np.bincount(idx[use], weights=beta, minlength=nb)
            nb_ = np.bincount(idx[use], minlength=nb)
            sd = np.bincount(idx[valid], weights=d[valid], minlength=nb)
            nd = np.bincount(idx[valid], minlength=nb)
            series["|".join(key)] = {"meth": (100 * sb / np.maximum(nb_, 1)).round(3).tolist(),
                                     "depth": (sd / np.maximum(nd, 1) / gm).round(4).tolist(), "n": nb_.tolist()}
        out[name] = {"x": centres, "xlabel": lab, "series": series}
    out["gene_body"]["layout"] = {"flank_bp": F, "flank_bins": nf, "body_bins": nbody}
    return out


# ----------------------------------------------------------------------------- cross-sample structure, replicates
def cross_sample(b: Bench, min_cov: int, max_sites: int = 2_000_000) -> dict:
    """Correlation matrix, PCA and clustering of all sample x arm profiles on CpGs covered >= min_cov in all of them.

    Args:
        b (Bench): Loaded benchmark.
        min_cov (int): Coverage required in every sample x arm.
        max_sites (int): Random subsample of shared CpGs used for PCA.

    Returns:
        dict: labels, pearson matrix, pca coordinates (PC1-3) with explained variance, n_sites.
    """
    keys = b.keys("sample")
    nuc = b.nuclear
    # Libraries too shallow to share CpGs >= min_cov with the rest (e.g. a 1x spike-in library) would empty the
    # common set; drop them (lowest coverage first) until at least 10,000 shared CpGs remain, and record them.
    frac = {k: float((b.depth[k][nuc] >= min_cov).mean()) for k in keys}
    dropped = []
    while True:
        common = np.ones(int(nuc.sum()), dtype=bool)
        for k in keys:
            common &= b.depth[k][nuc] >= min_cov
        if common.sum() >= 10_000 or len(keys) <= 3:
            break
        worst = min(keys, key=lambda k: frac[k])
        keys = [k for k in keys if k != worst]
        dropped.append("|".join(worst))
    if dropped:
        LOG.warning("cross-sample structure: dropped low-coverage vectors %s", dropped)
    n_sites = int(common.sum())
    if n_sites < 1000 or len(keys) < 3:
        return {"labels": ["|".join(k) for k in keys], "n_sites": n_sites, "note": "too few shared CpGs or samples",
                "dropped_low_coverage": dropped}
    mat = np.vstack([(b.meth[k][nuc][common] / b.depth[k][nuc][common]).astype(np.float32) for k in keys])
    check_finite("beta matrix", "cross-sample correlation", mat)
    corr = np.corrcoef(mat)
    rng = np.random.default_rng(RNG_SEED + 2)
    cols = rng.choice(n_sites, size=min(n_sites, max_sites), replace=False)
    x = mat[:, cols] - mat[:, cols].mean(axis=0, keepdims=True)  # x: [n_samplearm, n_sites], centred per CpG
    u, s, _ = np.linalg.svd(x, full_matrices=False)
    var = s ** 2 / (s ** 2).sum()
    pcs = u[:, :3] * s[:3]
    return {"labels": ["|".join(k) for k in keys], "pearson": corr.round(5).tolist(), "n_sites": n_sites,
            "min_cov": min_cov, "dropped_low_coverage": dropped, "pca": pcs.round(5).tolist(), "pca_var": var[:3].round(5).tolist()}


def replicate_stats(b: Bench) -> pd.DataFrame:
    """Within-arm reproducibility of replicates (pairs of samples sharing GROUP) at CpGs >= 10x in both.

    Args:
        b (Bench): Loaded benchmark.

    Returns:
        pd.DataFrame: one row per (arm, group, sample pair) with agreement statistics.
    """
    rng = np.random.default_rng(RNG_SEED + 3)
    nuc = b.nuclear
    rows = []
    d = b.design[b.design["ROLE"] == "sample"]
    for arm in b.arms:
        da = d[d["ARM"] == arm]
        for grp, sub in da.groupby("GROUP", sort=False):
            for s1, s2 in itertools.combinations(sub["SAMPLE_KEY"], 2):
                d1, d2 = b.depth[(arm, s1)][nuc], b.depth[(arm, s2)][nuc]
                sel = (d1 >= 10) & (d2 >= 10)
                x = (b.meth[(arm, s1)][nuc][sel] / d1[sel]).astype(np.float32)
                y = (b.meth[(arm, s2)][nuc][sel] / d2[sel]).astype(np.float32)
                rows.append({"arm": arm, "group": grp, "sample_1": s1, "sample_2": s2, **agreement(x, y, rng)})
    return pd.DataFrame(rows)


def library_table(design: pd.DataFrame, lib: dict, sample_stats: pd.DataFrame) -> pd.DataFrame:
    """Combine delivered library metrics with the CpG-derived metrics (computed identically for every arm).

    Args:
        design (pd.DataFrame): Design.
        lib (dict): (arm, sample_key) -> library metrics.
        sample_stats (pd.DataFrame): Output of :func:`sample_arm_stats`.

    Returns:
        pd.DataFrame: one row per (arm, sample_key).
    """
    rows = []
    for _, r in design[design["INCLUDED"] == "yes"].iterrows():
        rows.append({"arm": r["ARM"], "sample_key": r["SAMPLE_KEY"], "label": r["LABEL"], "group": r["GROUP"],
                     "role": r["ROLE"], **lib.get((r["ARM"], r["SAMPLE_KEY"]), {})})
    return pd.DataFrame(rows).merge(sample_stats, on=["arm", "sample_key"], how="left")


def metric_deltas(libtab: pd.DataFrame, pairs: list[tuple[str, str]]) -> pd.DataFrame:
    """Long table of every numeric metric for arms A and B per sample with difference and ratio.

    Args:
        libtab (pd.DataFrame): Output of :func:`library_table`.
        pairs (list[tuple[str, str]]): Arm pairs.

    Returns:
        pd.DataFrame: arm_a, arm_b, sample_key, metric, value_a, value_b, diff_b_minus_a, ratio_b_over_a.
    """
    num = [c for c in libtab.columns if c not in ("arm", "sample_key", "label", "group", "role")
           and pd.api.types.is_numeric_dtype(libtab[c])]
    rows = []
    for arm_a, arm_b in pairs:
        A = libtab[libtab.arm == arm_a].set_index("sample_key")
        B = libtab[libtab.arm == arm_b].set_index("sample_key")
        for sk in A.index.intersection(B.index):
            for c in num:
                va, vb = A.at[sk, c], B.at[sk, c]
                rows.append({"arm_a": arm_a, "arm_b": arm_b, "sample_key": sk, "metric": c, "value_a": va,
                             "value_b": vb, "diff_b_minus_a": vb - va,
                             "ratio_b_over_a": vb / va if va not in (0, np.nan) and not pd.isna(va) and va != 0 else np.nan})
    return pd.DataFrame(rows)


def mbias_stats(mbias: dict) -> tuple[pd.DataFrame, dict]:
    """Residual M-bias inside the retained read positions per sample x arm.

    Args:
        mbias (dict): (arm, sample_key) -> (table, bounds) from :func:`mbench_ingest.mbias_table`.

    Returns:
        tuple[pd.DataFrame, dict]: summary rows (max absolute deviation of beta from the interior median, in
        percentage points, within retained positions) and curves keyed by "arm|sample_key".
    """
    rows, curves = [], {}
    for (arm, sk), (df, bounds) in mbias.items():
        if df is None:
            continue
        curves[f"{arm}|{sk}"] = {"bounds": bounds, "tracks": {}}
        worst = 0.0
        for (strand, read), g in df.groupby(["strand", "read"]):
            g = g.sort_values("pos")
            tot = g["nM"] + g["nU"]
            beta = (100 * g["nM"] / tot.where(tot > 0)).to_numpy()
            pos = g["pos"].to_numpy()
            curves[f"{arm}|{sk}"]["tracks"][f"{strand}/R{read}"] = {"pos": pos.tolist(),
                                                                    "meth": np.nan_to_num(beta, nan=-1).round(3).tolist()}
            b4 = bounds.get(strand)
            first, last = (b4[0], b4[1]) if b4 and read == 1 else ((b4[2], b4[3]) if b4 else (0, 0))
            keep = np.ones(pos.size, bool)
            if first:
                keep &= pos >= first
            if last:
                keep &= pos <= last
            interior = (pos > 20) & (pos < pos.max() - 20)
            med = np.nanmedian(beta[interior]) if interior.any() else np.nanmedian(beta)
            dev = np.nanmax(np.abs(beta[keep & (tot.to_numpy() > 1000)] - med)) if (keep & (tot.to_numpy() > 1000)).any() else np.nan
            worst = np.nanmax([worst, dev])
        rows.append({"arm": arm, "sample_key": sk, "mbias_max_dev_pp_retained": worst, "bounds": str(bounds)})
    return pd.DataFrame(rows), curves
