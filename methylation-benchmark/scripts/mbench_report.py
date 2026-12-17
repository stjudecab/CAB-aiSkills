# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
# Part of the CAB-aiSkills `methylation-benchmark` skill. Released under the
# CreativeCommons BY-NC-SA 4.0 International License.
# File Name: mbench_report.py
"""Report of a methylation benchmark run: interactive HTML dashboard, Markdown summary and summary.json.

Key findings are derived from the tables (numbers taken from the tables, never typed by hand). The HTML dashboard is
drawn by :mod:`mbench_dashboard` in the CAB *-qc-evaluation report style (shared stylesheet, skill logo); it holds
the basic-statistics comparison, every figure with its legend, the pairwise, context, replicate and M-bias tables,
metric definitions and provenance.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

import mbench_dashboard as dash
import mbench_texts as texts
from mbench_common import LOG, all_rows, write_json

BASIC_ROWS = [  # (column, label, format)
    ("raw_reads", "Sequenced reads", "{:,.0f}"), ("reads_after_trimming", "Reads entering alignment", "{:,.0f}"),
    ("mapping_rate_pct", "Mapped, as reported (%)", "{:.2f}"), ("properly_paired_pct", "Properly paired (%)", "{:.2f}"),
    ("duplication_fraction", "Duplication (fraction)", "{:.4f}"), ("chrM_pct", "chrM reads (%)", "{:.3f}"),
    ("insert_size_mean", "Mean insert (bp)", "{:.1f}"), ("error_rate", "Mismatch rate", "{:.4f}"),
    ("delivered_depth", "Delivered depth (x)", "{:.2f}"), ("mean_cpg_depth", "Mean CpG depth (reads)", "{:.2f}"),
    ("frac_cpg_ge1x", "CpGs >= 1x", "{:.4f}"), ("frac_cpg_ge10x", "CpGs >= 10x", "{:.4f}"),
    ("frac_cpg_ge30x", "CpGs >= 30x", "{:.4f}"), ("gini_cpg_depth", "Gini of CpG depth", "{:.4f}"),
    ("delivered_cpg_meth_pct", "Delivered CpG methylation (%)", "{:.2f}"),
    ("cpg_meth_weighted_pct", "CpG methylation, recomputed (%)", "{:.2f}"),
    ("frac_intermediate_0.2_0.8_ge10x", "Intermediate CpGs 0.2-0.8 (>=10x)", "{:.4f}"),
    ("noncpg_meth_pct", "Non-CpG methylation (%), bisulfite/EM-seq conversion proxy", "{:.3f}"), ("chrM_meth_weighted_pct", "chrM CpG methylation (%)", "{:.2f}"),
    ("chrY_to_autosome_depth", "chrY / autosome depth", "{:.3f}"),
]



def key_findings(meta: dict, lib: pd.DataFrame, pw: pd.DataFrame, thr: pd.DataFrame, cctx: pd.DataFrame,
                 rep: pd.DataFrame, cross: dict) -> list[str]:
    """Derive the headline findings from the tables (numbers only, no interpretation beyond thresholds stated).

    Args:
        meta (dict): bench_data meta.
        lib (pd.DataFrame): sample_arm_metrics.
        pw (pd.DataFrame): pairwise_concordance.
        thr (pd.DataFrame): concordance_by_threshold.
        cctx (pd.DataFrame): context_concordance.
        rep (pd.DataFrame): replicate_concordance.
        cross (dict): cross-sample data.

    Returns:
        list[str]: HTML-safe finding sentences.
    """
    out = []
    roles = {r["SAMPLE_KEY"]: r["ROLE"] for r in all_rows(meta)}
    for a, b in meta["pairs"]:
        p = pw[(pw.arm_a == a) & (pw.arm_b == b)]
        ps = p[p.sample_key.map(roles) == "sample"]
        if ps.empty:
            continue
        out.append(f"<b>{a} vs {b}</b>, {len(ps)} biological samples, CpGs &ge;10x in both: Pearson r median "
                   f"{ps['pearson_ge10x'].median():.4f} (range {ps['pearson_ge10x'].min():.4f}-{ps['pearson_ge10x'].max():.4f}); "
                   f"Lin's CCC median {ps['ccc_ge10x'].median():.4f}; mean absolute difference median {ps['mae_ge10x'].median():.4f} "
                   f"beta; mean signed difference ({b} - {a}) median {ps['mean_diff_ge10x'].median():+.4f} beta.")
        out.append(f"CpGs covered &ge;10x: {a} median {lib[(lib.arm == a) & (lib.role == 'sample')]['frac_cpg_ge10x'].median():.3f}, "
                   f"{b} median {lib[(lib.arm == b) & (lib.role == 'sample')]['frac_cpg_ge10x'].median():.3f} of nuclear CpGs; "
                   f"mean CpG depth ratio {b}/{a} median {(ps['mean_depth_b'] / ps['mean_depth_a']).median():.3f}; "
                   f"fraction of nuclear CpGs &ge;10x in only one arm: {a}-only median {(ps['a_only_ge10x'] / (ps[['both_ge10x','a_only_ge10x','b_only_ge10x','neither_ge10x']].sum(axis=1))).median():.4f}, "
                   f"{b}-only median {(ps['b_only_ge10x'] / (ps[['both_ge10x','a_only_ge10x','b_only_ge10x','neither_ge10x']].sum(axis=1))).median():.4f}.")
        out.append(f"CpGs differing beyond binomial sampling noise (|z| &gt; 3.29, &ge;10x): median "
                   f"{100 * ps['frac_discordant_z3.29_ge10x'].median():.3f}% ({b} higher {100 * ps['frac_discordant_z3.29_b_higher'].median():.3f}%, "
                   f"{a} higher {100 * ps['frac_discordant_z3.29_a_higher'].median():.3f}%).")
        ga = lib[(lib.arm == a)].set_index("sample_key")["cpg_meth_weighted_pct"]
        gb = lib[(lib.arm == b)].set_index("sample_key")["cpg_meth_weighted_pct"]
        d = (gb - ga).reindex(ps.sample_key)
        out.append(f"Global CpG methylation (read-weighted: methylated reads / all reads over all CpGs, recomputed identically): {b} - {a} median {d.median():+.2f} percentage points "
                   f"(range {d.min():+.2f} to {d.max():+.2f}).")
        if not cctx.empty:
            c = cctx[(cctx.arm_a == a) & (cctx.arm_b == b) & (cctx.sample_key.map(roles) == "sample")]
            g = c.groupby(["context", "class"])["mean_diff"].median().sort_values()
            if len(g):
                lo, hi = g.index[0], g.index[-1]
                if g.iloc[-1] < 0:
                    rng_txt = f"all classes negative; most negative {lo[0]}:{lo[1]} {g.iloc[0]:+.4f}, least negative {hi[0]}:{hi[1]} {g.iloc[-1]:+.4f}"
                elif g.iloc[0] > 0:
                    rng_txt = f"all classes positive; least positive {lo[0]}:{lo[1]} {g.iloc[0]:+.4f}, most positive {hi[0]}:{hi[1]} {g.iloc[-1]:+.4f}"
                else:
                    rng_txt = f"most negative {lo[0]}:{lo[1]} {g.iloc[0]:+.4f}, most positive {hi[0]}:{hi[1]} {g.iloc[-1]:+.4f}"
                out.append(f"Per-class mean signed difference ({b} - {a}, CpGs &ge;10x in both, median over samples): "
                           f"{rng_txt} beta (class definitions: Methods &gt; Genomic context).")
            m = c.groupby(["context", "class"])["mae"].median().sort_values()
            if len(m):
                out.append(f"Context class with the highest per-CpG disagreement (median MAE, CpGs &ge;10x in both): {m.index[-1][0]}:{m.index[-1][1]} "
                           f"{m.iloc[-1]:.4f}; lowest: {m.index[0][0]}:{m.index[0][1]} {m.iloc[0]:.4f} beta.")
    if not rep.empty:
        g = rep.groupby("arm")["pearson"].median()
        out.append("Replicate reproducibility (median Pearson r of within-group pairs, &ge;10x): "
                   + "; ".join(f"{k} {v:.4f}" for k, v in g.items()) + ".")
    if "pca_var" in cross:
        labels = cross["labels"]
        pcs = np.asarray(cross["pca"])
        arms = [l.split("|")[0] for l in labels]
        keys = [l.split("|")[1] for l in labels]
        # distance between arms of the same library vs nearest other library, in PC1-2 space
        same, other = [], []
        for i in range(len(labels)):
            for j in range(i + 1, len(labels)):
                dd = float(np.linalg.norm(pcs[i, :2] - pcs[j, :2]))
                (same if keys[i] == keys[j] else other).append(dd)
        if same and other:
            out.append(f"Cross-sample PCA ({cross['n_sites']:,} CpGs &ge;10x in all): PC1 {100 * cross['pca_var'][0]:.1f}%, "
                       f"PC2 {100 * cross['pca_var'][1]:.1f}% of variance; median Euclidean distance in PC1-PC2 scores (beta units "
                       f"summed over the {cross['n_sites'] if cross['n_sites'] < 2_000_000 else 2_000_000:,} CpGs used) between the arms of the same "
                       f"library {np.median(same):.3f} vs between different libraries {np.median(other):.3f}. A PC "
                       "taken by one very different sample (for example another tissue) inflates the second number.")
    return out


def write_report(out: Path) -> Path:
    """Write ``report.html``, ``report.md`` and ``summary.json`` in ``out``.

    Args:
        out (Path): Benchmark output directory (with tables/, figures/, data/).

    Returns:
        Path: The HTML report.
    """
    data = json.loads((out / "data" / "bench_data.json").read_text())
    meta = data["meta"]
    t = lambda n: pd.read_csv(out / "tables" / f"{n}.tsv", sep="\t", dtype={"sample_key": str, "sample_1": str, "sample_2": str}) if (out / "tables" / f"{n}.tsv").stat().st_size > 1 else pd.DataFrame()  # noqa: E731
    lib, pw, thr = t("sample_arm_metrics"), t("pairwise_concordance"), t("concordance_by_threshold")
    ctx, cctx, rep, mbs = t("context_metrics"), t("context_concordance"), t("replicate_concordance"), t("mbias_summary")
    figs = json.loads((out / "figures" / "figures.json").read_text()) if (out / "figures" / "figures.json").exists() else []
    findings = key_findings(meta, lib, pw, thr, cctx, rep, data["cross_sample"])
    arms = meta["arms"]

    lib["sample_key"] = lib["sample_key"].astype(str)
    # Arm-level summary (median over biological samples) with the median per-sample difference of the first pair.
    arm_rows = []
    for col, lab, _f in BASIC_ROWS:
        if col not in lib.columns or lib[col].isna().all():
            continue
        r = {"metric": lab, "source": texts.SOURCE_LABEL[texts.METRICS[col][0]] if col in texts.METRICS else ""}
        missing = [a for a in arms if lib[(lib.arm == a) & (lib.role == "sample")][col].isna().all()]
        if missing:
            r["source"] += f"; not reported by {', '.join(missing)}"
        for a in arms:
            r[f"{a} median"] = float(lib[(lib.arm == a) & (lib.role == "sample")][col].median())
        if len(arms) >= 2 and meta["pairs"]:
            a, b = meta["pairs"][0]
            A = lib[(lib.arm == a) & (lib.role == "sample")].set_index("sample_key")[col]
            B = lib[(lib.arm == b) & (lib.role == "sample")].set_index("sample_key")[col]
            dd = (B - A).dropna()
            r[f"median {b} - {a}"] = float(dd.median()) if len(dd) else np.nan
            r[f"{b} > {a} (libraries)"] = f"{int((dd > 0).sum())}/{len(dd)}" if len(dd) else ""
        arm_rows.append(r)
    arm_tab = pd.DataFrame(arm_rows)
    deltas = t("metric_deltas")
    pages = dash.build_pages(out, meta, {"lib": lib, "pw": pw, "thr": thr, "ctx": ctx, "cctx": cctx, "rep": rep, "mbs": mbs,
                                         "deltas": deltas}, findings, arm_tab, figs,
                             basic_cols={c: lab for c, lab, _f in BASIC_ROWS if c in lib.columns and lib[c].notna().any()})
    rep_html = dash.render(out, meta, pages)
    md = [f"# {meta['title']}", "", f"Mode: {meta['mode']}; arms: {', '.join(arms)}; run {meta['run_utc']}.", "", "## Key findings", ""]
    md += [f"- {x.replace('<b>', '**').replace('</b>', '**').replace('&ge;', '>=').replace('&gt;', '>')}" for x in findings]
    md += ["", "## Arm summary", "", arm_tab.to_markdown(index=False, floatfmt=".4g") if not arm_tab.empty else "", "",
           "## Figures", ""] + [f"- `figures/{f['stem']}.png|pdf`: {f['title']}" for f in figs if f["stem"]]
    (out / "report.md").write_text("\n".join(md) + "\n")
    write_json(out / "summary.json", {"findings": findings, "arms": arms, "pairs": meta["pairs"], "mode": meta["mode"],
                                      "figures": figs, "run_utc": meta["run_utc"]})
    LOG.info("report written: %s", rep_html)
    return rep_html
