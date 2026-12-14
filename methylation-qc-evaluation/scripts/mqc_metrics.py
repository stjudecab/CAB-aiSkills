#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: mqc_metrics.py
# Description:
# Delivered and derived per-sample methylation QC metrics.
#########################################################################
"""Per-sample metrics: delivered values (canonical summary, controls, Picard, M-bias) and values derived by this skill from
the per-CpG tables (coverage distribution, methylation distribution, replicate concordance)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

import mqc_generic as gen
import mqc_inputs as inp
from mqc_common import is_missing, to_float

NaN = float("nan")


# ----------------------------------------------------------------------------- controls
def load_control_profile(path: Path | None, profile: str | None) -> list[dict]:
    """Control expectations: rows with pattern (regex on contig), expected (methylated|unmethylated|informational|pct:<n>),
    tier (kit|generic). Comes from a user TSV (--controls) or a named profile in assets/control_profiles.json."""
    if path is not None:
        df = pd.read_csv(path, sep="\t", dtype=str).fillna("")
        return df.to_dict("records")
    return []


def named_profile(assets: Path, profile: str | None) -> list[dict]:
    """Control expectations of a named profile in assets/control_profiles.json.

    Args:
        assets (Path): Assets directory.
        profile (str | None): Profile name or None.

    Returns:
        list[dict]: Control rows (pattern, expected, tier); empty without a profile.

    Raises:
        QCInputError: For an unknown profile name.
    """
    if not profile:
        return []
    doc = json.loads((assets / "control_profiles.json").read_text())
    if profile not in doc["profiles"]:
        raise inp.QCInputError(f"unknown control profile {profile!r}; available: {', '.join(doc['profiles'])}")
    return doc["profiles"][profile]["controls"]


def expectation(contig: str, table: list[dict]) -> tuple[str, str]:
    """(expected, tier) of a contig from the first matching pattern; zymo amplicon names carry their expected percent."""
    amp = re.search(r"amp\d+\.(\d+)prcM", contig)
    for row in table:
        if re.search(row["pattern"], contig, flags=re.I):
            exp = row["expected"]
            if exp == "informational" and amp:
                exp = f"pct:{amp.group(1)}"
            return exp, row.get("tier", "generic")
    return "informational", "generic"


def control_metrics(spikes: pd.DataFrame | None, sample: str, table: list[dict], inverted: bool) -> dict:
    """Aggregate control results of one sample.

    A control counts only when its coverage reaches ``spike_min_cov``; a value reported without coverage (metrics-table
    route) counts as given and its coverage is shown as NA.

    Args:
        spikes (pd.DataFrame | None): Control rows.
        sample (str): Sample ID.
        table (list[dict]): Control expectations.
        inverted (bool): Percent-unmodified orientation.

    Returns:
        dict: Aggregated control metrics and per-control detail.
    """
    out = {"ctrl_unmeth_kit_max": NaN, "ctrl_unmeth_generic_max": NaN, "ctrl_meth_min": NaN, "ctrl_pct_maxdev": NaN,
           "ctrl_detail": []}
    if spikes is None:
        return out
    sub = spikes[spikes["sample"] == sample]
    for _, r in sub.iterrows():
        exp, tier = expectation(r["contig"], table)
        pct = r["observed_methylation_percentage"]
        cov, minc = r["total_coverage"], r["spike_min_cov"]
        usable = not is_missing(pct) and (is_missing(cov) or cov >= (minc if not is_missing(minc) else 0))
        if usable and inverted:
            pct = 100.0 - pct
        out["ctrl_detail"].append({"contig": r["contig"], "class": r.get("control_class", ""), "coverage": cov, "min_cov": minc,
                                   "observed_pct": pct if usable else NaN, "expected": exp, "tier": tier, "usable": bool(usable),
                                   "pipeline_status": r.get("status", "")})
        if not usable:
            continue
        if exp == "unmethylated":
            k = "ctrl_unmeth_kit_max" if tier == "kit" else "ctrl_unmeth_generic_max"
            out[k] = pct if is_missing(out[k]) else max(out[k], pct)
        elif exp == "methylated":
            out["ctrl_meth_min"] = pct if is_missing(out["ctrl_meth_min"]) else min(out["ctrl_meth_min"], pct)
        elif exp.startswith("pct:"):
            dev = abs(pct - float(exp[4:]))
            out["ctrl_pct_maxdev"] = dev if is_missing(out["ctrl_pct_maxdev"]) else max(out["ctrl_pct_maxdev"], dev)
    return out


# ----------------------------------------------------------------------------- delivered metrics
def library_metrics(summary: pd.DataFrame, sheet: pd.DataFrame, files_by_sample: dict, spikes, control_table) -> pd.DataFrame:
    """Library metrics per sample from the canonical summary, Picard files and controls.

    Args:
        summary (pd.DataFrame): Canonical summary indexed by sample.
        sheet (pd.DataFrame): Validated sample sheet.
        files_by_sample (dict): sample -> kind -> [Path].
        spikes (pd.DataFrame | None): Control rows.
        control_table (list[dict]): Control expectations.

    Returns:
        pd.DataFrame: One row per sample; missing evidence is NaN (never a default).
    """
    rows = {}
    for s in sheet.index:
        n = lambda c: inp.num(summary, s, c)  # noqa: E731
        inv = sheet.loc[s, "INVERTED"] == "yes"
        raw, trimmed = n("number_of_raw_reads"), n("number_of_reads_after_trimming")
        files = files_by_sample[s]
        ins = inp.parse_picard_metrics(files["picard_insert"][0], "InsertSizeMetrics") if files["picard_insert"] else {}
        gc = inp.parse_picard_metrics(files["picard_gc"][0], "GcBiasSummaryMetrics") if files["picard_gc"] else {}
        hs = inp.parse_picard_metrics(files["picard_hs"][0], "HsMetrics") if files["picard_hs"] else {}
        flip = (lambda v: 100.0 - v if (inv and not is_missing(v)) else v)  # noqa: E731
        targeted = sheet.loc[s, "SCOPE"] == "targeted"

        def pick(*cols):  # first delivered, non-missing column (targeted designs prefer the on-target ones)
            for c in cols:
                v = n(c)
                if not is_missing(v):
                    return v
            return NaN
        m = {
            "raw_reads": raw,
            "trim_retention_pct": 100.0 * trimmed / raw if raw and not is_missing(trimmed) else NaN,
            "raw_mapping_rate": n("raw_mapping_rate"),
            "properly_paired_pct": n("properly_paired_reads"),
            "analysis_ready_retention": n("analysis_ready_retention"),
            "duplication_rate": n("duplication_rate") if not is_missing(n("duplication_rate")) else n("picard_duplication_rate"),
            "chrM_pct": n("mapped_to_chrM_prc"),
            "sequencing_depth": n("sequencing_depth"),
            "cpg_nuclear_pct": flip(pick(*(("methylation_percentage_CpG_onTarget_nuclear", "methylation_percentage_CpG_nuclear") if targeted else ("methylation_percentage_CpG_nuclear", "methylation_percentage_CpG_onTarget_nuclear")))),
            "cpg_all_pct": flip(pick(*(("methylation_percentage_CpG_onTarget", "methylation_percentage_CpG_all") if targeted else ("methylation_percentage_CpG_all", "methylation_percentage_CpG_onTarget")))),
            "noncpg_pct": flip(pick(*(("methylation_percentage_nonCpG_onTarget", "methylation_percentage_nonCpG") if targeted else ("methylation_percentage_nonCpG", "methylation_percentage_nonCpG_onTarget")))),
            "avg_insert_size": n("average_insert_size"),
            "median_insert_size": to_float(ins.get("MEDIAN_INSERT_SIZE", NaN)) if ins else n("median_insert_size"),
            "at_dropout": to_float(gc.get("AT_DROPOUT", NaN)), "gc_dropout": to_float(gc.get("GC_DROPOUT", NaN)),
            "target_on_rate": to_float(hs.get("PCT_SELECTED_BASES", NaN)) if hs else n("target_on_rate"),
            "target_mean_cov": to_float(hs.get("MEAN_TARGET_COVERAGE", NaN)) if not is_missing(to_float(hs.get("MEAN_TARGET_COVERAGE", NaN))) else (pick("on_bait_sequencing_depth", "mean_target_coverage") if targeted else NaN),
            "on_target_read_rate": n("raw_mapping_rate_onTarget") if targeted else NaN,
            "target_frac_of_aligned": (n("raw_reads_mapped") / n("total_mapped_reads_unfiltered")) if not is_missing(n("raw_reads_mapped")) and not is_missing(n("total_mapped_reads_unfiltered")) and n("total_mapped_reads_unfiltered") > 0 else NaN,
            "target_cpg_ge10_frac": n("cpg_coverage_min10x") if targeted else NaN,
            "target_cpg_ge30_frac": n("cpg_coverage_min30x") if targeted else NaN,
            "target_pct_20x": to_float(hs.get("PCT_TARGET_BASES_20X", NaN)) if hs else n("pct_target_bases_20x"),
            "chg_pct": flip(n("methylation_percentage_CHG")), "chh_pct": flip(n("methylation_percentage_CHH")),
            "reported_cpg_mean_cov": n("reported_cpg_mean_cov"), "reported_cpg_ge10_frac": n("reported_cpg_ge10_frac"),
        }
        dup = m["duplication_rate"]
        m["effective_depth"] = m["sequencing_depth"] * (1 - dup) if not is_missing(dup) else NaN
        m.update({k: v for k, v in control_metrics(spikes, s, control_table, inv).items()})
        rows[s] = m
    return pd.DataFrame.from_dict(rows, orient="index")


# ----------------------------------------------------------------------------- M-bias
def mbias_metrics(files: dict | Path, sample: str | None = None) -> dict:
    """Largest deviation (percentage points) of retained read positions from the read's own interior median.

    Interior = positions 20..(len-20) (a quarter of the read for short reads); only positions with >= 1000 calls count.
    Retained positions follow the MethylDackel inclusion bounds in the M-bias log (R1 first, R1 last, R2 first, R2 last;
    0 = no limit) or, for a Bismark M-bias.txt, the ``--ignore`` options printed in the splitting report; without either,
    every position counts and ``mbias_bounds_known`` is False.

    Args:
        files (dict | Path): kind -> [Path] for one sample (uses ``mbias`` and ``mbias_log``), or a TwistBFX-style delivery
            directory together with ``sample``.
        sample (str | None): Sample ID when ``files`` is a delivery directory.

    Returns:
        dict: mbias_max_dev_pp, mbias_trimmed_frac, mbias_bounds_known, mbias_curves.
    """
    if sample is not None:
        files = inp.sample_files(Path(files), sample)
    out = {"mbias_max_dev_pp": NaN, "mbias_trimmed_frac": NaN, "mbias_bounds_known": False, "mbias_curves": None}
    if not files["mbias"]:
        return out
    df = inp.parse_mbias_tsv(files["mbias"][0])
    bounds = inp.parse_mbias_bounds(files["mbias_log"][0]) if files.get("mbias_log") else {}
    if not bounds and files.get("splitting_report") and set(df["strand"]) == {"ALL"}:  # Bismark: --ignore options of the extractor
        bounds = gen.parse_bismark_ignore(files["splitting_report"][0]) or {}
    out["mbias_bounds_known"] = bool(bounds)
    worst, kept_total, all_total, curves = 0.0, 0, 0, {}
    for (strand, read), g in df.groupby(["strand", "read"]):
        g = g.sort_values("pos")
        cov = (g["nM"] + g["nU"]).to_numpy(dtype=float)
        pct = np.where(cov > 0, 100.0 * g["nM"].to_numpy() / np.maximum(cov, 1), np.nan)
        pos = g["pos"].to_numpy()
        L = int(pos.max())
        b = bounds.get(strand)
        lo, hi = 1, L
        if b:
            first, last = (b[0], b[1]) if read == 1 else (b[2], b[3])
            lo = max(1, first) if first else 1
            hi = (L + last if last < 0 else min(L, last)) if last else L  # negative: read length minus N (Bismark --ignore_3prime)
        keep = (pos >= lo) & (pos <= hi)
        interior = (pos >= min(20, L // 4)) & (pos <= L - min(20, L // 4))
        ref = np.nanmedian(pct[interior & (cov >= 1000)]) if (interior & (cov >= 1000)).any() else np.nan
        curves[f"{strand} R{read}"] = {"pos": pos.tolist(), "pct": [None if np.isnan(v) else round(float(v), 2) for v in pct],
                                       "lo": lo, "hi": hi, "ref": None if np.isnan(ref) else float(ref)}
        if not np.isnan(ref):
            dev = np.abs(pct[keep & (cov >= 1000)] - ref)
            if dev.size:
                worst = max(worst, float(np.nanmax(dev)))
        kept_total += int(keep.sum())
        all_total += int(pos.size)
    out["mbias_max_dev_pp"] = worst
    out["mbias_trimmed_frac"] = 1 - kept_total / all_total if all_total else NaN
    out["mbias_curves"] = curves
    return out


# ----------------------------------------------------------------------------- CpG tables
def cpg_stats(df: pd.DataFrame) -> dict:
    """Coverage and methylation distribution of one sample from its CpG table.

    Args:
        df (pd.DataFrame): chrom, start, nM, nU (covered sites only).

    Returns:
        dict: site counts at >=1/5/10/30 reads, mean/median coverage, low/mid/high methylation fractions at >=10 reads,
        histograms, per-chromosome mean methylation and the autosome spread (percentage points).
    """
    cov = (df["nM"].to_numpy(dtype=np.int64) + df["nU"].to_numpy(dtype=np.int64))
    pct = np.where(cov > 0, 100.0 * df["nM"].to_numpy() / np.maximum(cov, 1), np.nan)
    ok10 = cov >= 10
    chrom = df["chrom"].astype(str).to_numpy()
    res = {"cpg_sites_ge1": int((cov >= 1).sum()), "cpg_sites_ge5": int((cov >= 5).sum()), "cpg_sites_ge10": int(ok10.sum()),
           "cpg_sites_ge30": int((cov >= 30).sum()), "cpg_mean_cov": float(cov.mean()) if cov.size else NaN,
           "cpg_median_cov": float(np.median(cov)) if cov.size else NaN,
           "meth_low_frac": float((pct[ok10] < 10).mean()) if ok10.any() else NaN,
           "meth_high_frac": float((pct[ok10] > 90).mean()) if ok10.any() else NaN,
           "meth_mid_frac": float(((pct[ok10] >= 10) & (pct[ok10] <= 90)).mean()) if ok10.any() else NaN,
           "cov_hist": np.bincount(np.minimum(cov, 100), minlength=101).tolist(),
           "meth_hist": np.histogram(pct[ok10], bins=np.linspace(0, 100, 21))[0].tolist() if ok10.any() else [0] * 20}
    chrom_mean = {}
    for c in pd.unique(chrom):
        sel = chrom == c
        tot = (df["nM"].to_numpy()[sel].sum() + df["nU"].to_numpy()[sel].sum())
        if tot:
            chrom_mean[c] = float(100.0 * df["nM"].to_numpy()[sel].sum() / tot)
    res["chrom_mean"] = chrom_mean
    auto = [v for k, v in chrom_mean.items() if re.fullmatch(r"(chr)?\d+", k)]
    res["autosome_range_pp"] = float(max(auto) - min(auto)) if len(auto) > 1 else NaN
    return res


def site_keys(df: pd.DataFrame, chrom_index: dict[str, int]) -> np.ndarray:
    """Integer key per site (chromosome code * 2^31 + 0-based start) for set operations.

    Args:
        df (pd.DataFrame): CpG table.
        chrom_index (dict[str, int]): chromosome -> code.

    Returns:
        np.ndarray: int64 keys, shape [sites].
    """
    codes = df["chrom"].astype(str).map(chrom_index).to_numpy(dtype=np.int64)
    return codes * (1 << 31) + df["start"].to_numpy(dtype=np.int64)


def pairwise_concordance(tables: dict[str, pd.DataFrame], min_cov: int = 10) -> pd.DataFrame:
    """ENCODE-style concordance for every sample pair: Pearson correlation of percent methylation at CpGs covered by at least
    ``min_cov`` reads in both samples, plus the number of shared sites and the mean absolute difference."""
    chroms = sorted({c for t in tables.values() for c in t["chrom"].astype(str).unique()})
    cidx = {c: i for i, c in enumerate(chroms)}
    prep = {}
    for s, t in tables.items():
        cov = t["nM"].to_numpy(dtype=np.int64) + t["nU"].to_numpy(dtype=np.int64)
        sel = cov >= min_cov
        prep[s] = (site_keys(t, cidx)[sel], (100.0 * t["nM"].to_numpy()[sel] / cov[sel]).astype(np.float32))
    names = list(tables)
    rows = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ka, pa = prep[a]
            kb, pb = prep[b]
            _, ia, ib = np.intersect1d(ka, kb, assume_unique=True, return_indices=True)
            if ia.size < 1000:
                r = mad = NaN
            else:
                x, y = pa[ia].astype(np.float64), pb[ib].astype(np.float64)
                r = float(np.corrcoef(x, y)[0, 1]) if x.std() > 0 and y.std() > 0 else NaN
                mad = float(np.abs(x - y).mean())
            rows.append({"a": a, "b": b, "shared_sites": int(ia.size), "pearson": r, "mean_abs_diff_pp": mad})
    return pd.DataFrame(rows)


def replicate_summary(pairs: pd.DataFrame, sheet: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Group table (members, min/median within-group Pearson) and the per-sample worst within-group partner correlation."""
    pc = {}
    for _, r in pairs.iterrows():
        pc[(r["a"], r["b"])] = pc[(r["b"], r["a"])] = r["pearson"]
    per_sample = pd.Series(NaN, index=sheet.index, dtype=float)
    rows = []
    for g, sub in sheet.groupby("GROUP", sort=False):
        ids = list(sub.index)
        within = [pc.get((a, b), NaN) for i, a in enumerate(ids) for b in ids[i + 1:]]
        within = [w for w in within if not is_missing(w)]
        for a in ids:
            vals = [pc.get((a, b), NaN) for b in ids if b != a]
            vals = [v for v in vals if not is_missing(v)]
            per_sample[a] = min(vals) if vals else NaN
        rows.append({"group": g, "n": len(ids), "members": ";".join(sub["NAME"]), "min_pairwise": min(within) if within else NaN,
                     "median_pairwise": float(np.median(within)) if within else NaN})
    return pd.DataFrame(rows).set_index("group"), per_sample
