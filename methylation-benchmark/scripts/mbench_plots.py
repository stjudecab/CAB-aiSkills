# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
# Part of the CAB-aiSkills `methylation-benchmark` skill. Released under the
# CreativeCommons BY-NC-SA 4.0 International License.
# File Name: mbench_plots.py
"""Publication figures of the methylation benchmark (matplotlib, Okabe-Ito colours, 300-dpi PNG + vector PDF).

The figure set adapts to the comparison mode recorded by ``compute``:
    pipeline  same libraries processed by different pipelines: emphasis on per-sample paired agreement (slope plots,
              2D density, Bland-Altman, discordant CpGs) because any difference is caused by processing.
    protocol  different libraries/protocols on the same biological samples: emphasis on distributions by arm and
              replicate group (box/strip plots), replicate reproducibility within each arm, depth-matched concordance
              and coverage bias, because biological and library variation are part of the comparison.
Each figure function returns the file stem it wrote, so the report can list and embed them.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LogNorm  # noqa: E402

from mbench_common import CONTEXTS, GREY, LOG, all_rows, arm_colours  # noqa: E402

plt.rcParams.update({"font.size": 8, "axes.titlesize": 9, "axes.labelsize": 8, "legend.fontsize": 7,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.spines.top": False, "axes.spines.right": False,
                     "pdf.fonttype": 42, "svg.fonttype": "none", "figure.dpi": 100})

LIB_PANELS = [  # (column, axis label)
    ("raw_reads", "Sequenced reads (millions)"), ("mapping_rate_pct", "Primary mapped (%)"),
    ("properly_paired_pct", "Properly paired (%)"), ("duplication_fraction", "Duplication (fraction)"),
    ("insert_size_mean", "Mean insert size (bp)"), ("chrM_pct", "Reads on chrM (%)"),
    ("mean_cpg_depth", "Mean CpG depth (reads)"), ("frac_cpg_ge10x", "CpGs >=10x (fraction)"),
    ("cpg_meth_weighted_pct", "Global CpG methylation (%)"), ("frac_intermediate_0.2_0.8_ge10x", "Intermediate 0.2-0.8 (fraction)"),
    ("gini_cpg_depth", "Gini of CpG depth"), ("chrM_meth_weighted_pct", "chrM CpG methylation (%)"),
]

# Panel title and x-axis title per context family (the class labels alone do not say what is counted or where from).
# Axis titles are two lines so that they stay within their panel.
CONTEXT_TITLES = {
    "cgi": ("CpG island neighbourhood", "Class (UCSC cpgIslandExt)\nshore 0-2 kb, shelf 2-4 kb from an island"),
    "gene": ("Gene structure", "Exclusive class (GENCODE basic)\nrightmost = highest priority"),
    "repeat": ("Repeat class", "RepeatMasker class (UCSC rmsk)\nother_repeat = rRNA, tRNA, snRNA, RC, SVA, ..."),
    "ccre": ("Regulatory element", "ENCODE SCREEN cCRE class\nPLS promoter-like; pELS/dELS proximal/distal enhancer-like"),
    "density": ("Local CpG density", "Other CpGs within +-50 bp\n(the CpG itself is not counted)"),
    "neighbour": ("CpG neighbour", "Other CpG within +-10 bp\nsingleton: Liu et al. 2021, Genome Biol 22:295"),
}
CONTEXT_TICKS = {"density": {"0": "0 (none)"},
                 "neighbour": {"singleton": "singleton (none)", "non_singleton": "non-singleton (>= 1)"}}
# Replicate-group marker colours avoid the arm colours (blue/orange) used for bars; shapes repeat the distinction.
GROUP_COLOURS = ("#000000", "#CC79A7", "#009E73", "#882255", "#999933", "#44AA99", "#661100", "#6699CC")
GROUP_MARKERS = ("o", "s", "^", "D", "v", "P", "X", "<")


def group_styles(groups: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    """Colour and marker per replicate group, stable in the given order.

    Args:
        groups (list[str]): Replicate groups in display order.

    Returns:
        tuple[dict[str, str], dict[str, str]]: Colour and marker per group.
    """
    return ({g: GROUP_COLOURS[i % len(GROUP_COLOURS)] for i, g in enumerate(groups)},
            {g: GROUP_MARKERS[i % len(GROUP_MARKERS)] for i, g in enumerate(groups)})


class Fig:
    """Collect figure stems written to ``<outDir>/figures``."""

    def __init__(self, out: Path):
        """Create the figure directory.

        Args:
            out (Path): Benchmark output directory.
        """
        self.dir = out / "figures"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.written: list[dict] = []

    def save(self, fig: plt.Figure, stem: str, title: str, caption: str) -> None:
        """Save a figure as PNG (300 dpi) and PDF and remember its caption.

        Args:
            fig (plt.Figure): Figure.
            stem (str): File stem.
            title (str): Short title for the report.
            caption (str): Legend text for the report.

        Returns:
            None.
        """
        fig.savefig(self.dir / f"{stem}.png", dpi=300, bbox_inches="tight")
        fig.savefig(self.dir / f"{stem}.pdf", bbox_inches="tight")
        plt.close(fig)
        self.written.append({"stem": stem, "title": title, "caption": caption})
        LOG.info("figure %s", stem)


def labels_of(meta: dict) -> dict[str, str]:
    """SAMPLE_KEY -> display label.

    Args:
        meta (dict): bench_data meta.

    Returns:
        dict[str, str]: Mapping.
    """
    return {r["SAMPLE_KEY"]: r["LABEL"] for r in all_rows(meta)}


def sample_order(meta: dict, role: str | None = None, pairs: bool = False) -> list[str]:
    """Sample keys ordered by group then label.

    Args:
        meta (dict): bench_data meta.
        role (str | None): Restrict to ROLE.
        pairs (bool): Keys of the arm-pair statistics: the pooled (ARM, GROUP) rows when the benchmark paired by
            group (``--pairBy group``), else the design rows.

    Returns:
        list[str]: Ordered sample keys.
    """
    src = meta.get("pooled_design_rows") if pairs and meta.get("pooled_design_rows") else meta["design_rows"]
    rows = [r for r in src if r.get("INCLUDED", "yes") == "yes" and (role is None or r["ROLE"] == role)]
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: (r["ROLE"] != "sample", r["GROUP"], r["LABEL"])):
        if r["SAMPLE_KEY"] not in seen:
            seen.add(r["SAMPLE_KEY"])
            out.append(r["SAMPLE_KEY"])
    return out


def wrap(text: str, width: int = 16) -> str:
    """Wrap a label at spaces, underscores and hyphens (long arm names such as pipelineA_TwistBFXstyle).

    Args:
        text (str): Label.
        width (int): Target characters per line.

    Returns:
        str: Label with newlines.
    """
    parts = re.split(r"(?<=[_\- ])", str(text))
    lines, cur = [], ""
    for p in parts:
        if cur and len(cur) + len(p) > width:
            lines.append(cur.rstrip())
            cur = p
        else:
            cur += p
    lines.append(cur.rstrip())
    return "\n".join(lines)


def label_grid(axes: np.ndarray, n: int, ncol: int, xlabel: str, ylabel: str, ywidth: int = 24) -> None:
    """Axis titles once per row (y, left column) and once per column (x, lowest visible panel), wrapped.

    Repeating long y-axis titles on every panel of a grid makes neighbouring panels overlap; one wrapped title per row
    keeps every label readable.

    Args:
        axes (np.ndarray): Flat axes of :func:`grid`.
        n (int): Panels in use.
        ncol (int): Columns.
        xlabel (str): x-axis title.
        ylabel (str): y-axis title.
        ywidth (int): Characters per line of the y-axis title.

    Returns:
        None.
    """
    ncol = max(1, min(ncol, n))
    for i, ax in enumerate(axes[:n]):
        ax.set_ylabel(wrap(ylabel, ywidth) if i % ncol == 0 else "")
        ax.set_xlabel(xlabel if i + ncol >= n else "")


def grid(n: int, ncol: int, w: float = 2.2, h: float = 2.0, layout: str | None = None) -> tuple[plt.Figure, np.ndarray]:
    """Figure with n panels on a grid.

    Args:
        n (int): Number of panels.
        ncol (int): Columns.
        w (float): Panel width (inches).
        h (float): Panel height (inches).
        layout (str | None): Matplotlib layout engine ("constrained" when a shared colour bar is added).

    Returns:
        tuple[plt.Figure, np.ndarray]: Figure and flat axes (unused axes hidden).
    """
    ncol = max(1, min(ncol, n))
    nrow = int(np.ceil(n / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(w * ncol, h * nrow), squeeze=False, layout=layout)
    axes = axes.ravel()
    for ax in axes[n:]:
        ax.set_visible(False)
    return fig, axes


# ----------------------------------------------------------------------------- figures
def fig_library(F: Fig, lib: pd.DataFrame, meta: dict) -> None:
    """Library and CpG summary metrics per arm: paired slope plots (pipeline) or strip+box per arm (protocol).

    Args:
        F (Fig): Figure collector.
        lib (pd.DataFrame): sample_arm_metrics table.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    arms, cols = meta["arms"], arm_colours(meta["arms"])
    panels = [(c, l) for c, l in LIB_PANELS if c in lib.columns and lib[c].notna().any()]
    fig, axes = grid(len(panels), 4, 2.3, 2.2)
    lib = lib.copy()
    if "raw_reads" in lib:
        lib["raw_reads"] = lib["raw_reads"] / 1e6
    for ax, (c, lab) in zip(axes, panels):
        x = {a: i for i, a in enumerate(arms)}
        if meta["mode"] == "pipeline":
            for sk, g in lib.groupby("sample_key"):
                g = g.set_index("arm").reindex(arms)
                ls = ":" if (g["role"] == "control_library").any() else "-"
                ax.plot(range(len(arms)), g[c], color=GREY, lw=0.6, ls=ls, zorder=1)
            for a in arms:
                v = lib[lib.arm == a]
                ax.scatter([x[a]] * len(v), v[c], s=12, color=cols[a], zorder=2,
                           marker="o", edgecolor="none")
                ctl = v[v.role == "control_library"]
                ax.scatter([x[a]] * len(ctl), ctl[c], s=16, facecolor="none", edgecolor="black", lw=0.5, zorder=3)
        else:
            data = [lib[(lib.arm == a) & (lib.role == "sample")][c].dropna() for a in arms]
            ax.boxplot(data, positions=range(len(arms)), widths=0.5, showfliers=False,
                       medianprops={"color": "black"}, boxprops={"color": GREY}, whiskerprops={"color": GREY})
            rng = np.random.default_rng(1)
            for i, a in enumerate(arms):
                ax.scatter(i + rng.uniform(-0.12, 0.12, len(data[i])), data[i], s=10, color=cols[a], zorder=3)
        ax.set_xticks(range(len(arms)), [wrap(a, 12) for a in arms])
        ax.set_xlim(-0.4, len(arms) - 0.6)
        ax.set_title(wrap(lab, 26), fontsize=8)
    fig.suptitle("Library and CpG-level summary metrics by arm", y=1.01)
    fig.tight_layout()
    F.save(fig, "F01_library_metrics", "Library and CpG summary metrics",
           "Each panel is one metric (unit in the panel title); points are samples, open black circles and dotted lines "
           "= control libraries, which are left out of the medians in the Arm summary table. "
           + ("Grey lines connect the same library across arms. " if meta["mode"] == "pipeline" else
              "Boxes summarise biological samples per arm. ")
           + "CpG-level metrics (depth, >=10x fraction, global methylation, intermediate fraction, Gini) are computed "
             "identically for every arm from the projected CpG counts on the same reference CpG universe (chr1-22, X).")


