#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: expr_qc_metrics.py
# Description:
# Per-sample, per-group and dataset metrics for expression-qc-evaluation.
#########################################################################
"""Per-sample, per-group and dataset metrics for expression-qc-evaluation."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from expr_qc_common import is_missing

RRNA_BIOTYPES = ("rRNA", "Mt_rRNA", "rRNA_pseudogene")
MITO_PATTERN = r"^(?:MT-|mt-)"
NAN = float("nan")


def metricColumn(metrics: pd.DataFrame, name: str, samples: list[str]) -> pd.Series:
    """Canonical metric column for the samples as floats; NaN when the inputs lack it.

    Args:
        metrics: Canonical per-sample metrics (from ``expr_qc_layouts``).
        name: Canonical metric name.
        samples: Sample IDs.

    Returns:
        pd.Series: Values indexed by sample.
    """
    if name in metrics.columns:
        return pd.to_numeric(metrics[name].reindex(samples), errors="coerce").astype(float)
    return pd.Series(NAN, index=samples)


def strand_from_fractions(forward: float, reverse: float) -> tuple[float, str]:
    """(dominant fraction of strand-assigned reads, strand label) from forward/reverse fractions."""
    if any(math.isnan(v) for v in (forward, reverse)) or forward + reverse <= 0:
        return NAN, "unknown"
    dominant = max(forward, reverse) / (forward + reverse)
    if dominant < 0.6:
        return dominant, "unstranded"
    return dominant, "forward" if forward >= reverse else "reverse"


def downsampled_detection(counts: pd.DataFrame, samples: list[str], depth: int = 5_000_000, min_count: int = 5,
                          seed: int = 1) -> tuple[pd.Series, int]:
    """Genes with at least min_count reads after downsampling every sample to a common depth.

    Raw detection (CPM > 1) rises as depth falls and noise grows; downsampling every sample to the same number of
    fragments (multinomial draw from its own expression profile, fixed seed) removes the depth dependence, so the
    result measures library complexity. The depth is capped at the smallest library of the run.
    """
    rng = np.random.default_rng(seed)
    used = int(min(depth, counts[samples].sum().min()))
    found = {}
    for s in samples:
        c = counts[s].values.astype(float)
        draw = rng.multinomial(used, c / c.sum())
        found[s] = int((draw >= min_count).sum())
    return pd.Series(found), used


def library_metrics(report: pd.DataFrame, counts: pd.DataFrame, symbols: pd.Series, biotypes: pd.Series | None,
                    sheet: pd.DataFrame, infer: dict | None = None, tin: dict | None = None, matrix_type: str = "counts",
                    strand_label: str = "Automapper") -> pd.DataFrame:
    """Library and composition metrics for the samples of the sample sheet.

    Args:
        report: Canonical per-sample metrics (reads_raw, aligned_reads, mapped_pct, dup_pct, strand and region shares, ...).
        counts: Gene x sample matrix (counts, CPM or TPM).
        symbols: Gene symbols indexed like ``counts``.
        biotypes: Gene biotypes or None when the inputs have none.
        sheet: Sample sheet indexed by ID.
        infer: RSeQC infer_experiment results by sample.
        tin: Median TIN by sample.
        matrix_type: ``counts``, ``cpm`` or ``tpm``; library-size metrics need counts, composition needs counts or CPM.
        strand_label: Name of the pipeline-reported strandedness source (shown as ``strand_source``).

    Returns:
        pd.DataFrame: One row per sample; missing evidence stays NaN.
    """
    infer, tin = infer or {}, tin or {}
    samples = list(sheet.index)
    out = pd.DataFrame(index=samples)
    for col in ("NAME", "GROUP", "TARGET", "TREATMENT", "INCLUDED", "REPLICATE_TYPE", "PAIRED", "EXPECTED_STRAND", "REPLICATE", "BATCH"):
        out[col.lower()] = sheet[col] if col in sheet.columns else ""
    out["report_status"] = report["report_status"].reindex(samples).fillna("") if "report_status" in report.columns else ""

    out["reads_raw"] = metricColumn(report, "reads_raw", samples)
    out["aligned_reads"] = metricColumn(report, "aligned_reads", samples)
    paired = sheet["PAIRED"] == "yes"
    halved = pd.Series(np.where(paired, out["aligned_reads"] / 2.0, out["aligned_reads"]), index=samples)
    direct = metricColumn(report, "aligned_fragments", samples)
    out["aligned_fragments"] = direct.where(direct.notna(), halved)
    out["mapped_pct"] = metricColumn(report, "mapped_pct", samples)
    out["unique_mapped_pct"] = metricColumn(report, "unique_mapped_pct", samples)
    out["multi_mapped_pct"] = metricColumn(report, "multi_mapped_pct", samples)
    out["dup_pct"] = metricColumn(report, "dup_pct", samples)

    rev = metricColumn(report, "reverse_stranded_pct", samples)
    fwd = metricColumn(report, "forward_stranded_pct", samples)
    out["reverse_stranded_pct"], out["forward_stranded_pct"] = rev, fwd
    out["strand_unassigned_pct"] = (100.0 - rev - fwd).clip(lower=0)
    reported = [strand_from_fractions(fwd[s], rev[s]) for s in samples]
    labels = report["strandedness_observed"].reindex(samples).fillna("") if "strandedness_observed" in report.columns \
        else pd.Series("", index=samples)
    out["reported_dominant_fraction"] = [a[0] for a in reported]
    out["reported_strand"] = [a[1] if a[1] != "unknown" or not labels[s] else
                              {"reverse": "reverse", "forward": "forward", "unstranded": "unstranded"}.get(labels[s], "unknown")
                              for a, s in zip(reported, samples)]
    out["rseqc_dominant_fraction"] = [infer[s]["dominant_fraction"] if s in infer else NAN for s in samples]
    out["rseqc_strand"] = [infer[s]["strand"] if s in infer else "" for s in samples]
    use_rseqc = [s in infer for s in samples]
    out["strand_source"] = np.where(use_rseqc, "RSeQC", strand_label)
    out["strand_dominant_fraction"] = np.where(use_rseqc, out["rseqc_dominant_fraction"], out["reported_dominant_fraction"])
    out["strand_observed"] = np.where(use_rseqc, out["rseqc_strand"], out["reported_strand"])
    out["strand_source_disagreement"] = (out["reported_dominant_fraction"] - out["rseqc_dominant_fraction"]).abs()
    matches = []
    for s in samples:
        expected, observed = sheet.loc[s, "EXPECTED_STRAND"], out.loc[s, "strand_observed"]
        if expected == "unstranded":
            matches.append("n/a")
        elif observed in ("", "unknown"):
            matches.append(NAN)
        else:
            matches.append(bool(observed == expected))
    out["strand_matches_protocol"] = pd.Series(matches, index=samples, dtype=object)
    expected_pct = []
    for s in samples:
        e = sheet.loc[s, "EXPECTED_STRAND"]
        if e == "unstranded":
            expected_pct.append("n/a")
        elif s in infer:
            expected_pct.append(100.0 * (infer[s]["reverse"] if e == "reverse" else infer[s]["forward"])
                                if is_missing(rev[s]) else (rev[s] if e == "reverse" else fwd[s]))
        else:
            expected_pct.append(rev[s] if e == "reverse" else fwd[s])
    out["expected_strand_pct"] = pd.Series(expected_pct, index=samples, dtype=object)

    out["coding_pct"] = metricColumn(report, "coding_pct", samples)
    out["utr_pct"] = metricColumn(report, "utr_pct", samples)
    out["intron_pct"] = metricColumn(report, "intron_pct", samples)
    out["intergenic_pct"] = metricColumn(report, "intergenic_pct", samples)
    out["rrna_pct"] = metricColumn(report, "rrna_pct", samples)
    direct_exonic = metricColumn(report, "exonic_pct", samples)
    out["exonic_pct"] = direct_exonic.where(direct_exonic.notna(), out["coding_pct"] + out["utr_pct"])
    out["five_three_bias"] = metricColumn(report, "five_three_bias", samples)
    out["genes_detected_reported"] = metricColumn(report, "genes_detected_reported", samples)

    sub = counts[samples]
    lib = sub.sum()
    cpm = sub / lib * 1e6
    is_counts = matrix_type == "counts"
    share_ok = matrix_type in ("counts", "cpm")
    out["counted_fragments"] = lib if is_counts else NAN
    out["genes_detected"] = (cpm > 1).sum()
    if is_counts:
        ds_detected, ds_depth = downsampled_detection(counts, samples)
        out["detection_depth"] = ds_depth
        out["genes_detected_ds"] = ds_detected
        med = float(ds_detected.median())
        out["genes_detected_ratio"] = ds_detected / med if med > 0 else NAN
        per_aligned = out["counted_fragments"] / out["aligned_fragments"]
        out["quantified_per_aligned"] = per_aligned
        med_q = float(per_aligned.median()) if per_aligned.notna().any() else NAN
        out["quantified_ratio"] = per_aligned / med_q if med_q > 0 else NAN
    else:
        for col in ("detection_depth", "genes_detected_ds", "genes_detected_ratio", "quantified_per_aligned", "quantified_ratio"):
            out[col] = NAN
    mito = symbols.reindex(sub.index).astype(str).str.match(MITO_PATTERN).fillna(False).values
    if share_ok and mito.any():
        out["mito_pct"] = sub[mito].sum() / lib * 100
    else:
        out["mito_pct"] = metricColumn(report, "mito_pct_reported", samples)
    if share_ok and biotypes is not None:
        bt = biotypes.reindex(sub.index)
        out["rrna_biotype_pct"] = sub[bt.isin(RRNA_BIOTYPES).fillna(False).values].sum() / lib * 100
        out["protein_coding_pct"] = sub[(bt == "protein_coding").fillna(False).values].sum() / lib * 100
    else:
        out["rrna_biotype_pct"] = NAN
        out["protein_coding_pct"] = NAN
    if share_ok:
        out["top10_gene_pct"] = sub.apply(lambda x: x.nlargest(10).sum()) / lib * 100
        out["top1_gene_pct"] = sub.max() / lib * 100
    else:
        out["top10_gene_pct"] = NAN
        out["top1_gene_pct"] = NAN
    out["top1_gene"] = [symbols.get(sub[s].idxmax(), sub[s].idxmax()) for s in samples]
    out["tin_median"] = [tin.get(s, NAN) for s in samples]
    return out


def expression_matrices(counts: pd.DataFrame, samples: list[str], min_cpm: float = 1.0,
                        min_samples: int | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(CPM for all genes, log2(CPM+1) for genes with CPM > min_cpm in at least min_samples samples)."""
    sub = counts[samples]
    cpm = sub / sub.sum() * 1e6
    need = min_samples if min_samples is not None else min(5, len(samples))
    keep = (cpm > min_cpm).sum(axis=1) >= need
    return cpm, np.log2(cpm[keep] + 1.0)


