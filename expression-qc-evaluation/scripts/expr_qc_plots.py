#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: expr_qc_plots.py
# Description:
# Static figures for expression-qc-evaluation.
#########################################################################
"""Static figures for expression-qc-evaluation.

Every figure has a title, labelled axes with units, a legend where several series are shown, the Okabe-Ito
colour-blind-safe palette, a 300-dpi PNG, a vector PDF and a 130-dpi ``*.web.png`` for embedding in the
HTML report. Point labels never overlap: they are moved apart with adjustText.
"""

from __future__ import annotations

import contextlib
import io
import logging
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from adjustText import adjust_text  # noqa: E402

from expr_qc_common import (GROUP_COLOURS, MARKERS, OKABE_ITO, STATUS_COLOURS, VERDICT_COLOURS,  # noqa: E402
                            safe)

plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9, "axes.spines.top": False,
                     "axes.spines.right": False, "figure.dpi": 100, "legend.frameon": False,
                     "pdf.fonttype": 42})


LOG = logging.getLogger("expr_qc")

# metric columns each figure needs (at least one sample with a value in each listed set)
FIGURE_NEEDS = {"depth": [("aligned_fragments", "mapped_pct")], "strand": [("reverse_stranded_pct", "forward_stranded_pct")],
                "composition": [("coding_pct", "utr_pct", "intron_pct", "intergenic_pct", "rrna_pct", "protein_coding_pct")],
                "mapping_dup": [("mapped_pct",), ("dup_pct",)], "detection": [("counted_fragments",), ("genes_detected_ds",)]}


# ------------------------------------------------------------------ helpers ----

def safe_figure(key: str, func, *args) -> dict | None:
    """Draw one figure; skip it (logged) when its metrics are absent or drawing fails.

    Args:
        key: Figure key (see ``FIGURE_NEEDS``).
        func: Figure function.
        *args: Arguments of the figure function; the metrics table is found among them by its ``name`` column.

    Returns:
        dict | None: Paths of the written files, or None when skipped.
    """
    metrics = next((a for a in args if isinstance(a, pd.DataFrame) and "name" in a.columns), None)
    for needed in FIGURE_NEEDS.get(key, []):
        if metrics is not None and not any(c in metrics.columns and pd.to_numeric(metrics[c], errors="coerce").notna().any()
                                           for c in needed):
            LOG.info("Figure %s skipped: no sample has %s", key, " or ".join(needed))
            return None
    try:
        return func(*args)
    except Exception as exc:  # a figure must not abort the evaluation; the dashboard still shows the data
        LOG.warning("Figure %s failed and was skipped: %s", key, exc)
        plt.close("all")
        return None


def finish(fig: plt.Figure, note: str = "", legend_pad: float = 0.0) -> None:
    """Lay the figure out and add a wrapped footnote below it (no overlap with the axes)."""
    if note:
        wrapped = textwrap.fill(note, 120)
        lines = wrapped.count("\n") + 1
        fig.tight_layout(rect=(0, 0.02 + 0.03 * lines + legend_pad, 1, 1))
        fig.text(0.5, 0.005 + legend_pad, wrapped, ha="center", va="bottom", fontsize=6.5, color="#a40000")
    else:
        fig.tight_layout(rect=(0, legend_pad, 1, 1))


def save(fig: plt.Figure, base: Path) -> dict[str, str]:
    """Save a figure as 300-dpi PNG, PDF and a 130-dpi web PNG; return the three paths."""
    base.parent.mkdir(parents=True, exist_ok=True)
    paths = {"png": f"{base}.png", "pdf": f"{base}.pdf", "web": f"{base}.web.png"}
    fig.savefig(paths["png"], dpi=300, bbox_inches="tight")
    fig.savefig(paths["pdf"], bbox_inches="tight")
    fig.savefig(paths["web"], dpi=130, bbox_inches="tight")
    plt.close(fig)
    return paths