def fig_library_differences(F: Fig, lib: pd.DataFrame, meta: dict) -> None:
    """Per-sample paired differences (B - A) of every summary metric: the figure behind the Arm summary's last column.

    Args:
        F (Fig): Figure collector.
        lib (pd.DataFrame): sample_arm_metrics table.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    if not meta["pairs"] or meta["mode"] != "pipeline":
        return  # protocol mode compares different libraries: a per-library difference is not defined
    a, b = meta["pairs"][0]
    panels = [(c, l) for c, l in LIB_PANELS if c in lib.columns and lib[c].notna().any()]
    lib = lib.copy()
    if "raw_reads" in lib:
        lib["raw_reads"] = lib["raw_reads"] / 1e6
    A = lib[lib.arm == a].set_index("sample_key")
    B = lib[lib.arm == b].set_index("sample_key")
    keys = [k for k in A.index if k in B.index]
    ctl = {k for k in keys if A.loc[k, "role"] != "sample"}
    groups = {r["SAMPLE_KEY"]: r["GROUP"] for r in all_rows(meta)}
    glist = list(dict.fromkeys(groups[k] for k in sample_order(meta, "sample") if k in keys))
    gcol = dict(zip(glist, plt.get_cmap("tab10").colors))
    fig, axes = grid(len(panels), 4, 2.3, 2.0)
    rng = np.random.default_rng(3)
    for ax, (c, labl) in zip(axes, panels):
        d = (B.loc[keys, c] - A.loc[keys, c]).astype(float)
        bio = d[[k not in ctl for k in keys]].dropna()
        for k, v in d.dropna().items():
            jit = rng.uniform(-0.15, 0.15)
            if k in ctl:
                ax.scatter(jit, v, s=16, facecolor="none", edgecolor="black", lw=0.5, zorder=3)
            else:
                ax.scatter(jit, v, s=12, color=gcol.get(groups.get(k), GREY), zorder=3)
        if len(bio):
            ax.hlines(bio.median(), -0.3, 0.3, color="black", lw=1.4, zorder=4)
        ax.axhline(0, color=GREY, lw=0.6, ls="--")
        ax.set_xlim(-0.6, 0.6)
        ax.set_xticks([])
        ax.set_title(wrap(labl, 26), fontsize=8)
    for g in glist:
        axes[0].scatter([], [], s=12, color=gcol[g], label=g)
    if ctl:
        axes[0].scatter([], [], s=16, facecolor="none", edgecolor="black", lw=0.5, label="control library")
    axes[0].legend(frameon=False, fontsize=5.5, loc="best")
    fig.suptitle(wrap(f"Per-sample difference {b} - {a} (same library, units of the metric)", 80), y=1.01)
    fig.tight_layout()
    F.save(fig, "F01b_library_metric_differences", f"Per-sample differences {b} - {a}",
           f"Each point is one library: value in {b} minus value in {a}, in the unit of the panel title (percentage "
           "points for %, fraction units for fractions). Black bar = median over biological samples, which is the last "
           "column of the Arm summary table; dashed line = no difference; open circles = control libraries (not in the "
           "median). Colour = replicate group.")


def fig_coverage_curves(F: Fig, data: dict, meta: dict) -> None:
    """Fraction of reference CpGs covered at >= k reads, per sample, one panel per sample.

    Args:
        F (Fig): Figure collector.
        data (dict): bench_data.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    arms, cols, lab = meta["arms"], arm_colours(meta["arms"]), labels_of(meta)
    order = sample_order(meta)
    fig, axes = grid(len(order), 4, 2.2, 1.9)
    k = np.arange(101)
    for ax, sk in zip(axes, order):
        for a in arms:
            c = data["sample_curves"].get(f"{a}|{sk}")
            if c:
                ax.plot(k, c["depth_ge"], color=cols[a], lw=1.1, label=a)
        ax.set_title(lab.get(sk, sk))
        ax.set_xlim(0, 100)
        ax.set_ylim(0, 1.02)
    label_grid(axes, len(order), 4, "Minimum depth k (reads)", "CpGs with depth >= k (fraction)")
    axes[0].legend(frameon=False, fontsize=6)
    fig.tight_layout()
    F.save(fig, "F02_cpg_coverage_curves", "CpG coverage curves",
           (f"Fraction of the {meta['n_cpg_nuclear']:,} nuclear reference CpGs" if meta.get("n_cpg_nuclear") else "Fraction of the nuclear reference CpGs")
           + " (chr1-22, X; strands merged) with at least k informative "
           "reads, per sample and arm.")