def spearman_matrix(log2cpm: pd.DataFrame) -> pd.DataFrame:
    """Gene-level Spearman correlation between samples (ENCODE replicate concordance measure)."""
    return log2cpm.corr(method="spearman")


def rle_summary(log2cpm: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Relative log expression: (deviations genes x samples, per-sample median/IQR summary)."""
    dev = log2cpm.sub(log2cpm.median(axis=1), axis=0)
    q25, q75 = dev.quantile(0.25), dev.quantile(0.75)
    summ = pd.DataFrame({"rle_median": dev.median(), "rle_q25": q25, "rle_q75": q75, "rle_iqr": q75 - q25})
    summ["rle_median_abs"] = summ["rle_median"].abs()
    return dev, summ


def replicate_stats(cor: pd.DataFrame, sheet: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, dict]:
    """Replicate concordance by GROUP.

    Returns (groups table, per-sample replicate_spearman, per-group exclusion medians).
    The per-sample value is the pair correlation for groups of two and the median correlation with the peers
    for groups of three or more (NaN for singletons). ``excl`` holds, for each member of groups of three or
    more, the median pairwise correlation of the remaining members, which is what lets one outlier be named.
    """
    per_sample = pd.Series(NAN, index=sheet.index, dtype=float)
    rows, excl = [], {}
    for group, members_idx in sheet.groupby("GROUP", sort=False).groups.items():
        members = [m for m in sheet.index if m in set(members_idx)]
        n = len(members)
        pairs = [(a, b, float(cor.loc[a, b])) for i, a in enumerate(members) for b in members[i + 1:]]
        values = [p[2] for p in pairs]
        if n >= 2:
            if n == 2:
                per_sample[members] = values[0]
            else:
                for m in members:
                    per_sample[m] = float(np.median([cor.loc[m, o] for o in members if o != m]))
                excl[group] = {m: float(np.median([cor.loc[a, b] for i, a in enumerate(members) if a != m
                                                   for b in members[i + 1:] if b != m])) for m in members}
        types = set(sheet.loc[members, "REPLICATE_TYPE"])
        rows.append({"group": group, "n": n, "members": ";".join(members),
                     "replicate_type": "anisogenic" if "anisogenic" in types else "isogenic",
                     "median_pairwise": float(np.median(values)) if values else NAN,
                     "min_pairwise": float(np.min(values)) if values else NAN})
    return pd.DataFrame(rows).set_index("group"), per_sample, excl


def pca_scores(log2cpm: pd.DataFrame, ntop: int = 500) -> tuple[pd.DataFrame, np.ndarray]:
    """PCA (SVD) on the ntop most variable genes: (PC1/PC2/PC3 scores, % variance of those PCs)."""
    top = log2cpm.var(axis=1).sort_values(ascending=False).index[:ntop]
    x = log2cpm.loc[top].T.values
    x = x - x.mean(axis=0)
    u, s, _ = np.linalg.svd(x, full_matrices=False)
    k = 3
    scores = np.zeros((x.shape[0], k))
    take = min(k, len(s))
    scores[:, :take] = u[:, :take] * s[:take]
    pct = np.zeros(k)
    total = float((s ** 2).sum())
    if total > 0:
        pct[:take] = (s[:take] ** 2) / total * 100
    return pd.DataFrame(scores, index=log2cpm.columns, columns=["PC1", "PC2", "PC3"]), pct


def pca_outlier_ratio(scores: pd.DataFrame, groups: pd.Series) -> pd.Series:
    """Leave-one-out PCA outlier ratio, defined for groups of three or more ('n/a' otherwise).

    For each sample: its PC1/PC2 distance from the centroid of the other members of its group, divided by the mean
    distance of those other members from their own centroid. A value near 1 means the sample sits as close to the
    group as its peers do to each other. (A plain z-score of the distance to the group centroid is bounded for
    small groups and would never flag anything.)
    """
    out = pd.Series("n/a", index=scores.index, dtype=object)
    for g in groups.unique():
        members = [s for s in groups.index if groups[s] == g and s in scores.index]
        if len(members) < 3:
            continue
        for m in members:
            others = scores.loc[[o for o in members if o != m], ["PC1", "PC2"]]
            centre = others.mean()
            spread = float(np.sqrt(((others - centre) ** 2).sum(axis=1)).mean())
            dist = float(np.sqrt(((scores.loc[m, ["PC1", "PC2"]] - centre) ** 2).sum()))
            out[m] = dist / spread if spread > 0 else NAN
    return out


def knockdown_table(counts: pd.DataFrame, symbols: pd.Series, sheet: pd.DataFrame, targets: pd.DataFrame,
                    control: str = "SCR") -> pd.DataFrame:
    """log2FC of each target gene, knockdown vs control, within each treatment (all listed samples)."""
    if (sheet["TARGET"] == "").all():
        raise ValueError("knockdown check needs a TARGET column in the sample sheet")
    samples = list(sheet.index)
    log2 = np.log2(counts[samples] / counts[samples].sum() * 1e6 + 1.0)
    treatments = sorted(set(sheet["TREATMENT"])) or [""]
    rows = []
    for _, t in targets.iterrows():
        idx = symbols.index[symbols == t["gene_symbol"]]
        if len(idx) == 0:
            rows.append(dict(target=t["target"], gene_symbol=t["gene_symbol"], treatment="all", log2fc=NAN,
                             n_kd=0, n_ctrl=0, note="gene symbol not found"))
            continue
        gene = log2.loc[idx].mean()
        for treat in treatments:
            in_t = sheet.index[sheet["TREATMENT"] == treat]
            kd = [s for s in in_t if sheet.loc[s, "TARGET"] == t["target"]]
            ctl = [s for s in in_t if sheet.loc[s, "TARGET"] == control]
            note = "" if kd and ctl else "missing knockdown or control samples"
            rows.append(dict(target=t["target"], gene_symbol=t["gene_symbol"], treatment=treat or "all",
                             log2fc=float(gene[kd].mean() - gene[ctl].mean()) if not note else NAN,
                             n_kd=len(kd), n_ctrl=len(ctl), note=note))
    return pd.DataFrame(rows)