def repel_labels(ax: plt.Axes, texts: list) -> None:
    """Move point labels apart so that they overlap neither each other nor the points."""
    if texts:
        with contextlib.redirect_stdout(io.StringIO()):  # adjustText prints iteration diagnostics
            adjust_text(texts, ax=ax, expand=(1.2, 1.4), arrowprops=dict(arrowstyle="-", color="#666666", lw=0.5))


def order_samples(metrics: pd.DataFrame) -> list[str]:
    """Samples ordered by group (groups in sample-sheet order, members in sheet order)."""
    seen: dict[str, list[str]] = {}
    for s in metrics.index:
        seen.setdefault(metrics.loc[s, "group"], []).append(s)
    return [s for members in seen.values() for s in members]


def point_styles(metrics: pd.DataFrame) -> dict:
    """Colour and marker per sample plus legends.

    Colour encodes TARGET and marker encodes TREATMENT when the sample sheet has them (at most eight targets);
    otherwise colour/marker encode the GROUP.
    """
    targets = [t for t in dict.fromkeys(metrics["target"]) if t]
    treatments = [t for t in dict.fromkeys(metrics["treatment"]) if t]
    styles, colour_leg, marker_leg = {}, {}, {}
    if targets and len(targets) <= len(OKABE_ITO):
        cmap = {t: OKABE_ITO[i] for i, t in enumerate(targets)}
        mmap = {t: MARKERS[i % len(MARKERS)] for i, t in enumerate(treatments)}
        for s in metrics.index:
            styles[s] = (cmap.get(metrics.loc[s, "target"], "#999999"), mmap.get(metrics.loc[s, "treatment"], "o"))
        colour_leg = {f"target {t}": c for t, c in cmap.items()}
        marker_leg = {f"treatment {t}": m for t, m in mmap.items()}
    else:
        groups = list(dict.fromkeys(metrics["group"]))
        for i, g in enumerate(groups):
            colour_leg[f"group {g}"] = OKABE_ITO[i % len(OKABE_ITO)]
        for s in metrics.index:
            i = groups.index(metrics.loc[s, "group"])
            styles[s] = (OKABE_ITO[i % len(OKABE_ITO)], MARKERS[(i // len(OKABE_ITO)) % len(MARKERS)])
    return {"styles": styles, "colours": colour_leg, "markers": marker_leg}


def style_handles(ps: dict, extra: list | None = None) -> list:
    """Legend handles for the colour and marker encodings (plus extra handles)."""
    handles = [plt.Line2D([], [], marker="o", ls="", color=c, markeredgecolor="black", label=k)
               for k, c in ps["colours"].items()]
    handles += [plt.Line2D([], [], marker=m, ls="", color="white", markeredgecolor="black", label=k)
                for k, m in ps["markers"].items()]
    return handles + (extra or [])


def verdict_handles() -> list:
    return [plt.Line2D([], [], marker="s", ls="", color=c, markeredgecolor="black", label=v)
            for v, c in VERDICT_COLOURS.items()]


def rule_lines(rules_doc: dict, rule_id: str) -> list[tuple[float, str, str]]:
    """(value, label, colour) for the WARN and FAIL lines of a rule."""
    rule = next(r for r in rules_doc["rules"] if r["id"] == rule_id)
    out = []
    if rule.get("warn") is not None:
        out.append((rule["warn"], f"WARN {rule['warn']:g}", STATUS_COLOURS["WARN"]))
    if rule.get("fail") is not None:
        out.append((rule["fail"], f"FAIL {rule['fail']:g}", STATUS_COLOURS["FAIL"]))
    return out


def bar_panel(ax: plt.Axes, order: list[str], metrics: pd.DataFrame, values: pd.Series, colours: list[str],
              ylabel: str, title: str, lines: list | None = None) -> None:
    """Bar chart per sample with group separators and rule lines."""
    x = np.arange(len(order))
    ax.bar(x, [values[s] for s in order], color=colours, edgecolor="black", linewidth=0.4, width=0.8)
    ax.set_xticks(x, [metrics.loc[s, "name"] for s in order], rotation=60, ha="right", fontsize=7)
    ax.set_xlim(-0.7, len(order) - 0.3)
    groups = [metrics.loc[s, "group"] for s in order]
    for i in range(1, len(order)):
        if groups[i] != groups[i - 1]:
            ax.axvline(i - 0.5, color="#cccccc", lw=0.6, zorder=0)
    for v, label, colour in lines or []:
        ax.axhline(v, ls="--", color=colour, lw=1)
        ax.text(1.005, v, label, transform=ax.get_yaxis_transform(), ha="left", va="center", fontsize=7, color=colour,
                clip_on=False)
    ax.set_ylabel(ylabel)
    ax.set_title(title, loc="left")


def figureWidth(n: int) -> float:
    return max(7.0, 0.36 * n + 3.0)


# ------------------------------------------------------------------ figures ----

def figure_depth_mapping(out: Path, metrics: pd.DataFrame, verdicts: pd.DataFrame, rules: dict) -> dict:
    order = order_samples(metrics)
    col = [VERDICT_COLOURS[verdicts.loc[s, "verdict"]] for s in order]
    fig, axes = plt.subplots(2, 1, figsize=(figureWidth(len(order)), 7.6))
    bar_panel(axes[0], order, metrics, metrics["aligned_fragments"] / 1e6, col, "aligned reads or mate-pairs (millions)",
              "A. Sequencing depth", [(v / 1e6, l.replace(f"{v:g}", f"{v / 1e6:g} M"), c) for v, l, c in
                                      rule_lines(rules, "depth")])
    bar_panel(axes[1], order, metrics, metrics["mapped_pct"], col, "reads aligned (%)", "B. Alignment rate",
              rule_lines(rules, "mapping"))
    axes[1].set_ylim(0, 100)
    fig.legend(handles=verdict_handles(), loc="lower center", ncol=5, fontsize=7, bbox_to_anchor=(0.5, 0.0))
    finish(fig, "Bars are coloured by the sample verdict; dashed lines are the rule limits (see Methods for evidence grades).",
           legend_pad=0.05)
    return save(fig, out / "figures" / "depth_and_mapping")


def figure_strandedness(out: Path, metrics: pd.DataFrame) -> dict:
    order = order_samples(metrics)
    fig, ax = plt.subplots(figsize=(figureWidth(len(order)), 4.8))
    x = np.arange(len(order))
    rev = np.array([metrics.loc[s, "reverse_stranded_pct"] for s in order])
    fwd = np.array([metrics.loc[s, "forward_stranded_pct"] for s in order])
    una = np.array([metrics.loc[s, "strand_unassigned_pct"] for s in order])
    ax.bar(x, rev, color=OKABE_ITO[0], label="reverse-stranded reads", edgecolor="black", linewidth=0.3)
    ax.bar(x, fwd, bottom=rev, color=OKABE_ITO[1], label="forward-stranded reads", edgecolor="black", linewidth=0.3)
    ax.bar(x, una, bottom=rev + fwd, color="#bbbbbb", label="not assigned", edgecolor="black", linewidth=0.3)
    for i, s in enumerate(order):
        exp = metrics.loc[s, "expected_strand"]
        ok = metrics.loc[s, "strand_matches_protocol"]
        ax.text(i, 102, {"reverse": "R", "forward": "F", "unstranded": "U"}[exp], ha="center", va="bottom", fontsize=7,
                color="#a40000" if ok is False else "#333333", fontweight="bold" if ok is False else "normal")
    ax.set_ylim(0, 108)
    ax.set_xticks(x, [metrics.loc[s, "name"] for s in order], rotation=60, ha="right", fontsize=7)
    ax.set_ylabel("reads (% of mapped)")
    ax.set_title("Strand specificity (pipeline-reported)", loc="left")
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=7)
    finish(fig, "Letter above each bar = expected strandedness from the sample sheet (R reverse, F forward, U unstranded); "
                "a red bold letter marks a sample whose observed strand does not match.", legend_pad=0.0)
    return save(fig, out / "figures" / "strandedness")


def figure_composition(out: Path, metrics: pd.DataFrame) -> dict:
    order = order_samples(metrics)
    x = np.arange(len(order))
    fig, axes = plt.subplots(2, 1, figsize=(figureWidth(len(order)), 8.2))
    parts = [("coding_pct", "coding", OKABE_ITO[0]), ("utr_pct", "UTR", OKABE_ITO[5]), ("intron_pct", "intronic", OKABE_ITO[1]),
             ("intergenic_pct", "intergenic", OKABE_ITO[3]), ("rrna_pct", "ribosomal", "#000000")]
    bottom = np.zeros(len(order))
    for col, label, colour in parts:
        v = np.nan_to_num(np.array([metrics.loc[s, col] for s in order], dtype=float))
        axes[0].bar(x, v, bottom=bottom, color=colour, label=label, edgecolor="white", linewidth=0.3)
        bottom += v
    axes[0].bar(x, np.clip(100 - bottom, 0, None), bottom=bottom, color="#dddddd", label="other / unassigned",
                edgecolor="white", linewidth=0.3)
    axes[0].set_ylabel("bases (%)")
    axes[0].set_title("A. Genomic region of aligned bases or reads (pipeline-reported)", loc="left")
    axes[0].set_xticks(x, [metrics.loc[s, "name"] for s in order], rotation=60, ha="right", fontsize=7)
    axes[0].legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1.0))
    pc = np.array([metrics.loc[s, "protein_coding_pct"] for s in order], dtype=float)
    rb = np.array([metrics.loc[s, "rrna_biotype_pct"] for s in order], dtype=float)
    axes[1].bar(x, pc, color=OKABE_ITO[0], label="protein-coding genes", edgecolor="white", linewidth=0.3)
    axes[1].bar(x, rb, bottom=pc, color="#000000", label="rRNA genes", edgecolor="white", linewidth=0.3)
    axes[1].bar(x, np.clip(100 - pc - rb, 0, None), bottom=pc + rb, color="#dddddd", label="other biotypes",
                edgecolor="white", linewidth=0.3)
    axes[1].set_ylabel("counts (%)")
    axes[1].set_title("B. Gene biotype of counted fragments", loc="left")
    axes[1].set_xticks(x, [metrics.loc[s, "name"] for s in order], rotation=60, ha="right", fontsize=7)
    axes[1].legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1.0))
    finish(fig, "Panel A stacks the pipeline-reported region categories; panel B uses the biotype column of the count matrix (empty without one). "
                "Expected proportions depend on poly(A) selection versus ribo-depletion.", legend_pad=0.0)
    return save(fig, out / "figures" / "composition")