def fig_overlap(F: Fig, pw: pd.DataFrame, meta: dict) -> None:
    """Stacked bars of CpGs covered by both arms, only one arm, at >=1 and >=10 reads.

    Args:
        F (Fig): Figure collector.
        pw (pd.DataFrame): pairwise_concordance table.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    lab = labels_of(meta)
    pairs = pw[["arm_a", "arm_b"]].drop_duplicates().values.tolist()
    fig, axes = plt.subplots(len(pairs), 2, figsize=(9, 2.6 * len(pairs)), squeeze=False)
    for pi, (a, b) in enumerate(pairs):
        sub = pw[(pw.arm_a == a) & (pw.arm_b == b)].set_index("sample_key").reindex(sample_order(meta, pairs=True)).dropna(how="all")
        for j, k in enumerate((1, 10)):
            ax = axes[pi, j]
            tot = sub[[f"both_ge{k}x", f"a_only_ge{k}x", f"b_only_ge{k}x", f"neither_ge{k}x"]].sum(axis=1)
            left = np.zeros(len(sub))
            for col, colour, name in ((f"both_ge{k}x", "#009E73", "both"), (f"a_only_ge{k}x", "#0072B2", f"{a} only"),
                                      (f"b_only_ge{k}x", "#D55E00", f"{b} only"), (f"neither_ge{k}x", "#DDDDDD", "neither")):
                v = (sub[col] / tot).to_numpy()
                ax.barh(range(len(sub)), v, left=left, color=colour, label=name)
                left += v
            ax.set_yticks(range(len(sub)), [lab.get(s, s) for s in sub.index])
            ax.invert_yaxis()
            ax.set_xlabel(f"Fraction of nuclear CpGs (depth >= {k})")
            ax.set_title(f"{a} vs {b}: CpGs with >= {k} read{'s' if k > 1 else ''}")
        axes[pi, 1].legend(frameon=False, bbox_to_anchor=(1.0, 1.0), loc="upper left")
    fig.tight_layout()
    F.save(fig, "F03_cpg_overlap", "Shared and arm-specific CpGs",
           "Per sample, the fraction of nuclear reference CpGs reaching the depth threshold in both arms, in only one "
           "arm, or in neither.")


def fig_meth_distribution(F: Fig, data: dict, meta: dict) -> None:
    """Methylation (beta) distributions at >= 10x per sample, arms overlaid.

    Args:
        F (Fig): Figure collector.
        data (dict): bench_data.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    arms, cols, lab = meta["arms"], arm_colours(meta["arms"]), labels_of(meta)
    order = sample_order(meta)
    centres = (np.linspace(0, 1, 51)[:-1] + 0.01)
    fig, axes = grid(len(order), 4, 2.2, 1.8)
    for ax, sk in zip(axes, order):
        for a in arms:
            c = data["sample_curves"].get(f"{a}|{sk}")
            if c:
                ax.plot(centres, np.asarray(c["beta_hist_ge10x"]) * 100, color=cols[a], lw=1.1, label=a)
        ax.set_yscale("log")
        ax.set_title(lab.get(sk, sk))
    label_grid(axes, len(order), 4, "CpG methylation (beta)", "CpGs (% per 0.02 bin, log)")
    axes[0].legend(frameon=False, fontsize=6)
    fig.tight_layout()
    F.save(fig, "F04_methylation_distribution", "Methylation distributions",
           "Distribution of per-CpG methylation (beta) at CpGs with >= 10 reads, log scale to show the intermediate "
           "range; overlapping curves mean the arms report the same methylome shape.")


