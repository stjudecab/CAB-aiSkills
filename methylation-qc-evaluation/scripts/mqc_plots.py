#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: mqc_plots.py
# Description:
# Static 300-dpi PNG/PDF QC figures.
#########################################################################
"""Static figures (matplotlib Agg, Okabe-Ito colours): PNG at 300 dpi and PDF are written; the report embeds a web-size PNG."""

from __future__ import annotations

import base64
import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from mqc_common import OKABE_ITO, VERDICT_COLOURS, is_missing, safe  # noqa: E402

plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 100})


def save_figure(fig, out: Path, name: str) -> dict:
    d = out / "figures"
    d.mkdir(parents=True, exist_ok=True)
    fig.savefig(d / f"{name}.png", dpi=300, bbox_inches="tight")
    fig.savefig(d / f"{name}.pdf", bbox_inches="tight")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return {"name": name, "png": f"figures/{name}.png", "pdf": f"figures/{name}.pdf",
            "b64": base64.b64encode(buf.getvalue()).decode()}


def sample_colours(metrics) -> dict:
    return {s: OKABE_ITO[i % len(OKABE_ITO)] for i, s in enumerate(metrics.index)}


def figure_depth_mapping(out, metrics, verdicts, rules):
    fig, ax = plt.subplots(1, 3, figsize=(11, 3.3))
    names = metrics["NAME"].tolist()
    cols = [VERDICT_COLOURS[verdicts.loc[s, "verdict"]] for s in metrics.index]
    x = np.arange(len(names))
    for a, (col, label, line) in zip(ax, (("sequencing_depth", "Depth (X)", 30), ("raw_mapping_rate", "Raw mapping rate (%)", 70),
                                          ("duplication_rate", "Duplication rate", 0.5))):
        a.bar(x, metrics[col].astype(float), color=cols)
        a.axhline(line, ls="--", c="grey", lw=1)
        a.set_xticks(x, names, rotation=40, ha="right")
        a.set_title(label)
    if "effective_depth" in metrics:
        ax[0].scatter(x, metrics["effective_depth"].astype(float), c="k", marker="_", s=300, label="duplicate-adjusted")
        ax[0].legend(frameon=False, fontsize=7)
    fig.suptitle("Library yield (bar colour = verdict; dashed = WARN reference)", y=1.03, fontsize=10)
    fig.tight_layout()
    return save_figure(fig, out, "depth_mapping")


def figure_cpg_coverage(out, stats, metrics):
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.3))
    col = sample_colours(metrics)
    for s, st in stats.items():
        h = np.array(st["cov_hist"], dtype=float)
        h[0] = 0
        ccdf = 1 - (np.cumsum(h) - h) / h.sum()  # fraction of covered CpGs with coverage >= x
        ax[0].plot(np.arange(1, 101), ccdf[1:101], color=col[s], label=metrics.loc[s, "NAME"])
    ax[0].set_xlabel("CpG coverage threshold (reads)")
    ax[0].set_ylabel("Fraction of covered CpGs at >= threshold")
    ax[0].legend(frameon=False, fontsize=7)
    for v in (5, 10, 30):
        ax[0].axvline(v, ls=":", c="grey", lw=0.8)
    for s, st in stats.items():
        h = np.array(st["meth_hist"], dtype=float)
        ax[1].plot(np.linspace(2.5, 97.5, 20), h / max(h.sum(), 1), color=col[s], label=metrics.loc[s, "NAME"])
    ax[1].set_xlabel("CpG methylation (%), sites with >= 10 reads")
    ax[1].set_ylabel("Fraction of sites")
    fig.tight_layout()
    return save_figure(fig, out, "cpg_coverage_methylation")


def figure_mbias(out, mbias, metrics):
    n = len(mbias)
    cols = min(4, n)
    rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(3.4 * cols, 2.6 * rows), squeeze=False, sharey=True)
    pal = {"OT R1": OKABE_ITO[0], "OT R2": OKABE_ITO[1], "OB R1": OKABE_ITO[2], "OB R2": OKABE_ITO[3]}
    for a, (s, mb) in zip(axes.ravel(), mbias.items()):
        a.set_title(metrics.loc[s, "NAME"], fontsize=8)
        for k, c in (mb["mbias_curves"] or {}).items():
            a.plot(c["pos"], [np.nan if v is None else v for v in c["pct"]], lw=0.9, color=pal.get(k, "k"), label=k)
            a.axvspan(0, c["lo"] - 0.5, color="grey", alpha=0.08, lw=0)
            a.axvspan(c["hi"] + 0.5, max(c["pos"]), color="grey", alpha=0.08, lw=0)
        a.set_xlabel("Read position")
    axes[0, 0].set_ylabel("Methylation (%)")
    axes[0, 0].legend(frameon=False, fontsize=6)
    for a in axes.ravel()[n:]:
        a.axis("off")
    fig.suptitle("M-bias (CpG methylation along the read; grey = positions excluded by the trim bounds)", y=1.02, fontsize=9)
    fig.tight_layout()
    return save_figure(fig, out, "mbias")


def figure_controls(out, ctrl_rows, metrics):
    rows = [r for r in ctrl_rows if r["usable"]]
    if not rows:
        return None
    contigs = sorted({r["contig"] for r in rows})
    samples = list(metrics.index)
    fig, ax = plt.subplots(figsize=(max(6, 0.6 * len(contigs) * len(samples) / 2 + 3), 3.6))
    w = 0.8 / len(samples)
    for i, s in enumerate(samples):
        vals = [next((r["observed_pct"] for r in rows if r["sample"] == s and r["contig"] == c), np.nan) for c in contigs]
        ax.bar(np.arange(len(contigs)) + i * w, vals, w, color=OKABE_ITO[i % 8], label=metrics.loc[s, "NAME"])
    ax.set_xticks(np.arange(len(contigs)) + 0.4 - w / 2, contigs, rotation=40, ha="right", fontsize=7)
    ax.set_ylabel("Observed CpG methylation (%)")
    ax.set_title("Controls with coverage >= the pipeline minimum")
    ax.legend(frameon=False, fontsize=7)
    fig.tight_layout()
    return save_figure(fig, out, "controls")


def figure_replicates(out, pairs, metrics):
    names = metrics["NAME"].to_dict()
    ids = list(metrics.index)
    m = np.full((len(ids), len(ids)), np.nan)
    for _, r in pairs.iterrows():
        i, j = ids.index(r["a"]), ids.index(r["b"])
        m[i, j] = m[j, i] = r["pearson"]
    np.fill_diagonal(m, 1.0)
    fig, ax = plt.subplots(figsize=(1.0 + 0.9 * len(ids), 0.6 + 0.8 * len(ids)))
    im = ax.imshow(m, vmin=min(0.6, np.nanmin(m)) if np.isfinite(m).any() else 0.6, vmax=1, cmap="viridis")
    ax.set_xticks(range(len(ids)), [names[i] for i in ids], rotation=45, ha="right", fontsize=7)
    ax.set_yticks(range(len(ids)), [names[i] for i in ids], fontsize=7)
    for i in range(len(ids)):
        for j in range(len(ids)):
            if np.isfinite(m[i, j]):
                ax.text(j, i, f"{m[i, j]:.3f}", ha="center", va="center", fontsize=7, color="w" if m[i, j] < 0.9 else "k")
    fig.colorbar(im, ax=ax, fraction=0.046, label="Pearson (CpGs >= 10x in both)")
    ax.set_title("CpG methylation concordance")
    fig.tight_layout()
    return save_figure(fig, out, "replicate_concordance")