def figure_mapping_dup(out: Path, metrics: pd.DataFrame, verdicts: pd.DataFrame, rules: dict) -> dict:
    ps = point_styles(metrics)
    fig, ax = plt.subplots(figsize=(7.4, 6.0))
    texts = []
    for s in metrics.index:
        ax.scatter(metrics.loc[s, "mapped_pct"], metrics.loc[s, "dup_pct"], s=70, marker=ps["styles"][s][1],
                   c=VERDICT_COLOURS[verdicts.loc[s, "verdict"]], edgecolors="black", linewidths=0.6, zorder=3)
        texts.append(ax.text(metrics.loc[s, "mapped_pct"], metrics.loc[s, "dup_pct"], metrics.loc[s, "name"], fontsize=7, zorder=4))
    for v, label, colour in rule_lines(rules, "mapping"):
        ax.axvline(v, ls="--", color=colour, lw=0.9)
        ax.text(v, ax.get_ylim()[1], label, rotation=90, va="top", ha="right", fontsize=7, color=colour)
    for v, label, colour in rule_lines(rules, "duplication"):
        ax.axhline(v, ls="--", color=colour, lw=0.9)
        ax.text(ax.get_xlim()[1], v, label, va="bottom", ha="right", fontsize=7, color=colour)
    ax.set_xlabel("reads aligned (%)")
    ax.set_ylabel("duplicate reads (%)")
    ax.set_title("Alignment rate against duplication", loc="left")
    repel_labels(ax, texts)
    fig.legend(handles=verdict_handles() + list(style_handles({"colours": {}, "markers": ps["markers"]})), loc="lower center",
               ncol=4, fontsize=7, bbox_to_anchor=(0.5, 0.0))
    finish(fig, "Fill = sample verdict; marker = treatment. Low alignment with high duplication points to a low-complexity or contaminated library.",
           legend_pad=0.1)
    return save(fig, out / "figures" / "mapping_vs_duplication")