def fig_density(F: Fig, data: dict, pw: pd.DataFrame, meta: dict) -> None:
    """2D density of per-CpG methylation, arm A vs arm B, per sample (>= 10x in both).

    Args:
        F (Fig): Figure collector.
        data (dict): bench_data.
        pw (pd.DataFrame): pairwise_concordance.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    lab = labels_of(meta)
    for a, b in pw[["arm_a", "arm_b"]].drop_duplicates().values.tolist():
        order = [s for s in sample_order(meta, pairs=True) if f"{a}|{b}|{s}" in data["pair_curves"]]
        hs = {sk: np.asarray(data["pair_curves"][f"{a}|{b}|{sk}"]["hist2d_ge10x"], dtype=float) for sk in order}
        vmax = max([h.max() for h in hs.values()] + [2])
        fig, axes = grid(len(order), 4, 2.3, 2.45, layout="constrained")
        im = None
        for ax, sk in zip(axes, order):
            h = hs[sk]
            if h.sum() == 0:
                ax.set_title(f"{lab.get(sk, sk)}\n(no shared CpGs >= 10x)", fontsize=7)
                continue
            im = ax.imshow(h.T, origin="lower", extent=[0, 1, 0, 1], cmap="viridis", norm=LogNorm(vmin=1, vmax=vmax), aspect="equal")
            ax.plot([0, 1], [0, 1], color="white", lw=0.5, ls="--")
            r = pw[(pw.arm_a == a) & (pw.arm_b == b) & (pw.sample_key == sk)].iloc[0]
            ax.set_title(f"{lab.get(sk, sk)}\nr = {r['pearson_ge10x']:.4f}, MAE = {r['mae_ge10x']:.4f}\nn = {int(r['n_ge10x']):,} CpGs",
                         fontsize=6.5)
        label_grid(axes, len(order), 4, f"{a} beta", f"{b} beta", ywidth=20)
        if im is not None:
            fig.colorbar(im, ax=list(axes[:len(order)]), shrink=0.5, label="CpGs per bin (log scale)")
        F.save(fig, f"F05_density_{a}_vs_{b}", f"Per-CpG agreement {a} vs {b}",
               f"2D histogram (50 x 50 bins, log colour) of per-CpG methylation from {a} (x) and {b} (y) at CpGs with "
               ">= 10 reads in both, same colour scale in every panel; the panel title gives Pearson r, the mean absolute "
               "difference (MAE, beta units) and the number of CpGs. Dashed line = identity (both arms report the same value).")


def fig_threshold(F: Fig, thr: pd.DataFrame, meta: dict) -> None:
    """Concordance (Pearson r, MAE) and shared CpGs versus the minimum depth required in both arms.

    Args:
        F (Fig): Figure collector.
        thr (pd.DataFrame): concordance_by_threshold.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    lab = labels_of(meta)
    groups = {r["SAMPLE_KEY"]: r["GROUP"] for r in all_rows(meta)}
    grp_list = list(dict.fromkeys(groups[s] for s in sample_order(meta)))
    gcol = {g: c for g, c in zip(grp_list, ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000", "#F0E442"])}
    for matched in sorted(thr["matched"].unique()):
        t = thr[thr["matched"] == matched]
        for a, b in t[["arm_a", "arm_b"]].drop_duplicates().values.tolist():
            s = t[(t.arm_a == a) & (t.arm_b == b)]
            fig, axes = plt.subplots(1, 3, figsize=(9, 2.6))
            for sk, g in s.groupby("sample_key"):
                g = g.sort_values("min_cov")
                kw = {"color": gcol.get(groups.get(sk), GREY), "lw": 0.9, "marker": "o", "ms": 2.5, "label": lab.get(sk, sk)}
                axes[0].plot(g["min_cov"], g["pearson"], **kw)
                axes[1].plot(g["min_cov"], g["mae"], **kw)
                axes[2].plot(g["min_cov"], g["n"] / 1e6, **kw)
            for ax, yl in zip(axes, ("Pearson r", "Mean absolute difference (beta)", "Shared CpGs (millions)")):
                ax.set_xlabel(wrap("Minimum depth in both arms (reads)", 24))
                ax.set_ylabel(wrap(yl, 22))
            axes[2].legend(frameon=False, bbox_to_anchor=(1.02, 1), loc="upper left", ncol=1)
            tag = "_depthMatched" if matched else ""
            fig.suptitle(f"{a} vs {b}:\nagreement versus coverage threshold{' (depth-matched)' if matched else ''}", y=1.02)
            fig.tight_layout()
            F.save(fig, f"F06_threshold_{a}_vs_{b}{tag}", f"Agreement vs coverage threshold{' (depth-matched)' if matched else ''}",
                   "Pearson correlation and mean absolute difference of per-CpG methylation, and the number of CpGs "
                   "shared, as the minimum depth required in both arms increases (colour = replicate group)."
                   + (" Reads of the deeper arm were binomially thinned to the shallower arm's mean depth." if matched else ""))


def fig_bland_altman(F: Fig, data: dict, pw: pd.DataFrame, meta: dict) -> None:
    """Binned Bland-Altman: median and 5-95 / 25-75 % bands of (B - A) versus the mean methylation of A and B.

    Biological samples share one y-axis so that band widths can be compared between panels; control libraries
    (few covered CpGs, much wider bands) follow in their own rows with their own shared y-axis.

    Args:
        F (Fig): Figure collector.
        data (dict): bench_data.
        pw (pd.DataFrame): pairwise_concordance.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    lab = labels_of(meta)
    roles = {r["SAMPLE_KEY"]: r["ROLE"] for r in all_rows(meta)}
    ncol = 4
    for a, b in pw[["arm_a", "arm_b"]].drop_duplicates().values.tolist():
        order = [s for s in sample_order(meta, pairs=True) if f"{a}|{b}|{s}" in data["pair_curves"]]
        blocks = [[s for s in order if roles.get(s) == "sample"], [s for s in order if roles.get(s) != "sample"]]
        blocks = [blk for blk in blocks if blk]
        nrows = [int(np.ceil(len(blk) / ncol)) for blk in blocks]
        fig, axes = plt.subplots(sum(nrows), ncol, figsize=(2.3 * ncol, 2.0 * sum(nrows) + 0.4), squeeze=False)
        for ax in axes.ravel():
            ax.set_visible(False)
        row0 = 0
        for bi, blk in enumerate(blocks):
            used, lim = [], 0.0
            for k, sk in enumerate(blk):
                ax = axes[row0 + k // ncol, k % ncol]
                ax.set_visible(True)
                c = data["pair_curves"][f"{a}|{b}|{sk}"]
                e = np.asarray(c["ba_bin_edges"])
                x = (e[:-1] + e[1:]) / 2
                v = np.array([[np.nan if q is None else q for q in row[:5]] for row in c["bland_altman"]], dtype=float)
                ax.fill_between(x, v[:, 1], v[:, 4], color="#56B4E9", alpha=0.35, lw=0, label="5-95%")
                ax.fill_between(x, v[:, 2], v[:, 3], color="#0072B2", alpha=0.5, lw=0, label="25-75%")
                ax.axhline(0, color=GREY, lw=0.6, ls="--", zorder=2)
                ax.plot(x, v[:, 0], color="black", lw=1.3, label="median", zorder=4)
                ax.set_title(lab.get(sk, sk) + ("" if roles.get(sk) == "sample" else " (control)"))
                ax.set_xlim(0, 1)
                if np.isfinite(v[:, [1, 4]]).any():
                    lim = max(lim, float(np.nanmax(np.abs(v[:, [1, 4]]))))
                used.append(ax)
            lim = 1.05 * lim if lim > 0 else 0.1
            for k, ax in enumerate(used):  # one y-axis per block: equal band widths look equal
                ax.set_ylim(-lim, lim)
                ax.set_ylabel(wrap(f"Difference B - A (beta){' - controls' if bi else ''}", 18) if k % ncol == 0 else "")
                last_row = k // ncol == (len(used) - 1) // ncol
                ax.set_xlabel("Mean beta of both arms" if last_row or k + ncol >= len(used) else "")
            row0 += nrows[bi]
        axes[0, 0].legend(frameon=False, fontsize=6, loc="lower right")
        fig.suptitle(wrap(f"Bland-Altman (binned quantiles): B = {b}, A = {a}; CpGs >= 10 reads in both. "
                          "Biological samples share one y-axis; control libraries follow with their own.", 110),
                     y=1.0, fontsize=8)
        fig.tight_layout()
        F.save(fig, f"F07_bland_altman_{a}_vs_{b}", f"Bland-Altman {a} vs {b}",
               f"Per-CpG difference B - A (B = {b}, A = {a}) against the mean of both arms, summarised in 20 bins of the "
               "mean (CpGs >= 10 reads in both). Black line = median difference in the bin; dark band = middle 50% of "
               "CpGs (25th-75th percentile); light band = middle 90% (5th-95th). Below 0 = B reports less methylation "
               "than A. A median exactly on the dashed 0 line means at least half of the CpGs in that bin got identical "
               "values. All biological samples share one y-axis; control libraries (few covered CpGs, wide bands) are in "
               "the last row(s) with their own shared y-axis.")


def fig_discordance(F: Fig, pw: pd.DataFrame, meta: dict) -> None:
    """Fraction of CpGs whose methylation differs beyond binomial sampling noise, by direction.

    Args:
        F (Fig): Figure collector.
        pw (pd.DataFrame): pairwise_concordance.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    lab = labels_of(meta)
    pairs = pw[["arm_a", "arm_b"]].drop_duplicates().values.tolist()
    fig, axes = plt.subplots(1, len(pairs), figsize=(4.5 * len(pairs), 3), squeeze=False)
    for ax, (a, b) in zip(axes[0], pairs):
        sub = pw[(pw.arm_a == a) & (pw.arm_b == b)].set_index("sample_key").reindex(sample_order(meta, pairs=True)).dropna(how="all")
        y = np.arange(len(sub))
        ax.barh(y, 100 * sub["frac_discordant_z3.29_b_higher"], color="#D55E00", label=f"{b} higher")
        ax.barh(y, -100 * sub["frac_discordant_z3.29_a_higher"], color="#0072B2", label=f"{a} higher")
        ax.axvline(0, color="black", lw=0.5)
        ax.set_yticks(y, [lab.get(s, s) for s in sub.index])
        ax.invert_yaxis()
        ax.set_xlabel("Discordant CpGs (% of CpGs >= 10x in both)")
        ax.set_title(f"{a} vs {b}")
        ax.legend(frameon=False, fontsize=6)
    fig.tight_layout()
    F.save(fig, "F08_discordant_cpgs", "Discordant CpGs beyond sampling noise",
           "Share of CpGs whose methylation differs between arms by more than expected from binomial sampling "
           "(two-proportion z, |z| > 3.29, p < 0.001 per CpG), split by which arm reports more methylation. When the "
           "arms share the same reads (pipeline mode) the sampling-noise null is conservative because reads are not independent.")


def fig_cross_sample(F: Fig, data: dict, meta: dict) -> None:
    """Correlation heatmap and PCA of all sample x arm methylomes.

    Args:
        F (Fig): Figure collector.
        data (dict): bench_data.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    cs = data["cross_sample"]
    if "pearson" not in cs:
        return
    lab = labels_of(meta)
    arms, cols = meta["arms"], arm_colours(meta["arms"])
    labels = cs["labels"]
    names = [f"{lab.get(l.split('|')[1], l.split('|')[1])} [{l.split('|')[0]}]" for l in labels]
    corr = np.asarray(cs["pearson"])
    order = np.argsort([(lab.get(l.split("|")[1], ""), l.split("|")[0]) for l in labels], axis=0) if False else \
        sorted(range(len(labels)), key=lambda i: (lab.get(labels[i].split("|")[1], ""), labels[i].split("|")[0]))
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(15, 4.6), gridspec_kw={"width_ratios": [1.3, 1, 1]})
    C = corr[np.ix_(order, order)]
    vmin = float(np.percentile(corr, 2))
    im = ax1.imshow(C, cmap="viridis", vmin=vmin, vmax=1)
    ax1.set_xticks(range(len(order)), [names[i] for i in order], rotation=90, fontsize=5)
    ax1.set_yticks(range(len(order)), [names[i] for i in order], fontsize=5)
    if len(order) <= 24:  # print r in each cell: the colour scale is set by the most different sample
        for i in range(len(order)):
            for j in range(len(order)):
                ax1.text(j, i, f"{C[i, j]:.3f}"[1:] if C[i, j] < 1 else "1", ha="center", va="center", fontsize=3.2,
                         color="black" if C[i, j] > vmin + 0.6 * (1 - vmin) else "white")
    fig.colorbar(im, ax=ax1, shrink=0.7, label=f"Pearson r (beta); scale {vmin:.3f}-1 (2nd percentile to 1)")
    ax1.set_title(f"Methylome correlation (n = {cs['n_sites']:,} CpGs >= {cs['min_cov']}x in all)")
    pcs, var = np.asarray(cs["pca"]), cs["pca_var"]
    groups = {r["SAMPLE_KEY"]: r["GROUP"] for r in all_rows(meta)}
    glist = list(dict.fromkeys(groups[l.split("|")[1]] for l in labels))
    markers = dict(zip(glist, "osD^vP*X"))
    # PC1 vs PC2 and PC2 vs PC3: one very different sample (for example an FFPE tissue) often takes PC1 alone.
    for ax, (c1, c2) in ((ax2, (0, 1)), (ax3, (1, 2))):
        if pcs.shape[1] <= c2:
            ax.set_axis_off()
            continue
        sizes = {a: 70 - 40 * k / max(len(arms) - 1, 1) for k, a in enumerate(arms)}  # concentric: coincident arms stay visible
        for arm in arms:
            for i, l in enumerate(labels):
                arm_i, sk = l.split("|")
                if arm_i != arm:
                    continue
                ax.scatter(pcs[i, c1], pcs[i, c2], color=cols[arm], marker=markers.get(groups[sk], "o"), s=sizes[arm],
                           edgecolor="black", lw=0.3, zorder=3 + arms.index(arm))
        ax.set_xlabel(f"PC{c1 + 1} ({100 * var[c1]:.1f}% of variance)")
        ax.set_ylabel(f"PC{c2 + 1} ({100 * var[c2]:.1f}% of variance)")
        ax.set_title(f"PCA of per-CpG methylation (PC{c1 + 1} vs PC{c2 + 1})", fontsize=9)
    for g in glist:
        ax3.scatter([], [], marker=markers[g], color="white", edgecolor="black", label=g)
    for a in arms:
        ax3.scatter([], [], marker="s", color=cols[a], label=a)
    ax3.legend(frameon=False, fontsize=6, bbox_to_anchor=(1.0, 1), loc="upper left")
    fig.tight_layout()
    F.save(fig, "F09_cross_sample", "Cross-sample structure",
           "Left: Pearson correlation of per-CpG methylation between all biological sample x arm profiles at CpGs "
           "covered >= 10x in all of them. Middle and right: PCA (PC1 vs PC2, PC2 vs PC3) of the same matrix (random subsample of up to 2 M CpGs, centred "
           "per CpG); colour = arm, shape = replicate group; the arms are drawn as concentric markers of decreasing "
           "size, so a library whose arms coincide shows as a ring around a dot. The heatmap prints r in each cell "
           "because its colour scale (2nd percentile of r to 1) is set by the most different sample. Arms that agree "
           "place the same library together; biological groups should separate more than arms.")


def fig_replicates(F: Fig, rep: pd.DataFrame, meta: dict) -> None:
    """Within-arm replicate reproducibility (Pearson r and MAE) per replicate group, arms side by side.

    Args:
        F (Fig): Figure collector.
        rep (pd.DataFrame): replicate_concordance.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    if rep.empty:
        return
    arms, cols = meta["arms"], arm_colours(meta["arms"])
    groups = list(dict.fromkeys(rep["group"]))
    fig, axes = plt.subplots(1, 2, figsize=(8, 2.8))
    w = 0.8 / len(arms)
    rng = np.random.default_rng(5)
    for ax, col, yl in ((axes[0], "pearson", "Pearson r between replicates"), (axes[1], "mae", "MAE between replicates (beta)")):
        for ai, a in enumerate(arms):
            for gi, g in enumerate(groups):
                v = rep[(rep.arm == a) & (rep.group == g)][col]
                x0 = gi + (ai - (len(arms) - 1) / 2) * w  # jitter: pairs with near-identical values stay visible
                ax.scatter(x0 + rng.uniform(-w * 0.25, w * 0.25, len(v)), v, color=cols[a], s=14, edgecolor="white",
                           lw=0.3, label=a if gi == 0 else None)
        ax.set_xticks(range(len(groups)), groups, rotation=15)
        ax.set_ylabel(yl)
    axes[0].legend(frameon=False)
    fig.suptitle("Replicate reproducibility within each arm (CpGs >= 10x in both replicates)", y=1.02)
    fig.tight_layout()
    F.save(fig, "F10_replicate_reproducibility", "Replicate reproducibility by arm",
           "Each point is a pair of replicates of the same group processed by one arm; arms that reproduce "
           "replicates equally well overlap.")


def fig_context(F: Fig, ctx: pd.DataFrame, cctx: pd.DataFrame, meta: dict) -> None:
    """Methylation, relative depth and agreement per genomic context class.

    Args:
        F (Fig): Figure collector.
        ctx (pd.DataFrame): context_metrics.
        cctx (pd.DataFrame): context_concordance.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    arms, cols = meta["arms"], arm_colours(meta["arms"])
    keys = sample_order(meta, "sample")
    groups = {r["SAMPLE_KEY"]: r["GROUP"] for r in all_rows(meta)}
    glist = list(dict.fromkeys(groups[k] for k in keys))
    gcol, gmark = group_styles(glist)
    dims = ["cgi", "gene", "repeat", "ccre", "density", "neighbour"]
    mcol = [c for c in ctx.columns if c.startswith("meth_sitemean_pct")][0]
    min_cov = meta.get("min_cov", 5)
    for metric, ylab, stem, title in ((mcol, f"Mean CpG methylation (%), CpGs >= {min_cov}x", "F11_context_methylation", "Methylation by genomic context"),
                                      ("relative_depth", "Depth relative to the sample's genome-wide mean", "F12_context_depth", "Coverage bias by genomic context")):
        fig, axes = plt.subplots(2, 3, figsize=(12, 6.6))
        rng = np.random.default_rng(11)
        for ax, dim in zip(axes.ravel(), dims):
            classes = CONTEXTS[dim]
            w = 0.8 / len(arms)
            for ai, a in enumerate(arms):
                sub = ctx[(ctx.arm == a) & (ctx.context == dim) & (ctx.sample_key.isin(keys))]
                for ci, c in enumerate(classes):
                    sc = sub[sub["class"] == c]
                    v = sc[metric]
                    xpos = ci + (ai - (len(arms) - 1) / 2) * w
                    ax.bar(xpos, v.median() if len(v) else np.nan, width=w * 0.9, color=cols[a], alpha=0.75,
                           label=a if ci == 0 else None)
                    for g in glist:  # one marker and colour per replicate group, jittered so overlapping replicates stay visible
                        vg = sc[sc.sample_key.map(groups) == g][metric]
                        ax.scatter(xpos + rng.uniform(-w * 0.3, w * 0.3, len(vg)), vg, s=7, color=gcol[g], marker=gmark[g],
                                   edgecolor="white", lw=0.3, zorder=3)
            if metric == "relative_depth":
                ax.axhline(1, color=GREY, lw=0.5, ls="--")
            ax.set_xticks(range(len(classes)), [CONTEXT_TICKS.get(dim, {}).get(c, c) for c in classes], rotation=35, ha="right")
            ax.set_title(CONTEXT_TITLES[dim][0], fontsize=9)
            ax.set_xlabel(CONTEXT_TITLES[dim][1], fontsize=7)
        for row in axes:
            row[0].set_ylabel(wrap(ylab, 26))
        h, l = axes[0, 0].get_legend_handles_labels()
        for g in glist:
            h.append(plt.Line2D([], [], ls="", marker=gmark[g], color=gcol[g], markersize=4))
            l.append(f"{g} (n={sum(groups[k] == g for k in keys)})")
        fig.legend(h, l, loc="lower center", ncol=min(len(l), 6), frameon=False, fontsize=7, bbox_to_anchor=(0.5, -0.04))
        fig.suptitle(f"{title} (bars = median of biological samples; markers = samples, by replicate group)", y=1.01)
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        F.save(fig, stem, title,
               "Context families (one panel each; every CpG is in exactly one class per family): CpG island neighbourhood "
               "(UCSC cpgIslandExt; shore = 0-2 kb, shelf = 2-4 kb from an island, open sea = further); exclusive "
               "gene-structure class (GENCODE; promoter = TSS -1 kb to +500 bp; priority promoter > 5'UTR > 3'UTR > CDS "
               "> other exon > intron > upstream 1-5 kb > intergenic); RepeatMasker class; ENCODE SCREEN cCRE class; "
               "CpG density = number of OTHER CpGs within +-50 bp of the CpG (the CpG itself is not counted, so 0 = "
               "isolated CpG); singleton = no other CpG within +-10 bp (Liu et al. 2021). Bars = median over biological "
               "samples (control libraries excluded); markers = individual samples, coloured by replicate group and "
               "jittered horizontally so that near-identical replicates do not hide each other."
               + (f" Methylation = mean of per-CpG beta over CpGs with >= {min_cov} reads in that sample." if metric != "relative_depth" else
                  " Relative depth = mean depth of the class / mean depth of all nuclear CpGs of that sample (1 = no bias)."))
    if cctx.empty:
        return
    keys = sample_order(meta, "sample", pairs=True)
    for a, b in cctx[["arm_a", "arm_b"]].drop_duplicates().values.tolist():
        sub = cctx[(cctx.arm_a == a) & (cctx.arm_b == b) & (cctx.sample_key.isin(keys)) & (cctx.context.isin(dims))]
        sub = sub.assign(cls=sub["context"] + ":" + sub["class"])
        order = [f"{d}:{c}" for d in dims for c in CONTEXTS[d] if f"{d}:{c}" in set(sub["cls"])]
        lab = labels_of(meta)
        fig, axes = plt.subplots(1, 2, figsize=(13, 0.35 * len(keys) + 2.4))
        for ax, col, cmap, ttl, cbl in ((axes[0], "mean_diff", "RdBu_r", f"Mean signed difference {b} - {a} (beta)",
                                         f"{b} - {a} (beta)\nred = {b} higher, blue = {a} higher"),
                                        (axes[1], "mae", "magma_r", "Mean absolute difference (beta)",
                                         "MAE (beta)\n0 = identical; darker = larger disagreement")):
            M = sub.pivot_table(index="sample_key", columns="cls", values=col).reindex(index=keys, columns=order)
            lim = np.nanmax(np.abs(M.values)) if col == "mean_diff" else np.nanmax(M.values)
            im = ax.imshow(M.values, aspect="auto", cmap=cmap, vmin=-lim if col == "mean_diff" else 0, vmax=lim)
            ax.set_xticks(range(len(order)), order, rotation=90, fontsize=5.5)
            ax.set_yticks(range(len(keys)), [lab.get(k, k) for k in keys], fontsize=6)
            cb = fig.colorbar(im, ax=ax, shrink=0.8)
            cb.set_label(cbl, fontsize=7)
            ax.set_title(ttl)
        fig.tight_layout()
        F.save(fig, f"F13_context_agreement_{a}_vs_{b}", f"Agreement by genomic context {a} vs {b}",
               "Per sample and context class, the mean signed difference and the mean absolute difference of per-CpG "
               "methylation between arms at CpGs >= 10 reads in both (classes with >= 100 such CpGs). Left: direction and size "
               "of the systematic shift (white = no shift). Right: typical per-CpG disagreement regardless of direction.")


def fig_profiles(F: Fig, data: dict, meta: dict) -> None:
    """Metaprofiles (TSS, CGI, CTCF, gene body) of methylation and relative depth per replicate group, arms overlaid.

    Args:
        F (Fig): Figure collector.
        data (dict): bench_data.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    arms, cols = meta["arms"], arm_colours(meta["arms"])
    groups = {}
    for r in meta["design_rows"]:
        if r["ROLE"] == "sample":
            groups.setdefault(r["GROUP"], []).append(r["SAMPLE_KEY"])
    glist = list(groups)
    for what, ylab, stem in (("meth", "Mean CpG methylation (%)", "F14_profiles_methylation"),
                             ("depth", "Depth relative to genome mean", "F15_profiles_depth")):
        profs = list(data["profiles"])
        fig, axes = plt.subplots(len(glist), len(profs), figsize=(2.6 * len(profs), 2.0 * len(glist)), squeeze=False)
        for gi, g in enumerate(glist):
            for pi, p in enumerate(profs):
                ax = axes[gi, pi]
                P = data["profiles"][p]
                x = profile_x(P)
                for a in arms:
                    ser = [P["series"][f"{a}|{s}"][what] for s in dict.fromkeys(groups[g]) if f"{a}|{s}" in P["series"]]
                    if not ser:
                        continue
                    Y = np.asarray(ser, dtype=float)
                    ax.plot(x, Y.mean(axis=0), color=cols[a], lw=1, label=a)
                    if Y.shape[0] > 1:
                        ax.fill_between(x, Y.min(axis=0), Y.max(axis=0), color=cols[a], alpha=0.2, lw=0)
                if p == "gene_body":
                    gene_body_axis(ax, P)
                ax.set_title(f"{g}: {p}", fontsize=7)
                if gi == len(glist) - 1:
                    ax.set_xlabel(profile_xlabel(P), fontsize=6)
                if pi == 0:
                    ax.set_ylabel(wrap(ylab, 20), fontsize=7)
        h = [plt.Line2D([], [], color=cols[a], lw=1) for a in arms] + [plt.Rectangle((0, 0), 1, 1, color=GREY, alpha=0.3, lw=0)]
        fig.legend(h, [*arms, "range across replicates"], loc="lower center", ncol=len(h), frameon=False, fontsize=7,
                   bbox_to_anchor=(0.5, 0))
        fig.tight_layout(rect=(0, 0.6 / (2.0 * len(glist) + 0.6), 1, 1))
        F.save(fig, stem, "Metaprofiles: " + ("methylation" if what == "meth" else "coverage"),
               ((f"Mean beta over CpGs with >= {meta.get('min_cov', 5)} reads" if what == "meth" else
                 "Mean depth of all CpGs (uncovered included) / the sample's genome-wide mean CpG depth")
                + " in bins around the nearest feature: TSSs of GENCODE basic transcripts (+-5 kb, 100 bp bins, "
                "strand-oriented), CpG island centres (+-5 kb, 100 bp) and centres of cCREs labelled CTCF-bound "
                "(+-2 kb, 50 bp); gene bodies = longest basic transcript per gene, " + gene_layout_text(data) + ". "
                "Line = mean of the replicate group, band = range "
                "across replicates (none for a group of one); the arms of one library usually overlap, see the "
                "difference profile."))


def profile_x(P: dict) -> np.ndarray:
    """x positions of one profile: bin centres in bp, or bin index + 0.5 for the scaled gene body.

    Args:
        P (dict): One entry of bench_data profiles.

    Returns:
        np.ndarray: x positions.
    """
    if "layout" in P:
        return np.arange(len(P["x"])) + 0.5
    return np.asarray(P["x"], dtype=float)


def profile_xlabel(P: dict) -> str:
    """x-axis title of one profile; for the scaled gene body it is built from the layout.

    Args:
        P (dict): One entry of bench_data profiles.

    Returns:
        str: Axis title (two lines for the gene body).
    """
    L = P.get("layout")
    if not L:
        return wrap(P["xlabel"], 44)
    return (f"Scaled gene body: TSS to TES in {L['body_bins']} bins\n{L['flank_bp'] / 1000:g} kb flanks in "
            f"{L['flank_bins']} bins of {L['flank_bp'] / L['flank_bins']:g} bp")


def gene_layout_text(data: dict) -> str:
    """Describe the scaled gene-body layout of a run in words.

    Args:
        data (dict): bench_data.

    Returns:
        str: Description.
    """
    L = data["profiles"].get("gene_body", {}).get("layout")
    if not L:
        return "TSS to TES scaled"
    return (f"scaled like deepTools computeMatrix scale-regions: {L['flank_bp'] / 1000:g} kb upstream of the TSS in "
            f"{L['flank_bins']} bins of {L['flank_bp'] / L['flank_bins']:g} bp, TSS to TES in {L['body_bins']} equal "
            f"bins of the gene length, {L['flank_bp'] / 1000:g} kb downstream of the TES as upstream")


def gene_body_axis(ax: plt.Axes, P: dict) -> None:
    """Ticks for the scaled gene body: flank ends, TSS and TES at the bin boundaries.

    Args:
        ax (plt.Axes): Axis.
        P (dict): The gene_body profile with its layout.

    Returns:
        None.
    """
    L = P["layout"]
    nf, nb, kb = L["flank_bins"], L["body_bins"], f"{L['flank_bp'] / 1000:g} kb"
    ax.set_xlim(0, 2 * nf + nb)
    ax.set_xticks([0, nf, nf + nb, 2 * nf + nb], [f"-{kb}", "TSS", "TES", f"+{kb}"])
    for v in (nf, nf + nb):
        ax.axvline(v, color=GREY, lw=0.4, ls=":")


def fig_profile_difference(F: Fig, data: dict, meta: dict) -> None:
    """Metaprofile differences (arm B - arm A) of methylation per replicate group, one line per sample.

    In pipeline mode the arms usually overlap on the absolute profiles; the difference shows where along TSS, CGI,
    CTCF sites and gene bodies the processing changes the reported methylation.

    Args:
        F (Fig): Figure collector.
        data (dict): bench_data.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    lab = labels_of(meta)
    groups = {}
    for r in sorted(meta["design_rows"], key=lambda r: r["GROUP"]):
        if r["ROLE"] == "sample" and r.get("INCLUDED", "yes") == "yes":
            groups.setdefault(r["GROUP"], []).append(r["SAMPLE_KEY"])
    profs = list(data["profiles"])
    for a, b in meta["pairs"]:
        fig, axes = plt.subplots(len(groups), len(profs), figsize=(2.6 * len(profs), 1.9 * len(groups)), squeeze=False)
        for gi, (g, sks) in enumerate(groups.items()):
            for pi, p in enumerate(profs):
                ax = axes[gi, pi]
                P = data["profiles"][p]
                x = profile_x(P)
                for sk in dict.fromkeys(sks):
                    sa, sb = P["series"].get(f"{a}|{sk}"), P["series"].get(f"{b}|{sk}")
                    if sa and sb:
                        ax.plot(x, np.asarray(sb["meth"]) - np.asarray(sa["meth"]), lw=0.8, label=lab.get(sk, sk),
                                color=f"C{list(dict.fromkeys(sks)).index(sk) % 10}")
                ax.axhline(0, color="black", lw=0.4)
                if p == "gene_body":
                    gene_body_axis(ax, P)
                ax.set_title(f"{g}: {p}", fontsize=7)
                if gi == len(groups) - 1:
                    ax.set_xlabel(profile_xlabel(P), fontsize=6)
            axes[gi, -1].legend(frameon=False, fontsize=5, bbox_to_anchor=(1.0, 1), loc="upper left")
        fig.supylabel(f"Methylation difference, {b} - {a} (percentage points)", fontsize=8)
        fig.tight_layout()
        F.save(fig, f"F14b_profile_difference_{a}_vs_{b}", f"Metaprofile difference {b} - {a}",
               "Difference in mean CpG methylation (percentage points) between arms along the metaprofiles, one line "
               "per sample; 0 = the arms report the same level at that position.")


def fig_chrom(F: Fig, data: dict, meta: dict) -> None:
    """Per-chromosome global methylation, arm B minus arm A per sample.

    Args:
        F (Fig): Figure collector.
        data (dict): bench_data.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    lab = labels_of(meta)
    order = sample_order(meta, "sample")  # control libraries (spike-in mixes, very low human depth) would dominate the scale
    chroms = meta["reference_manifest"]["chroms"]
    palette = plt.get_cmap("tab20").colors
    fig, ax = plt.subplots(figsize=(10, 3.2))
    w = 0.8 / max(len(order), 1)
    for (a, b) in meta["pairs"][:1]:
        for i, sk in enumerate(order):
            ca, cb = data["sample_curves"].get(f"{a}|{sk}"), data["sample_curves"].get(f"{b}|{sk}")
            if not ca or not cb:
                continue
            d = [cb["chrom_meth_pct"][c] - ca["chrom_meth_pct"][c] for c in chroms]
            ax.bar(np.arange(len(chroms)) + (i - len(order) / 2) * w, d, width=w, label=lab.get(sk, sk), color=palette[i % len(palette)])
        ax.set_ylabel(wrap(f"Methylation difference {b} - {a} (pp)", 26))
        ax.set_title(f"{b} - {a}: read-weighted CpG methylation per chromosome", fontsize=9)
    ax.axhline(0, color="black", lw=0.5)
    ax.set_xticks(range(len(chroms)), chroms, rotation=60)
    ax.legend(frameon=False, ncol=1 if len(order) <= 14 else 2, fontsize=5.5, bbox_to_anchor=(1.01, 1), loc="upper left")
    fig.tight_layout()
    F.save(fig, "F16_chromosome_difference", "Per-chromosome methylation difference",
           "Read-weighted CpG methylation per chromosome (sum of methylated reads / sum of reads), difference between "
           "the first arm pair in percentage points (pp), one bar per sample. "
           "Biological samples only (control libraries are excluded). chrY/chrM differences reflect mapping of "
           "low-complexity and organellar reads; in female samples chrY carries only mis-mapped reads.")


def fig_mbias(F: Fig, data: dict, meta: dict) -> None:
    """M-bias curves per arm for every sample (OT/OB x R1/R2) with the inclusion bounds each pipeline applied.

    Lines are coloured by replicate group (control libraries grey and dashed) with a shared legend; all panels share
    one y-axis; each distinct inclusion bound is drawn once per panel.

    Args:
        F (Fig): Figure collector.
        data (dict): bench_data.
        meta (dict): bench_data meta.

    Returns:
        None.
    """
    mb = data.get("mbias") or {}
    if not mb:
        return
    arms = meta["arms"]
    roles = {r["SAMPLE_KEY"]: r["ROLE"] for r in all_rows(meta)}
    groups = {r["SAMPLE_KEY"]: r["GROUP"] for r in all_rows(meta)}
    glist = list(dict.fromkeys(groups[k] for k in sample_order(meta, "sample")))
    gcol, _ = group_styles(glist)
    tracks = ["OT/R1", "OT/R2", "OB/R1", "OB/R2"]
    fig, axes = plt.subplots(len(arms), 4, figsize=(11, 2.1 * len(arms) + 0.5), squeeze=False, sharey=True)
    for ai, a in enumerate(arms):
        for ti, t in enumerate(tracks):
            ax = axes[ai, ti]
            bset = {}
            for key, c in mb.items():
                if not key.startswith(a + "|") or t not in c["tracks"]:
                    continue
                sk = key.split("|", 1)[1]
                ctl = roles.get(sk) != "sample"
                y = np.asarray(c["tracks"][t]["meth"], dtype=float)
                y[y < 0] = np.nan
                ax.plot(c["tracks"][t]["pos"], y, color=GREY if ctl else gcol.get(groups.get(sk), GREY),
                        lw=0.6, alpha=0.8, ls="--" if ctl else "-")
                bnd = c["bounds"].get(t.split("/")[0])
                if bnd:
                    first, last = (bnd[0], bnd[1]) if t.endswith("R1") else (bnd[2], bnd[3])
                    for v in (first, last):
                        if v:
                            bset[v] = bset.get(v, 0) + 1
            for v, n in bset.items():
                ax.axvline(v, color="black", lw=0.5, ls=":", alpha=0.4 + 0.6 * n / max(bset.values()))
            ax.set_title(f"{a}: {t}", fontsize=7)
            ax.set_xlabel("Read position (bp)" if ai == len(arms) - 1 else "")
            ax.set_ylabel(wrap("CpG methylation (%)", 14) if ti == 0 else "")
    h = [plt.Line2D([], [], color=gcol[g], lw=1) for g in glist] + [plt.Line2D([], [], color=GREY, lw=1, ls="--"),
                                                                    plt.Line2D([], [], color="black", lw=0.6, ls=":")]
    l = glist + ["control libraries", "inclusion bound (darker = more libraries)"]
    fig.legend(h, l, loc="lower center", ncol=min(len(l), 6), frameon=False, fontsize=6.5, bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    F.save(fig, "F17_mbias", "M-bias by arm",
           "CpG methylation per read position for every library (one line each, coloured by replicate group; control "
           "libraries grey and dashed), per strand (OT/OB) and read (R1/R2), one row per arm; all panels share one "
           "y-axis. Dotted vertical lines = first/last read positions the pipeline kept for methylation calling, one "
           "line per distinct value (darker = shared by more libraries). Positions outside the bounds are not called.")


def render_all(out: Path) -> list[dict]:
    """Render every figure from ``<out>/tables`` and ``<out>/data/bench_data.json``.

    Args:
        out (Path): Benchmark output directory.

    Returns:
        list[dict]: Written figures (stem, title, caption); also saved to ``figures/figures.json``.
    """
    data = json.loads((out / "data" / "bench_data.json").read_text())
    meta = data["meta"]
    t = lambda n: pd.read_csv(out / "tables" / f"{n}.tsv", sep="\t", dtype={"sample_key": str, "sample_1": str, "sample_2": str}) if (out / "tables" / f"{n}.tsv").stat().st_size > 1 else pd.DataFrame()  # noqa: E731
    lib, pw, thr = t("sample_arm_metrics"), t("pairwise_concordance"), t("concordance_by_threshold")
    ctx, cctx, rep = t("context_metrics"), t("context_concordance"), t("replicate_concordance")
    F = Fig(out)
    pair_figs = {"fig_library_differences", "fig_overlap", "fig_density", "fig_threshold", "fig_bland_altman", "fig_discordance",
                 "fig_profile_difference"}
    no_pairs = not meta.get("pairs")
    for fn, args in ((fig_library, (lib, meta)), (fig_library_differences, (lib, meta)), (fig_coverage_curves, (data, meta)), (fig_overlap, (pw, meta)),
                     (fig_meth_distribution, (data, meta)), (fig_density, (data, pw, meta)), (fig_threshold, (thr, meta)),
                     (fig_bland_altman, (data, pw, meta)), (fig_discordance, (pw, meta)), (fig_cross_sample, (data, meta)),
                     (fig_replicates, (rep, meta)), (fig_context, (ctx, cctx, meta)), (fig_profiles, (data, meta)), (fig_profile_difference, (data, meta)),
                     (fig_chrom, (data, meta)), (fig_mbias, (data, meta))):
        if no_pairs and fn.__name__ in pair_figs:
            # A design with one arm has no arm pairs: the pair figures are not applicable (not a failure).
            F.written.append({"stem": None, "title": fn.__name__, "caption": "NOT APPLICABLE: the design has a single arm (no arm pairs)"})
            continue
        try:
            fn(F, *args)
        except Exception as e:  # a failed figure is reported, not hidden
            LOG.error("figure %s failed: %s", fn.__name__, e)
            F.written.append({"stem": None, "title": fn.__name__, "caption": f"FAILED: {e}"})
    (out / "figures" / "figures.json").write_text(json.dumps(F.written, indent=2))
    return F.written
