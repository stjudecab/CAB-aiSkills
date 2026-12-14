#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: pqc_plots.py
# Description:
# Figures for peak-qc-evaluation.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Figures for peak-qc-evaluation.

Every figure has a title, labelled axes with units, a legend where several series are shown, a colour-blind-safe
palette (Okabe-Ito), a 300-dpi PNG, a vector PDF and a 130-dpi ``*.web.png`` used for embedding in the HTML report.
"""

from __future__ import annotations

import re
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from adjustText import adjust_text  # noqa: E402

import pqc_common as pc  # noqa: E402

OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#000000"]
VERDICT_COLOURS = {"GOOD": "#009E73", "ACCEPTABLE": "#56B4E9", "CAUTION": "#E69F00", "POOR": "#D55E00", "INCONCLUSIVE": "#999999"}
GROUP_VERDICT_COLOURS = {"CONCORDANT": "#009E73", "MODERATE": "#E69F00", "OUTLIER_PRESENT": "#CC79A7", "DISCORDANT": "#D55E00",
                         "INSUFFICIENT_DATA": "#999999", "NO_REPLICATE": "#999999"}


def short_names(names: list[str]) -> dict[str, str]:
    """Shorten sample names for axis labels without creating duplicates.

    Args:
        names (list[str]): Full sample names.

    Returns:
        dict[str, str]: Full -> short label (leading numeric ID kept when needed to stay unique, genome suffix removed; '<name> (<lab ID>)' when a lab ID is registered).
    """
    out = {}
    for n in names:
        s = re.sub(r"\.(hg19|hg38|mm9|mm10|mm39|t2t)$", "", n, flags=re.I)
        s = re.sub(r"^\d{5,}_", "", s)
        out[n] = s if len(s) <= 34 else s[:15] + "..." + s[-16:]
    if len(set(out.values())) < len(out):
        for n in names:
            out[n] = re.sub(r"\.(hg19|hg38|mm9|mm10|mm39|t2t)$", "", n, flags=re.I)[:34]
    # Barcode-style names carry no meaning: show "<original name> (<lab ID>)" when a lab ID is known.
    for n in names:
        if n in pc.LAB_IDS:
            out[n] = pc.display_label(n, 34, short=out[n])
    return out


GENOME_SUFFIX = r"\.(hg19|hg38|mm9|mm10|mm39|t2t)$"
LABEL_MODES = ("sample", "labId", "both")
LABEL_MODE = "sample"


def set_label_mode(mode: str) -> None:
    """Choose how samples are named in the figures.

    Args:
        mode (str): 'sample' (the full sample name without genome suffix, the default), 'labId' (lab ID only) or 'both'
            (lab ID on the first line, sample name on the second).
    """
    global LABEL_MODE
    if mode not in LABEL_MODES:
        raise ValueError(f"label mode must be one of {LABEL_MODES}, got {mode!r}")
    LABEL_MODE = mode


def id_labels(names: list[str]) -> dict[str, str]:
    """Sample labels for figures, chosen by LABEL_MODE (default 'sample': the full sample name).

    The full sample name is the default because lab barcodes and numeric IDs alone do not tell a reader which sample a
    point is. The lab ID alone is only used when explicitly requested with ``labelMode='labId'``.

    Args:
        names (list[str]): Full sample names.

    Returns:
        dict[str, str]: Full -> label. Falls back to the full sample name when lab IDs are missing or not unique.
    """
    if LABEL_MODE == "sample":
        return {n: re.sub(GENOME_SUFFIX, "", n, flags=re.I) for n in names}
    if LABEL_MODE in ("labId", "both") and all(n in pc.LAB_IDS for n in names) and len(set(pc.LAB_IDS[n] for n in names)) == len(names):
        if LABEL_MODE == "labId":
            return {n: pc.LAB_IDS[n] for n in names}
        return {n: f"{pc.LAB_IDS[n]}\n{re.sub(GENOME_SUFFIX, '', n, flags=re.I)}" for n in names}
    # Lab IDs unavailable or not unique: fall back to the full sample name (never to the bare numeric prefix).
    return {n: re.sub(GENOME_SUFFIX, "", n, flags=re.I) for n in names}


def finish(fig: plt.Figure, note: str = "", legend_pad: float = 0.0) -> None:
    """Lay the figure out and add a wrapped red footnote below it (no overlap with the axes).

    Args:
        fig (plt.Figure): Figure.
        note (str): Footnote text (may be empty).
        legend_pad (float): Figure fraction reserved at the bottom for a figure legend.
    """
    if note:
        wrapped = textwrap.fill(note, 110)
        lines = wrapped.count("\n") + 1
        fig.tight_layout(rect=(0, 0.02 + 0.03 * lines + legend_pad, 1, 1))
        fig.text(0.5, 0.005 + legend_pad, wrapped, ha="center", va="bottom", fontsize=6.5, color="#a40000")
    else:
        fig.tight_layout(rect=(0, legend_pad, 1, 1))


def save(fig: plt.Figure, base: Path) -> dict[str, str]:
    """Save a figure as 300-dpi PNG, PDF and a 130-dpi web PNG.

    Args:
        fig (plt.Figure): Figure.
        base (Path): Path without extension; the parent directory is created.

    Returns:
        dict[str, str]: Paths of the written files ('png', 'pdf', 'web').
    """
    base.parent.mkdir(parents=True, exist_ok=True)
    paths = {"png": f"{base}.png", "pdf": f"{base}.pdf", "web": f"{base}.web.png"}
    fig.savefig(paths["png"], dpi=300, bbox_inches="tight")
    fig.savefig(paths["pdf"], bbox_inches="tight")
    fig.savefig(paths["web"], dpi=130, bbox_inches="tight")
    plt.close(fig)
    return paths


def safe(text: str) -> str:
    """Make a string safe for file names.

    Args:
        text (str): Arbitrary label.

    Returns:
        str: Label with non [A-Za-z0-9_.-] characters replaced by '_'.
    """
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(text))


def cluster_order(m: np.ndarray) -> list[int]:
    """Leaf order of an average-linkage hierarchical clustering on 1 - Spearman.

    Args:
        m (np.ndarray): Square correlation matrix [n, n] (unitless, -1 to 1; NaN allowed).

    Returns:
        list[int]: Indices of m in dendrogram leaf order (identity order when n < 3).
    """
    from scipy.cluster.hierarchy import leaves_list, linkage
    from scipy.spatial.distance import squareform
    n = m.shape[0]
    if n < 3:
        return list(range(n))
    x = np.where(np.isfinite(m), m, np.nanmin(m) if np.isfinite(m).any() else 0.0)
    d = 1.0 - (x + x.T) / 2.0  # symmetric distance [n, n]; a correlation of 1 gives distance 0
    np.fill_diagonal(d, 0.0)
    z = linkage(squareform(d, checks=False), method="average")
    return [int(i) for i in leaves_list(z)]


INTERACTIVE_HEATMAP = """
<div class="ihm" id="__ID__">
<div class="ihm-controls">
<label><input type="checkbox" class="ihm-row"> hierarchical clustering of rows</label>
<label><input type="checkbox" class="ihm-col"> hierarchical clustering of columns</label>
</div>
<div class="muted ihm-status"></div>
<div class="ihm-wrap"><canvas></canvas></div>
<div class="muted ihm-tip">Hover a cell for its value.</div>
<p class="muted">Colour: Spearman correlation of binned signal (viridis; {vmin_txt} to 1.00; unitless). Clustering is average linkage on 1 - Spearman; it reorders only, the values are unchanged. The static copy is in figures/supplemental/.</p>
</div>
<script>
(function () {
  var D = __DATA__;
  var root = document.getElementById("__ID__");
  var cv = root.querySelector("canvas"), ctx = cv.getContext("2d");
  var tip = root.querySelector(".ihm-tip"), status = root.querySelector(".ihm-status");
  var rowBox = root.querySelector(".ihm-row"), colBox = root.querySelector(".ihm-col");
  var n = D.labels.length;
  var cell = Math.max(14, Math.min(34, Math.floor(560 / n)));
  var stops = [[0.267,0.005,0.329],[0.230,0.322,0.546],[0.128,0.567,0.551],[0.369,0.789,0.383],[0.993,0.906,0.144]];
  var lw = 0, th = 0, dpr = window.devicePixelRatio || 1;
  function colour(t) {
    t = Math.max(0, Math.min(1, t));
    var x = t * (stops.length - 1), k = Math.min(stops.length - 2, Math.floor(x)), f = x - k;
    return [0, 1, 2].map(function (q) { return Math.round(255 * (stops[k][q] + (stops[k + 1][q] - stops[k][q]) * f)); });
  }
  function order() {
    return { r: rowBox.checked ? D.rowCluster : D.rowDefault, c: colBox.checked ? D.colCluster : D.colDefault };
  }
  function layout() {
    ctx.font = "11px sans-serif";
    var w = 0;
    D.labels.forEach(function (s) { w = Math.max(w, ctx.measureText(s).width); });
    lw = Math.ceil(w) + 12; th = Math.ceil(w) + 12;
    cv.style.width = (lw + n * cell + 4) + "px";
    cv.style.height = (th + n * cell + 4) + "px";
    cv.width = Math.round((lw + n * cell + 4) * dpr);
    cv.height = Math.round((th + n * cell + 4) * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  function draw() {
    var o = order(), vmin = D.vmin, span = 1 - vmin;
    ctx.clearRect(0, 0, cv.width, cv.height);
    ctx.font = "11px sans-serif";
    ctx.fillStyle = "#222";
    status.textContent = "Rows: " + (rowBox.checked ? "clustered" : "sample order") + "; columns: " + (colBox.checked ? "clustered" : "sample order") + ".";
    for (var i = 0; i < n; i++) {
      ctx.textAlign = "right"; ctx.textBaseline = "middle";
      ctx.fillText(D.labels[o.r[i]], lw - 6, th + i * cell + cell / 2);
      ctx.save();
      ctx.translate(lw + i * cell + cell / 2, th - 6);
      ctx.rotate(-Math.PI / 2);
      ctx.textAlign = "right"; ctx.textBaseline = "middle";
      ctx.fillText(D.labels[o.c[i]], 0, 0);
      ctx.restore();
    }
    for (var r = 0; r < n; r++) {
      for (var c = 0; c < n; c++) {
        var v = D.m[o.r[r]][o.c[c]], x = lw + c * cell, y = th + r * cell;
        if (v === null) { ctx.fillStyle = "#eeeeee"; }
        else { var rgb = colour((v - vmin) / span); ctx.fillStyle = "rgb(" + rgb.join(",") + ")"; }
        ctx.fillRect(x, y, cell, cell);
        ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 0.5; ctx.strokeRect(x, y, cell, cell);
        if (v !== null && n <= 16) {
          var t = (v - vmin) / span;
          ctx.fillStyle = t < 0.5 ? "#ffffff" : "#000000";
          ctx.textAlign = "center"; ctx.textBaseline = "middle";
          ctx.fillText(v.toFixed(2), x + cell / 2, y + cell / 2);
        }
      }
    }
  }
  cv.addEventListener("mousemove", function (ev) {
    var b = cv.getBoundingClientRect(), x = ev.clientX - b.left, y = ev.clientY - b.top, o = order();
    var c = Math.floor((x - lw) / cell), r = Math.floor((y - th) / cell);
    if (r < 0 || c < 0 || r >= n || c >= n) { tip.textContent = "Hover a cell for its value."; return; }
    var v = D.m[o.r[r]][o.c[c]];
    tip.textContent = D.labels[o.r[r]] + " vs " + D.labels[o.c[c]] + ": " + (v === null ? "NA" : v.toFixed(3)) + " (Spearman)";
  });
  rowBox.addEventListener("change", draw);
  colBox.addEventListener("change", draw);
  layout();
  draw();
})();
</script>
"""


def interactive_heatmap(out: Path, target: str, labels: list[str], matrix: np.ndarray, vmin: float) -> str:
    """Write a self-contained interactive Spearman heatmap (HTML fragment) with row and column clustering toggles.

    The page starts in sample order. Ticking the row or column toggle reorders that axis to the leaf order of an
    average-linkage hierarchical clustering computed in Python (1 - Spearman distance). Values are embedded once; the
    fragment needs no network access.

    Args:
        out (Path): Replicate output directory; the fragment goes to out/figures.
        target (str): Target label (used in the file name and element id).
        labels (list[str]): Display label per row/column in sample order (length n).
        matrix (np.ndarray): Spearman matrix [n, n] in sample order (NaN allowed, rendered as NA).
        vmin (float): Lower bound of the colour scale (the static figure uses the same bound).

    Returns:
        str: Path of the written HTML fragment.
    """
    import json
    m = np.asarray(matrix, dtype=float)
    data = {"labels": labels, "m": [[None if not np.isfinite(v) else round(float(v), 4) for v in row] for row in m],
            "vmin": float(vmin), "rowDefault": list(range(len(labels))), "colDefault": list(range(len(labels))),
            "rowCluster": cluster_order(m), "colCluster": cluster_order(m.T)}
    ident = f"ihm_{safe(target)}"
    html = (INTERACTIVE_HEATMAP.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
            .replace("__ID__", ident).replace("{vmin_txt}", f"{vmin:.2f}"))
    path = out / "figures" / f"{safe(target)}.spearman.interactive.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html)
    return str(path)


def replicate_figures(out: Path, target: str, names: list[str], meta: pd.DataFrame, corr: dict, tinfo: dict, ctrl_set: set[str]) -> dict[str, str]:
    """Draw the PCA figure, the interactive Spearman heatmap and the static supplemental heatmap of one target.

    The PCA and the static heatmap are written under out/figures (PCA) and out/figures/supplemental (static heatmap).
    Sample labels come from id_labels (full sample names by default). Overlapping labels are moved with adjustText.

    Args:
        out (Path): Replicate output directory (figures go to out/figures).
        target (str): Target label.
        names (list[str]): Samples in matrix order (IP samples first, then controls).
        meta (pd.DataFrame): Samples table indexed by sample (needs 'condition').
        corr (dict): Bin-set -> {'spearman': matrix, ...}.
        tinfo (dict): Target info containing 'pca' and 'groups'.
        ctrl_set (set[str]): Control samples among names.

    Returns:
        dict[str, str]: 'pca' (web PNG path), 'corr_interactive' (HTML fragment path), 'corr_static' (web PNG path, supplemental).
    """
    tags = id_labels(names)
    conds = sorted({str(meta.loc[n, "condition"]) for n in names if n not in ctrl_set})
    cmap = {c: OKABE_ITO[i % len(OKABE_ITO)] for i, c in enumerate(conds)}
    outliers = {o["sample"] for g in tinfo["groups"].values() for o in g.get("outliers", [])}
    sets = [k for k in ("peak_bins", "genomewide") if k in tinfo["pca"]]
    figs = {}
    fig, axes = plt.subplots(1, len(sets), figsize=(6.2 * len(sets), 5.4), squeeze=False)
    for ax, k in zip(axes[0], sets):
        sc = tinfo["pca"][k]["scores"]
        ev = tinfo["pca"][k]["explained"]
        texts = []
        for n in names:
            v = sc[n]
            x = v[0] if len(v) > 0 else 0.0
            y = v[1] if len(v) > 1 else 0.0
            is_c = n in ctrl_set
            colour = "#7f7f7f" if is_c else cmap[str(meta.loc[n, "condition"])]
            ax.scatter([x], [y], s=70, c=colour, marker="s" if is_c else "o", edgecolors="black", linewidths=1.6 if n in outliers else 0.4, zorder=3)
            texts.append(ax.text(x, y, tags[n], fontsize=7, zorder=4))
        ax.axhline(0, color="#cccccc", lw=0.6, zorder=1)
        ax.axvline(0, color="#cccccc", lw=0.6, zorder=1)
        ax.set_xlabel(f"PC1 ({100 * ev[0]:.1f}% of variance; log2 signal, arbitrary units)" if len(ev) else "PC1")
        ax.set_ylabel(f"PC2 ({100 * ev[1]:.1f}% of variance)" if len(ev) > 1 else "PC2 (not defined for 2 samples)")
        ax.set_title(f"{target}: PCA on {'peak-overlapping bins' if k == 'peak_bins' else 'all bins with signal'}", fontsize=10)
        repel_labels(ax, texts)
    handles = [plt.Line2D([], [], marker="o", ls="", color=cmap[c], markeredgecolor="black", label=f"condition {c}") for c in conds]
    if ctrl_set:
        handles.append(plt.Line2D([], [], marker="s", ls="", color="#7f7f7f", markeredgecolor="black", label="control"))
    if outliers:
        handles.append(plt.Line2D([], [], marker="o", ls="", color="white", markeredgecolor="black", markeredgewidth=1.8, label="flagged replicate outlier"))
    fig.legend(handles=handles, fontsize=7, loc="lower center", ncol=min(len(handles), 4), frameon=True, bbox_to_anchor=(0.5, 0.0))
    note = "; ".join(tinfo.get("notes", []))
    finish(fig, note, legend_pad=0.08)
    figs["pca"] = save(fig, out / "figures" / f"{safe(target)}.pca")["web"]
    k = "peak_bins" if "peak_bins" in corr else "genomewide"
    mat = corr[k]["spearman"]
    order = sorted(range(len(names)), key=lambda i: (names[i] in ctrl_set, str(meta.loc[names[i], "condition"]), names[i]))
    m = mat[np.ix_(order, order)]
    lab = [tags[names[i]] for i in order]
    finite = m[np.isfinite(m)]
    vmin = float(np.floor(finite.min() * 10) / 10) if len(finite) else 0.0
    figs["corr_interactive"] = interactive_heatmap(out, target, lab, m, vmin)
    # Static heatmap: supplemental only (the report embeds the interactive one).
    size = max(5.0, 0.55 * len(names) + 2.5)
    longest = max(len(x) for x in lab)
    fig, ax = plt.subplots(figsize=(size + 0.04 * longest, size * 0.9 + 0.045 * longest))
    im = ax.imshow(m, vmin=vmin, vmax=1.0, cmap="viridis")
    ax.set_xticks(range(len(lab)), lab, rotation=70, ha="right", fontsize=7)
    ax.set_yticks(range(len(lab)), lab, fontsize=7)
    for i in range(len(lab)):
        for j in range(len(lab)):
            if np.isfinite(m[i, j]):
                ax.text(j, i, f"{m[i, j]:.2f}", ha="center", va="center", fontsize=6.5, color="white" if m[i, j] < (vmin + 1) / 2 + 0.05 else "black")
    cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cb.set_label("Spearman correlation (unitless)")
    ax.set_xlabel("sample")
    ax.set_ylabel("sample")
    ax.set_title(f"{target}: Spearman correlation of binned signal ({'peak-overlapping bins' if k == 'peak_bins' else 'all bins with signal'}), sample order", fontsize=9)
    finish(fig, note)
    figs["corr_static"] = save(fig, out / "figures" / "supplemental" / f"{safe(target)}.spearman")["web"]
    return figs


def repel_labels(ax: plt.Axes, texts: list) -> None:
    """Move point labels apart with adjustText so that they do not overlap each other or the points.

    Args:
        ax (plt.Axes): Axes holding the points and the text objects.
        texts (list): matplotlib Text objects created with ax.text.
    """
    if texts:
        adjust_text(texts, ax=ax, expand=(1.2, 1.4), arrowprops=dict(arrowstyle="-", color="#666666", lw=0.5))


def overview_figure(out: Path, samples: pd.DataFrame, verdicts: pd.DataFrame) -> str:
    """Plot depth, duplication and peak counts per sample, coloured by verdict.

    Args:
        out (Path): Output directory.
        samples (pd.DataFrame): samples.tsv content.
        verdicts (pd.DataFrame): verdicts.tsv content.

    Returns:
        str: Web PNG path.
    """
    d = samples.merge(verdicts[["sample", "verdict"]], on="sample").reset_index(drop=True)
    short = short_names(d["sample"].tolist())
    lab = [short[s] for s in d["sample"]]
    colours = [VERDICT_COLOURS.get(v, "#999999") for v in d["verdict"]]
    n = len(d)
    fig, axes = plt.subplots(1, 3, figsize=(15, max(3.5, 0.28 * n + 1.8)), sharey=True)
    specs = [("usable_fragments", "usable fragments (millions)", 1e6, False), ("dup_pct", "duplicate reads (% of mapped reads)", 1.0, False), ("peaks_primary", "called peaks (count, log scale)", 1.0, True)]
    for ax, (col, label, div, logx) in zip(axes, specs):
        vals = pd.to_numeric(d[col], errors="coerce") / div
        if vals.notna().sum() == 0:
            ax.text(0.5, 0.5, "not available\nin the source data", ha="center", va="center", transform=ax.transAxes, fontsize=9, color="#555555")
            ax.set_xticks([])
            ax.set_title(label.split(" (")[0], fontsize=9)
            ax.invert_yaxis()
            continue
        ax.barh(range(n), vals.fillna(0), color=colours, edgecolor="black", linewidth=0.3)
        for i, v in enumerate(vals):
            if pd.isna(v):
                ax.text(0, i, " n/a", va="center", fontsize=6, color="#555555")
        if logx:
            ax.set_xscale("symlog", linthresh=10)
        ax.set_xlabel(label, fontsize=8)
        ax.set_title(label.split(" (")[0], fontsize=9)
        ax.invert_yaxis()
    axes[0].set_yticks(range(n), lab, fontsize=6.5)
    axes[0].set_ylabel("sample")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c, label=v) for v, c in VERDICT_COLOURS.items()]
    fig.legend(handles=handles, title="verdict", fontsize=7, loc="lower center", ncol=len(handles), bbox_to_anchor=(0.5, -0.02))
    fig.suptitle("Per-sample QC overview (bar colour = verdict)", fontsize=10)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    return save(fig, out / "figures" / "overview")["web"]


def context_figure(out: Path, target: str, frac: pd.DataFrame, order: list[str], groups: dict[str, str]) -> str:
    """Stacked bar of the chromatin-state composition of peaks per sample.

    Args:
        out (Path): Output directory.
        target (str): Target label.
        frac (pd.DataFrame): Rows = samples, columns = state groups, values = fraction of peaks (sums to 1).
        order (list[str]): Column order.
        groups (dict[str, str]): State-group -> colour.

    Returns:
        str: Web PNG path.
    """
    short = short_names(list(frac.index))
    fig, ax = plt.subplots(figsize=(max(5.5, 0.7 * len(frac) + 3), 4.6))
    bottom = np.zeros(len(frac))
    for g in order:
        if g in frac.columns:
            ax.bar(range(len(frac)), frac[g].to_numpy(), bottom=bottom, color=groups.get(g, "#999999"), edgecolor="white", linewidth=0.3, label=g)
            bottom += frac[g].to_numpy()
    ax.set_xticks(range(len(frac)), [short[s] for s in frac.index], rotation=60, ha="right", fontsize=7)
    ax.set_ylabel("fraction of peaks (largest-overlap state)")
    ax.set_xlabel("sample")
    ax.set_ylim(0, 1)
    ax.set_title(f"{target}: chromatin-state composition of peaks")
    ax.legend(fontsize=7, loc="center left", bbox_to_anchor=(1.01, 0.5), title="state group")
    fig.tight_layout()
    return save(fig, out / "figures" / f"{safe(target)}.context")["web"]


def signal_figure(out: Path, curves: pd.DataFrame, meta: dict[str, dict]) -> str:
    """Signal concentration figure: cumulative-signal curves per target and a Gini-delta versus own-peak-share plot.

    Top row: for each target, the cumulative share of signal against the top-ranked fraction of bins (log axis). IP
    curves are coloured, the control of each IP is dashed black, and the diagonal is what uniform signal would give.
    Bottom: each IP sample as a point, x = Gini(IP) - Gini(control), y = share of signal in the sample's own peak bins,
    coloured by verdict. Points right of zero are more concentrated than their control.

    Args:
        out (Path): Output directory.
        curves (pd.DataFrame): sample, bin_fraction, cum_signal_fraction (from signal_curves).
        meta (dict[str, dict]): Per sample: target, is_control, control, verdict, delta (float|None), sip (float|None).

    Returns:
        str: Web PNG path.
    """
    ips = sorted({s for s, m in meta.items() if not m["is_control"] and s in set(curves["sample"])})
    targets = sorted({meta[s]["target"] for s in ips}) or ["none"]
    nt = len(targets)
    fig = plt.figure(figsize=(max(6.0, 4.2 * nt), 8.6))
    gs = fig.add_gridspec(2, nt, height_ratios=[1.25, 1.0])
    full = {n: re.sub(GENOME_SUFFIX, "", n, flags=re.I) for n in meta}
    for i, t in enumerate(targets):
        ax = fig.add_subplot(gs[0, i])
        members = [s for s in ips if meta[s]["target"] == t]
        for k, s in enumerate(members):
            c = curves[curves["sample"] == s]
            ax.plot(c["bin_fraction"], c["cum_signal_fraction"], color=OKABE_ITO[k % len(OKABE_ITO)], lw=1.4, label=full[s])
            ctrl = meta[s].get("control")
            if ctrl and ctrl in set(curves["sample"]):
                cc = curves[curves["sample"] == ctrl]
                ax.plot(cc["bin_fraction"], cc["cum_signal_fraction"], color="black", lw=1.0, ls="--", alpha=0.6, label=f"control {full[ctrl]}" if k == 0 else None)
        ax.plot([1e-4, 1], [1e-4, 1], color="#999999", lw=0.8, ls=":", label="uniform signal")
        ax.set_xscale("log")
        ax.set_xlim(1e-4, 1)
        ax.set_ylim(0, 1.02)
        ax.set_xlabel("fraction of bins, highest signal first (log scale)", fontsize=8)
        ax.set_ylabel("cumulative share of total signal", fontsize=8)
        ax.set_title(f"{t}: IP (solid) vs control (dashed)", fontsize=9)
        ax.legend(fontsize=6, loc="lower right")
    ax2 = fig.add_subplot(gs[1, :])
    xs, ys, cs, labs = [], [], [], []
    for s in ips:
        m = meta[s]
        if m.get("delta") is None or m.get("sip") is None or pd.isna(m["delta"]) or pd.isna(m["sip"]):
            continue
        xs.append(m["delta"]); ys.append(m["sip"]); cs.append(VERDICT_COLOURS.get(m.get("verdict"), "#999999")); labs.append(full[s])
    if xs:
        ax2.scatter(xs, ys, c=cs, s=46, edgecolors="black", linewidths=0.4, zorder=3)
        texts = [ax2.text(x, y, l, fontsize=6.5, zorder=4) for x, y, l in zip(xs, ys, labs)]
        repel_labels(ax2, texts)
    else:
        ax2.text(0.5, 0.5, "no IP sample with a resolvable control and signal profile", ha="center", va="center", transform=ax2.transAxes, fontsize=8, color="#555555")
    ax2.axvline(0, color="black", lw=0.8, ls="--")
    ax2.set_xlabel("Gini(IP) - Gini(control)  (right of 0: more concentrated than control)", fontsize=8)
    ax2.set_ylabel("share of signal in own peak bins", fontsize=8)
    ax2.set_title("IP concentration against control and peak-bin share (point colour = verdict)", fontsize=9)
    handles = [plt.Line2D([], [], marker="o", ls="", color=c, label=v) for v, c in VERDICT_COLOURS.items()]
    ax2.legend(handles=handles, fontsize=7, loc="best", title="verdict")
    fig.suptitle("Signal concentration: IP against its control", fontsize=10)
    fig.tight_layout()
    return save(fig, out / "figures" / "signal_concentration")["web"]