def figure_detection(out: Path, metrics: pd.DataFrame, verdicts: pd.DataFrame) -> dict:
    order = order_samples(metrics)
    fig, axes = plt.subplots(1, 2, figsize=(13.0, 5.6), gridspec_kw={"width_ratios": [1, 1.2]})
    ax = axes[0]
    texts = []
    for s in metrics.index:
        ax.scatter(metrics.loc[s, "counted_fragments"] / 1e6, metrics.loc[s, "genes_detected_ds"], s=70,
                   c=VERDICT_COLOURS[verdicts.loc[s, "verdict"]], edgecolors="black", linewidths=0.6, zorder=3)
        texts.append(ax.text(metrics.loc[s, "counted_fragments"] / 1e6, metrics.loc[s, "genes_detected_ds"], metrics.loc[s, "name"],
                             fontsize=7, zorder=4))
    ax.set_xlabel("counted fragments (millions)")
    ax.set_ylabel("genes with >= 5 reads at a common depth")
    ax.set_title("A. Library size and complexity (gene detection at a common depth)", loc="left")
    repel_labels(ax, texts)
    bar_panel(axes[1], order, metrics, metrics["top10_gene_pct"], [VERDICT_COLOURS[verdicts.loc[s, "verdict"]] for s in order],
              "counts in the top 10 genes (%)", "B. Gene dominance")
    fig.legend(handles=verdict_handles(), loc="lower center", ncol=5, fontsize=7, bbox_to_anchor=(0.5, 0.0))
    finish(fig, "Genes are counted after downsampling every sample to the same depth, so differences reflect library complexity rather than sequencing depth.",
           legend_pad=0.06)
    return save(fig, out / "figures" / "detection_and_dominance")


def figure_rle(out: Path, dev: pd.DataFrame, metrics: pd.DataFrame, verdicts: pd.DataFrame) -> dict:
    order = order_samples(metrics)
    ps = point_styles(metrics)
    fig, ax = plt.subplots(figsize=(figureWidth(len(order)), 5.2))
    data = [dev[s].values for s in order]
    bp = ax.boxplot(data, positions=np.arange(len(order)), widths=0.65, patch_artist=True, showfliers=False,
                    medianprops=dict(color="black", lw=1.2), whiskerprops=dict(lw=0.8), capprops=dict(lw=0.8))
    for patch, s in zip(bp["boxes"], order):
        patch.set_facecolor(ps["styles"][s][0])
        patch.set_alpha(0.85)
        patch.set_edgecolor("black")
        patch.set_linewidth(1.6 if verdicts.loc[s, "verdict"] in ("POOR", "CAUTION") else 0.6)
    ax.axhline(0, color="#888888", lw=0.8)
    ax.set_xticks(np.arange(len(order)), [metrics.loc[s, "name"] for s in order], rotation=60, ha="right", fontsize=7)
    ax.set_ylabel("RLE: log2 CPM minus the gene median")
    ax.set_title("Relative log expression per sample", loc="left")
    fig.legend(handles=style_handles(ps, [plt.Line2D([], [], marker="s", ls="", color="white", markeredgecolor="black",
                                                    markeredgewidth=1.8, label="POOR or CAUTION")]),
               loc="lower center", ncol=6, fontsize=7, bbox_to_anchor=(0.5, 0.0))
    finish(fig, "Boxes span the interquartile range; whiskers 1.5 x IQR. Medians away from 0 or boxes much wider than their peers indicate "
                "normalisation or composition problems (Gandolfo and Speed 2018).", legend_pad=0.1)
    return save(fig, out / "figures" / "rle")


def figure_pca(out: Path, scores: pd.DataFrame, pct: np.ndarray, metrics: pd.DataFrame, verdicts: pd.DataFrame) -> dict:
    ps = point_styles(metrics)
    fig, axes = plt.subplots(1, 2, figsize=(13.0, 6.0))
    for ax, (a, b) in zip(axes, (("PC1", "PC2"), ("PC1", "PC3"))):
        texts = []
        for s in scores.index:
            flagged = verdicts.loc[s, "verdict"] in ("POOR", "CAUTION")
            colour, marker = ps["styles"][s]
            ax.scatter(scores.loc[s, a], scores.loc[s, b], s=80, c=colour, marker=marker, edgecolors="black",
                       linewidths=2.0 if flagged else 0.5, zorder=3)
            texts.append(ax.text(scores.loc[s, a], scores.loc[s, b], metrics.loc[s, "name"], fontsize=7, zorder=4))
        ax.axhline(0, color="#cccccc", lw=0.6, zorder=1)
        ax.axvline(0, color="#cccccc", lw=0.6, zorder=1)
        ia, ib = int(a[2:]) - 1, int(b[2:]) - 1
        ax.set_xlabel(f"{a} ({pct[ia]:.1f}% of variance)")
        ax.set_ylabel(f"{b} ({pct[ib]:.1f}% of variance)")
        ax.set_title(f"{a} against {b}: top 500 variable genes, log2 CPM", loc="left", fontsize=9)
        repel_labels(ax, texts)
    handles = style_handles(ps, [plt.Line2D([], [], marker="o", ls="", color="white", markeredgecolor="black", markeredgewidth=2.0,
                                           label="verdict POOR or CAUTION")])
    fig.legend(handles=handles, loc="lower center", ncol=min(len(handles), 6), fontsize=7, bbox_to_anchor=(0.5, 0.0))
    finish(fig, "Colour = target, marker = treatment (or group when the sample sheet has no target); a thick outline marks POOR or CAUTION samples.",
           legend_pad=0.1)
    return save(fig, out / "figures" / "pca")


def figure_correlation(out: Path, cor: pd.DataFrame, metrics: pd.DataFrame, order: list[int]) -> dict:
    labels = [metrics.loc[s, "name"] for s in cor.index]
    m = cor.values[np.ix_(order, order)]
    lab = [labels[i] for i in order]
    n = len(lab)
    vmin = float(np.floor(np.nanmin(m) * 20) / 20)
    size = max(6.0, 0.42 * n + 3.0)
    fig, ax = plt.subplots(figsize=(size, size * 0.92))
    im = ax.imshow(m, vmin=vmin, vmax=1.0, cmap="viridis")
    ax.set_xticks(range(n), lab, rotation=70, ha="right", fontsize=7)
    ax.set_yticks(range(n), lab, fontsize=7)
    if n <= 16:
        for i in range(n):
            for j in range(n):
                ax.text(j, i, f"{m[i, j]:.2f}", ha="center", va="center", fontsize=6.5, color="white" if m[i, j] < (vmin + 1) / 2 else "black")
    cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cb.set_label("Spearman correlation (unitless)")
    ax.set_title("Gene-level Spearman correlation between samples (clustered order)", loc="left", fontsize=9)
    ax.spines[:].set_visible(False)
    finish(fig, "log2 CPM of genes with CPM > 1 in at least five samples; hierarchical clustering on 1 - Spearman reorders samples only.")
    return save(fig, out / "figures" / "supplemental" / "correlation_heatmap")


def figure_replicates(out: Path, groups: pd.DataFrame, rules: dict) -> dict:
    g = groups.copy()
    fig, ax = plt.subplots(figsize=(7.6, max(3.2, 0.38 * len(g) + 1.8)))
    y = np.arange(len(g))[::-1]
    for yi, (name, r) in zip(y, g.iterrows()):
        colour = GROUP_COLOURS[r["verdict"]]
        if r["n"] >= 2:
            ax.plot([r["min_pairwise"], r["median_pairwise"]], [yi, yi], color=colour, lw=2, zorder=2)
            ax.scatter([r["min_pairwise"]], [yi], s=55, facecolors="white", edgecolors=colour, linewidths=1.6, zorder=3)
            ax.scatter([r["median_pairwise"]], [yi], s=55, color=colour, zorder=3)
        else:
            ax.text(0.99, yi, "single sample: no replicate", va="center", ha="right", fontsize=7, color="#666666",
                    transform=ax.get_yaxis_transform())
    ax.set_yticks(y, [f"{n} (n={int(r['n'])})" for n, r in g.iterrows()], fontsize=8)
    ax.set_ylim(-0.8, len(g) - 0.2)
    for v, label, colour in rule_lines(rules, "replicate"):
        ax.axvline(v, ls="--", color=colour, lw=0.9)
        ax.text(v, len(g) - 0.25, label, rotation=90, va="top", ha="right", fontsize=7, color=colour)
    ax.set_xlabel("gene-level Spearman correlation between replicates")
    ax.set_title("Replicate concordance by group", loc="left")
    handles = [plt.Line2D([], [], marker="o", ls="", color="#444444", label="median pair"),
               plt.Line2D([], [], marker="o", ls="", markerfacecolor="white", markeredgecolor="#444444", label="lowest pair")]
    handles += [plt.Line2D([], [], marker="s", ls="", color=c, label=v.replace("_", " ").lower()) for v, c in GROUP_COLOURS.items()
                if v in set(g["verdict"])]
    fig.legend(handles=handles, loc="lower center", ncol=5, fontsize=7, bbox_to_anchor=(0.5, 0.0))
    finish(fig, "ENCODE reference: above 0.90 between isogenic replicates (WARN line); the FAIL line is a lab-style floor.", legend_pad=0.1)
    return save(fig, out / "figures" / "replicate_concordance")


def figure_knockdown(out: Path, knock: pd.DataFrame, rules_doc: dict) -> dict:
    fig, ax = plt.subplots(figsize=(max(5.5, 0.6 * len(knock) + 2.5), 4.6))
    x = np.arange(len(knock))
    colours = [STATUS_COLOURS.get(s, "#999999") if s in STATUS_COLOURS else "#999999" for s in knock["status"]]
    ax.bar(x, knock["log2fc"].fillna(0), color=colours, edgecolor="black", linewidth=0.4)
    rule = rules_doc["knockdownRules"][0]
    ax.axhline(rule["warn"], ls="--", color=STATUS_COLOURS["WARN"], lw=1)
    ax.axhline(rule["fail"], ls="--", color=STATUS_COLOURS["FAIL"], lw=1)
    ax.set_xticks(x, [f"{r.target}\n{r.treatment}\nn={r.n_kd} vs {r.n_ctrl}" for r in knock.itertuples()], fontsize=7)
    ax.text(1.005, rules_doc["knockdownRules"][0]["warn"], "WARN", transform=ax.get_yaxis_transform(), va="center", fontsize=7,
            color=STATUS_COLOURS["WARN"], clip_on=False)
    ax.text(1.005, rules_doc["knockdownRules"][0]["fail"], "FAIL", transform=ax.get_yaxis_transform(), va="center", fontsize=7,
            color=STATUS_COLOURS["FAIL"], clip_on=False)
    ax.set_ylabel("target gene log2 CPM, knockdown minus control")
    ax.set_title("Target-gene knockdown", loc="left")
    handles = [plt.Line2D([], [], marker="s", ls="", color=c, label=k) for k, c in STATUS_COLOURS.items() if k in set(knock["status"])]
    fig.legend(handles=handles, loc="lower center", ncol=4, fontsize=7, bbox_to_anchor=(0.5, 0.0))
    finish(fig, "Dashed lines: WARN and FAIL limits; a status of INCONCLUSIVE means the target gene or control samples were not found.",
           legend_pad=0.07)
    return save(fig, out / "figures" / "knockdown")
