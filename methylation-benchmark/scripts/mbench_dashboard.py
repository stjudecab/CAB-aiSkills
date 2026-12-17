# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
# Part of the CAB-aiSkills `methylation-benchmark` skill. Released under the
# CreativeCommons BY-NC-SA 4.0 International License.
# File Name: mbench_dashboard.py
"""Self-contained HTML dashboard of a methylation benchmark run, in the CAB *-qc-evaluation report style.

The page frame (navy sidebar with the skill logo, sticky header, cards, tabs, wide tables) uses the shared CAB
stylesheet ``assets/dashboard_core.css`` unchanged (hash in ``assets/core_manifest.json``); the pages are drawn by
``assets/dashboard_bench.js`` from one JSON object built here. Figures are the static 300-dpi PNGs (embedded) with
links to the PDF/PNG files next to the report, so the report stays one file and the figures stay publication-ready.
"""

from __future__ import annotations

import base64
import html
import json
import math
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

import mbench_texts as texts
from mbench_common import all_rows, arm_colours

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SKILL = "methylation-benchmark"

# Figure stem prefix -> page id; figure function name -> stem prefix (for figures that failed and have no stem).
FIG_PAGE = {"F01": "basic", "F02": "coverage", "F03": "coverage", "F04": "concordance", "F05": "concordance",
            "F06": "concordance", "F07": "concordance", "F08": "concordance", "F09": "samples", "F10": "samples",
            "F11": "context", "F12": "context", "F13": "context", "F14": "profiles", "F15": "profiles",
            "F16": "technical", "F17": "technical"}
FIG_FN = {"fig_library": "F01", "fig_library_differences": "F01", "fig_coverage_curves": "F02", "fig_overlap": "F03", "fig_meth_distribution": "F04",
          "fig_density": "F05", "fig_threshold": "F06", "fig_bland_altman": "F07", "fig_discordance": "F08",
          "fig_cross_sample": "F09", "fig_replicates": "F10", "fig_context": "F11", "fig_profiles": "F14",
          "fig_profile_difference": "F14", "fig_chrom": "F16", "fig_mbias": "F17"}
FIG_ORDER = {"concordance": ["F06", "F05", "F07", "F08", "F04"]}

LABELS = {
    "arm": "Arm", "source": "Source", "arm_a": "Arm A", "arm_b": "Arm B", "sample_key": "Sample key", "label": "Sample", "group": "Group", "role": "Role",
    "raw_reads": "Sequenced reads", "reads_after_trimming": "Reads after trimming", "trim_retention_pct": "Trim retention (%)",
    "mapped_reads": "Mapped reads", "mapping_rate_pct": "Mapping rate (%)", "properly_paired_pct": "Properly paired (%)",
    "duplication_fraction": "Duplication (fraction)", "chrM_pct": "chrM reads (%)", "insert_size_mean": "Mean insert (bp)",
    "read_length_mean": "Mean read length", "error_rate": "Mismatch rate", "mapq0_pct": "MAPQ 0 (%)",
    "delivered_depth": "Delivered depth (x)", "delivered_cpg_meth_pct": "Delivered CpG meth. (%)", "noncpg_meth_pct": "Non-CpG meth. (%)",
    "n_ref_cpg_nuclear": "Reference CpGs (nuclear)", "mean_cpg_depth": "Mean CpG depth", "median_cpg_depth": "Median CpG depth",
    "cv_cpg_depth": "CV of CpG depth", "gini_cpg_depth": "Gini of CpG depth", "frac_depth_within_0.5x_2x_mean": "CpGs within 0.5-2x mean",
    "cpg_meth_weighted_pct": "CpG meth., weighted (%)", "cpg_meth_sitemean_pct_ge5x": "CpG meth., site mean >=5x (%)",
    "cpg_meth_median_pct_ge10x": "CpG meth., median >=10x (%)", "frac_low_lt0.2_ge10x": "Low (<0.2) >=10x",
    "frac_intermediate_0.2_0.8_ge10x": "Intermediate (0.2-0.8) >=10x", "frac_high_gt0.8_ge10x": "High (>0.8) >=10x",
    "chrX_to_autosome_depth": "chrX / autosome depth", "chrY_to_autosome_depth": "chrY / autosome depth",
    "chrM_mean_depth": "chrM mean depth", "chrM_meth_weighted_pct": "chrM CpG meth. (%)",
    "projection_off_reference_calls": "Off-reference calls", "projection_other_contig_calls": "Calls on other contigs",
    "frac_cpg_ge1x": ">=1x", "frac_cpg_ge3x": ">=3x", "frac_cpg_ge5x": ">=5x", "frac_cpg_ge10x": ">=10x", "frac_cpg_ge15x": ">=15x",
    "frac_cpg_ge20x": ">=20x", "frac_cpg_ge30x": ">=30x",
    "both_ge1x": "Both >=1x", "a_only_ge1x": "A only >=1x", "b_only_ge1x": "B only >=1x", "neither_ge1x": "Neither >=1x",
    "both_ge10x": "Both >=10x", "a_only_ge10x": "A only >=10x", "b_only_ge10x": "B only >=10x", "neither_ge10x": "Neither >=10x",
    "depth_pearson_log1p": "Depth r (log)", "depth_ratio_b_over_a_median": "Median depth ratio B/A", "mean_depth_a": "Mean depth A",
    "mean_depth_b": "Mean depth B", "identical_calls_frac_ge1x": "Identical calls (>=1x)", "n_ge10x": "CpGs >=10x in both",
    "pearson_ge10x": "Pearson r", "spearman_ge10x": "Spearman rho", "ccc_ge10x": "Lin's CCC", "mae_ge10x": "MAE", "rmse_ge10x": "RMSE",
    "mean_diff_ge10x": "Mean diff. B-A", "frac_absdiff_gt_0.2_ge10x": "|diff| > 0.2", "frac_discordant_z3.29_ge10x": "Discordant (|z|>3.29)",
    "frac_discordant_z3.29_b_higher": "Discordant, B higher", "frac_discordant_z3.29_a_higher": "Discordant, A higher",
    "min_cov": "Min. coverage", "matched": "Depth-matched", "n": "CpGs", "pearson": "Pearson r", "spearman": "Spearman rho", "ccc": "Lin's CCC",
    "mae": "MAE", "rmse": "RMSE", "mean_diff": "Mean diff. B-A", "frac_absdiff_gt_0.2": "|diff| > 0.2", "thin_a": "Thinning A", "thin_b": "Thinning B",
    "frac_ge10x_a": ">=10x A after thinning", "frac_ge10x_b": ">=10x B after thinning", "context": "Context", "class": "Class",
    "n_ref_cpg": "Reference CpGs", "frac_ge10x": "CpGs >=10x", "mean_depth": "Mean depth", "relative_depth": "Relative depth",
    "meth_weighted_pct": "Meth., weighted (%)", "meth_sitemean_pct_ge5x": "Meth., site mean >=5x (%)", "sample_1": "Sample 1", "sample_2": "Sample 2",
    "mbias_max_dev_pp_retained": "Max. M-bias in kept positions (pp)", "bounds": "Inclusion bounds", "metric": "Metric",
    "value_a": "Value A", "value_b": "Value B", "diff_b_minus_a": "B - A", "ratio_b_over_a": "B / A",
}
LIB_GROUPS = [("Library", ["raw_reads", "reads_after_trimming", "trim_retention_pct", "mapped_reads", "mapping_rate_pct", "properly_paired_pct",
                           "duplication_fraction", "chrM_pct", "insert_size_mean", "read_length_mean", "error_rate", "mapq0_pct",
                           "delivered_depth", "delivered_cpg_meth_pct", "noncpg_meth_pct"]),
              ("CpG coverage", ["mean_cpg_depth", "median_cpg_depth", "cv_cpg_depth", "gini_cpg_depth", "frac_depth_within_0.5x_2x_mean",
                                "frac_cpg_ge1x", "frac_cpg_ge3x", "frac_cpg_ge5x", "frac_cpg_ge10x", "frac_cpg_ge15x", "frac_cpg_ge20x", "frac_cpg_ge30x"]),
              ("CpG methylation", ["cpg_meth_weighted_pct", "cpg_meth_sitemean_pct_ge5x", "cpg_meth_median_pct_ge10x", "frac_low_lt0.2_ge10x",
                                   "frac_intermediate_0.2_0.8_ge10x", "frac_high_gt0.8_ge10x"]),
              ("Sex chromosomes and chrM", ["chrX_to_autosome_depth", "chrY_to_autosome_depth", "chrM_mean_depth", "chrM_meth_weighted_pct"]),
              ("Projection", ["projection_off_reference_calls", "projection_other_contig_calls", "n_ref_cpg_nuclear"])]
INT_COLS = {"raw_reads", "reads_after_trimming", "mapped_reads", "n_ref_cpg_nuclear", "projection_off_reference_calls",
            "projection_other_contig_calls", "n_ref_cpg", "n", "n_ge10x", "min_cov"}


def jsonValue(v):
    """JSON-safe value (NaN/inf -> None, numpy -> Python)."""
    if v is None:
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return None if (math.isnan(v) or math.isinf(v)) else float(v)
    return str(v)


def table_block(df: pd.DataFrame, title: str, cap: str, csv: str, sticky: int = 1, groups: dict | None = None,
                page_size: int = 25) -> dict:
    """A table block for the front end: column definitions with labels, number formats and optional column groups.

    Args:
        df (pd.DataFrame): Table.
        title (str): Card title.
        cap (str): Card caption (HTML).
        csv (str): CSV export file stem.
        sticky (int): Number of leading columns kept visible while scrolling.
        groups (dict | None): Column -> group label.
        page_size (int): Rows per page.

    Returns:
        dict: Block.
    """
    groups = groups or {}
    cols = []
    for i, c in enumerate(df.columns):
        num = pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
        d = None
        if num:
            d = 0 if (c in INT_COLS or c.startswith(("both_", "a_only_", "b_only_", "neither_"))) else None
        cols.append({"key": f"c{i}", "label": LABELS.get(c, c), "num": bool(num), "d": d, "group": groups.get(c),
                     "sticky": i < sticky})
    rows = [{f"c{i}": jsonValue(v) for i, v in enumerate(r)} for r in df.itertuples(index=False)]
    return {"type": "table", "title": title, "cap": cap, "columns": cols, "rows": rows, "csv": csv, "pageSize": page_size}


def inline_svg(path: Path, label: str) -> str:
    """Inline the SVG logo like the shared core does: no prolog/comments, fluid size, no scripts or handlers."""
    svg = path.read_text(encoding="utf-8")
    if re.search(r"<script|\son[a-z]+\s*=|javascript:", svg, re.I):
        raise ValueError(f"{path}: SVG logo must not contain scripts or event handlers")
    svg = re.sub(r"<\?xml[^>]*\?>", "", svg)
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.S)
    svg = re.sub(r"font-family:\s*'Helvetica Neue'(?!,)", "font-family:'Helvetica Neue',Helvetica,Arial,sans-serif", svg)
    tag = re.search(r"<svg\b[^>]*>", svg, re.S).group(0)
    new = re.sub(r"\s(width|height)=\"[^\"]*\"", "", tag).replace("<svg", f'<svg class="logo" role="img" aria-label="{label}"', 1)
    return svg.replace(tag, new, 1).strip()


def figure_blocks(out: Path, figs: list[dict]) -> dict[str, list[dict]]:
    """Figure blocks grouped by page id (failed figures included as failure notes)."""
    by_page: dict[str, list[tuple[str, dict]]] = {}
    for f in figs:
        if f.get("stem"):
            pre = f["stem"].split("_")[0]
            pre_key = pre if pre in FIG_PAGE else pre[:3]
            png = out / "figures" / f"{f['stem']}.png"
            blk = {"type": "figure", "stem": f["stem"], "title": f["title"], "caption": f["caption"],
                   "png": base64.b64encode(png.read_bytes()).decode() if png.exists() else "", "failed": not png.exists()}
        else:
            pre_key = FIG_FN.get(f.get("title", ""), "F99")
            blk = {"type": "figure", "stem": f.get("title", ""), "title": f.get("title", ""), "caption": f.get("caption", ""), "failed": True}
        page = FIG_PAGE.get(pre_key[:3], "technical")
        by_page.setdefault(page, []).append((pre, blk) if f.get("stem") else (pre_key, blk))
    out_pages = {}
    for page, items in by_page.items():
        order = FIG_ORDER.get(page)
        if order:
            items.sort(key=lambda t: (order.index(t[0][:3]) if t[0][:3] in order else 99, t[0]))
        else:
            items.sort(key=lambda t: t[0])
        out_pages[page] = [b for _, b in items]
    return out_pages


def attach_explanations(pages: list[dict], ctx: dict, glossaries: dict[str, str]) -> None:
    """Attach the collapsed "how it is calculated and how to read it" panels (mbench_texts) to figures and tables.

    Args:
        pages (list[dict]): Dashboard pages (changed in place).
        ctx (dict): Template placeholders of the run.
        glossaries (dict[str, str]): Table CSV stem -> metric-definition HTML for tables that list metrics.

    Returns:
        None.
    """
    def walk(blocks):
        for b in blocks:
            if b.get("type") == "figure" and not b.get("failed"):
                b["explain"] = texts.figure_explain(b["stem"], ctx)
            elif b.get("type") == "table" and b.get("csv"):
                b["explain"] = texts.table_explain(b["csv"], ctx, glossaries.get(b["csv"], ""))
            for t in b.get("tabs", []):
                walk(t["blocks"])
    for p in pages:
        walk(p["blocks"])


def build_pages(out: Path, meta: dict, tabs: dict[str, pd.DataFrame], findings: list[str], arm_tab: pd.DataFrame,
                figs: list[dict], basic_cols: dict[str, str] | None = None) -> list[dict]:
    """All dashboard pages."""
    lib, pw, thr, ctx, cctx, rep, mbs, deltas = (tabs[k] for k in ("lib", "pw", "thr", "ctx", "cctx", "rep", "mbs", "deltas"))
    arms, pairs = meta["arms"], meta["pairs"]
    cols = arm_colours(arms)
    rows = meta["design_rows"]
    role = {r["SAMPLE_KEY"]: r["ROLE"] for r in rows}
    labels = {r["SAMPLE_KEY"]: r["LABEL"] for r in rows}
    groups = {r["SAMPLE_KEY"]: r["GROUP"] for r in rows}
    bio = [k for k in dict.fromkeys(r["SAMPLE_KEY"] for r in rows) if role.get(k) == "sample"]
    fb = figure_blocks(out, figs)
    n_na = sum(1 for f in figs if not f.get("stem") and str(f.get("caption", "")).startswith("NOT APPLICABLE"))
    n_fail = sum(1 for f in figs if not f.get("stem")) - n_na
    pipeline = meta["mode"] == "pipeline"

    def add_label(df: pd.DataFrame, key: str = "sample_key", pos: int = 0) -> pd.DataFrame:
        if df.empty or key not in df.columns:
            return df
        d = df.copy()
        d[key] = d[key].astype(str)
        if "label" not in d.columns:
            d.insert(pos, "label", d[key].map(labels).fillna(d[key]))
        if "group" not in d.columns:
            d.insert(pos + 1, "group", d[key].map(groups).fillna(""))
        return d

    # ---------------- overview
    tiles = [{"label": "Scenario", "value": meta["mode"], "sub": "same reads, different processing" if pipeline else "same samples, different libraries"},
             {"label": "Arms", "value": str(len(arms)), "sub": ", ".join(arms)},
             {"label": "Biological samples", "value": str(len(bio)), "sub": f"{len({r['SAMPLE_KEY'] for r in rows}) - len(bio)} control libraries"},
             {"label": "Nuclear reference CpGs", "value": f"{(meta.get('n_cpg_nuclear') or meta['reference_manifest']['n_cpg']) / 1e6:.1f} M",
              "sub": f"{meta['reference_manifest']['genome']}, chr1-22 + chrX, strands merged"}]
    if not pw.empty:
        ps = pw[pw.sample_key.astype(str).isin(bio)]
        if len(ps):
            tiles += [{"label": "Median Pearson r", "value": f"{ps['pearson_ge10x'].median():.4f}", "sub": "CpGs >=10x in both", "color": "#0072B2"},
                      {"label": "Median Lin's CCC", "value": f"{ps['ccc_ge10x'].median():.4f}", "sub": "agreement with identity line", "color": "#0072B2"},
                      {"label": "Median MAE", "value": f"{ps['mae_ge10x'].median():.4f}", "sub": "beta units", "color": "#009E73"},
                      {"label": "Median mean diff.", "value": f"{ps['mean_diff_ge10x'].median():+.4f}", "sub": f"{pairs[0][1]} - {pairs[0][0]} (beta)" if pairs else "", "color": "#D55E00"}]
    tiles.append({"label": "Figures", "value": f"{len(figs) - n_fail - n_na}/{len(figs) - n_na}",
                  "sub": "rendered" + (f", {n_fail} FAILED" if n_fail else "") + (f", {n_na} not applicable" if n_na else ""),
                  "color": "#D55E00" if n_fail else "#009E73"})
    scen = ("<b>Pipeline comparison.</b> The arms processed the same sequencing reads, so every difference comes from processing "
            "(trimming, alignment, filtering, calling). Per-library agreement, Bland-Altman bias, discordant CpGs and the difference "
            "profiles carry the message." if pipeline else
            "<b>Protocol comparison.</b> The arms are different libraries of the same biological samples, so differences mix chemistry, "
            "library noise and depth. Compare arm-vs-arm agreement with within-arm replicate agreement"
            + (" and use the depth-matched concordance." if meta.get("depth_match") else "; rerun with --depthMatch when depths differ."))
    overview = [{"type": "tiles", "items": tiles}, {"type": "callout", "title": "scenario", "html": scen},
                {"type": "findings", "title": "Key findings", "cap": "Computed from the tables of this run; medians are over biological samples (control libraries excluded).", "items": findings},
                {"type": "callout", "style": "warn", "title": "agreement is not accuracy",
                 "html": "Without an external truth (controls of known methylation, a reference methylome or orthogonal data) this report "
                         "measures consistency, coverage and bias between the arms. It does not say which arm is correct."}]
    if n_fail:
        overview.append({"type": "callout", "style": "bad", "title": "failed figures",
                         "html": "; ".join(html.escape(f"{f['title']}: {f['caption']}") for f in figs if not f.get("stem"))})
    overview.append({"type": "kv", "title": "Run", "items": [
        ["Arms", " ".join(f'<span class="armchip" style="background:{cols[a]}">{html.escape(a)}</span>' for a in arms)],
        ["Pairs (B - A)", html.escape("; ".join(f"{b} - {a}" for a, b in pairs))],
        ["Reference", html.escape(f"{meta['reference_manifest']['genome']}, {meta['reference_manifest']['n_cpg']:,} CpGs in the index (all chromosomes); "
                         f"statistics on the {meta.get('n_cpg_nuclear', 0):,} CpGs of chr1-22 + chrX")],
        ["Site-level coverage (minCov)", str(meta["min_cov"])], ["Depth matching", "yes" if meta.get("depth_match") else "no"],
        ["Run (UTC)", html.escape(meta["run_utc"])], ["mbench", html.escape(meta["version"])]]})

    # ---------------- basic statistics
    lib2 = add_label(lib)
    if not lib2.empty:
        lead = ["label", "group", "role", "arm"]
        metric_cols = [c for _, cs in LIB_GROUPS for c in cs if c in lib2.columns and lib2[c].notna().any()]
        lib2 = lib2[lead + metric_cols].assign(_ctl=lambda x: x["role"] != "sample").sort_values(["_ctl", "group", "label", "arm"]).drop(columns="_ctl")
        gmap = {c: g for g, cs in LIB_GROUPS for c in cs}
    dl = add_label(deltas, pos=3) if not deltas.empty else deltas
    if not dl.empty:
        dl = dl.drop(columns=["sample_key"])
        dl["metric"] = dl["metric"].map(lambda m: LABELS.get(m, m))
    basic_tabs = [{"id": "arm", "label": "Arm summary", "blocks": [table_block(arm_tab, "Arm summary", "Median over biological samples (control libraries excluded). <b>Median B - A</b> is the median of the per-library differences "
        "(shown per library in F01b); the last column counts the libraries in which B is higher. Open the panel below for how each metric is calculated.", "arm_summary", sticky=1, page_size=50)]}]
    if not lib2.empty:
        basic_tabs.append({"id": "per", "label": "Per sample and arm", "blocks": [table_block(lib2, "Per sample and arm",
            "Library metrics are the pipelines' own outputs mapped to common names (definitions can differ between pipelines). "
            "CpG metrics are recomputed identically from the projected counts on the nuclear CpG universe.", "sample_arm_metrics", sticky=2,
            groups={**{c: g for c, g in gmap.items()}, **{c: "Design" for c in lead}}, page_size=50)]})
    if not dl.empty:
        basic_tabs.append({"id": "delta", "label": "Differences per sample", "blocks": [table_block(dl, "Metric differences per sample",
            "Every metric of every sample for each arm pair: value in A, value in B, difference and ratio.", "metric_deltas", sticky=4, page_size=50)]})
    basic = [{"type": "tabs", "tabs": basic_tabs}] + fb.get("basic", [])

    # ---------------- coverage
    cov_cols = ["arm_a", "arm_b", "sample_key", "mean_depth_a", "mean_depth_b", "depth_ratio_b_over_a_median", "depth_pearson_log1p",
                "both_ge1x", "a_only_ge1x", "b_only_ge1x", "neither_ge1x", "both_ge10x", "a_only_ge10x", "b_only_ge10x", "neither_ge10x",
                "identical_calls_frac_ge1x"]
    cov = add_label(pw[[c for c in cov_cols if c in pw.columns]], pos=2) if not pw.empty else pw
    if not cov.empty:
        cov = cov.drop(columns=["sample_key"])
    coverage = fb.get("coverage", []) + ([table_block(cov, "Coverage agreement per library", "CpG counts covered by both arms or by one arm only (nuclear universe), "
                                                      "depth correlation (log scale) and the fraction of CpGs with identical counts in both arms.", "coverage_agreement", sticky=3)] if not cov.empty else [])

    # ---------------- concordance
    conc_cols = ["arm_a", "arm_b", "sample_key", "n_ge10x", "pearson_ge10x", "spearman_ge10x", "ccc_ge10x", "mae_ge10x", "rmse_ge10x",
                 "mean_diff_ge10x", "frac_absdiff_gt_0.2_ge10x", "frac_discordant_z3.29_ge10x", "frac_discordant_z3.29_b_higher", "frac_discordant_z3.29_a_higher"]
    conc = add_label(pw[[c for c in conc_cols if c in pw.columns]], pos=2) if not pw.empty else pw
    if not conc.empty:
        conc = conc.drop(columns=["sample_key"])
    th = add_label(thr, pos=2) if not thr.empty else thr
    if not th.empty:
        th = th.drop(columns=["sample_key"])
    concordance = fb.get("concordance", [])
    if not conc.empty:
        concordance.append(table_block(conc, "Site-level concordance per library (CpGs >=10x in both arms)",
                                       "Beta units. Lin's CCC tests agreement with the identity line; Pearson r only tests linear association. "
                                       "Discordant CpGs differ beyond binomial sampling noise (two-proportion z, |z| > 3.29).", "pairwise_concordance", sticky=3))
    if not th.empty:
        concordance.append(table_block(th, "Concordance by coverage threshold", "Statistics at CpGs with at least the given coverage in both arms"
                                       + ("; depth-matched rows after binomial thinning of the deeper arm." if meta.get("depth_match") else "."),
                                       "concordance_by_threshold", sticky=3, page_size=50))

    # ---------------- context
    context = list(fb.get("context", []))
    if not ctx.empty:
        mcol = [c for c in ctx.columns if c.startswith("meth_sitemean")][0]
        s = ctx[ctx.sample_key.astype(str).isin(bio)]
        cs = s.groupby(["context", "class", "arm"], sort=False).agg(n_ref_cpg=("n_ref_cpg", "first"), frac_ge10x=("frac_ge10x", "median"),
                                                                     relative_depth=("relative_depth", "median"), meth=(mcol, "median")).reset_index()
        wide = cs.pivot_table(index=["context", "class", "n_ref_cpg"], columns="arm", values=["meth", "relative_depth", "frac_ge10x"], sort=False)
        wide.columns = [f"{v}|{a}" for v, a in wide.columns]
        wide = wide.reset_index()
        gmap = {}
        names = {"meth": "methylation (%)", "relative_depth": "relative depth", "frac_ge10x": "CpGs >=10x"}
        ren = {}
        for c in wide.columns:
            if "|" in c:
                v, a = c.split("|")
                ren[c] = f"{a}: {names[v]}"
                gmap[ren[c]] = names[v].capitalize()
        wide = wide.rename(columns=ren)
        order = ["context", "class", "n_ref_cpg"] + [f"{a}: {names[v]}" for v in ("meth", "relative_depth", "frac_ge10x") for a in arms if f"{a}: {names[v]}" in wide.columns]
        if len(pairs):
            a, b = pairs[0]
            if f"{a}: methylation (%)" in wide and f"{b}: methylation (%)" in wide:
                wide[f"{b} - {a}: methylation (pp)"] = wide[f"{b}: methylation (%)"] - wide[f"{a}: methylation (%)"]
                gmap[f"{b} - {a}: methylation (pp)"] = "Methylation (%)"
                order.insert(3 + len(arms), f"{b} - {a}: methylation (pp)")
        context.append(table_block(wide[order], "Methylation, coverage and depth by genomic context",
                                   "Median over biological samples. Classes are exclusive within a context family (gene structure by priority; "
                                   "island > shore > shelf > open sea); families are not combined. Relative depth = class mean depth / genome mean depth.",
                                   "context_summary", sticky=2, groups=gmap, page_size=50))
    if not cctx.empty:
        cc = cctx[cctx.sample_key.astype(str).isin(bio)]
        agg = cc.groupby(["arm_a", "arm_b", "context", "class"], sort=False)[["n", "pearson", "ccc", "mae", "mean_diff", "frac_absdiff_gt_0.2"]].median().reset_index()
        context.append(table_block(agg, "Arm agreement by genomic context", "Median over biological samples of per-context agreement at CpGs >= 10 reads in both arms (beta units).",
                                   "context_concordance", sticky=4, page_size=50))

    # ---------------- samples & replicates
    samples = list(fb.get("samples", []))
    if not rep.empty:
        r2 = rep.copy()
        for k in ("sample_1", "sample_2"):
            r2[k] = r2[k].astype(str).map(labels).fillna(r2[k])
        samples.append(table_block(r2, "Replicate concordance within each arm", "Pairs of biological replicates of the same group, CpGs >=10x in both (beta units). "
                                   "An arm that adds noise lowers replicate agreement even when arm-vs-arm agreement is high.", "replicate_concordance", sticky=3))

    # ---------------- technical
    technical = list(fb.get("technical", []))
    if not mbs.empty:
        m2 = add_label(mbs, pos=1).drop(columns=["sample_key"])
        technical.append(table_block(m2, "M-bias in the read positions each pipeline kept", "Largest deviation (percentage points) of per-position CpG methylation "
                                     "from the read-interior median, inside the inclusion bounds (positions with > 1000 calls). Bounds are MethylDackel-style "
                                     "first/last kept position per read (0 = no limit).", "mbias_summary", sticky=2))

    # ---------------- methods & provenance
    ctx = texts.context(meta)
    defs = meta["reference_manifest"].get("definitions", {})
    extra = [("Annotation definitions recorded with the reference index",
              "<ul>" + "".join(f"<li><b>{html.escape(k)}</b>: {html.escape(str(v))}</li>" for k, v in defs.items()) + "</ul>")] if defs else []
    methods_blocks = texts.methods_blocks(ctx, extra)
    prov_inputs = pd.DataFrame([{"input": k, **{kk: vv for kk, vv in v.items() if not isinstance(vv, (dict, list))}}
                                for k, v in meta["reference_manifest"].get("inputs", {}).items()])
    design = pd.DataFrame(rows)
    files = pd.DataFrame([{"file": str(p.relative_to(out)), "bytes": p.stat().st_size} for p in sorted((out / "tables").glob("*.tsv"))]
                         + [{"file": "data/bench_data.json", "bytes": (out / "data" / "bench_data.json").stat().st_size}])
    provenance = [{"type": "kv", "title": "Run", "items": [["Design", f"<code>{html.escape(meta['design'])}</code>"],
                                                          ["Work directory", f"<code>{html.escape(meta['work_dir'])}</code>"],
                                                          ["Reference directory", f"<code>{html.escape(meta['ref_dir'])}</code>"],
                                                          ["Output directory", f"<code>{html.escape(str(out.resolve()))}</code>"],
                                                          ["Run (UTC)", html.escape(meta["run_utc"])], ["mbench", html.escape(meta["version"])]]},
                  table_block(design, "Design sheet", "One row per sample x arm, as read.", "design", sticky=2, page_size=50)]
    if not prov_inputs.empty:
        provenance.append(table_block(prov_inputs, "Reference annotation inputs", "Files used to build the CpG index and context annotation, with checksums.", "reference_inputs", sticky=1))
    provenance.append(table_block(files, "Tables and data files next to this report", "Figures are in figures/ as 300-dpi PNG and vector PDF.", "files", sticky=1))

    glossaries = {"arm_summary": texts.metric_glossary(list(basic_cols or {}), basic_cols or {}),
                  "sample_arm_metrics": texts.metric_glossary([c for _, cs in LIB_GROUPS for c in cs if c in lib.columns], LABELS)}
    P = lambda pid, group, label, ico, lead, blocks: {"id": pid, "group": group, "label": label, "ico": ico, "lead": lead, "blocks": blocks}  # noqa: E731
    pages = [
        P("overview", "Summary", "Overview", "▦", "What was compared, how closely the arms agree and where they differ.", overview),
        P("basic", "Comparison", "Basic statistics", "☰", "Library and CpG-level metrics per arm, per sample and as differences.", basic),
        P("coverage", "Comparison", "Coverage", "▓", "How much of the CpG universe each arm covers, how evenly, and which CpGs only one arm covers.", coverage),
        P("concordance", "Comparison", "Concordance & bias", "≈", "Site-level agreement of methylation between arms, by coverage, level and direction.", concordance),
        P("context", "Genomic context", "Genomic context", "◫", "Methylation, coverage and agreement in CpG islands and their neighbourhood, gene structure, repeats, regulatory elements and CpG density.", context),
        P("profiles", "Genomic context", "Profiles", "∿", "Average methylation and depth around TSS, CpG islands, CTCF sites and along gene bodies.", fb.get("profiles", [])),
        P("samples", "Samples", "Samples & replicates", "◎", "Whether arms separate more than biological samples, and replicate reproducibility within each arm.", samples),
        P("technical", "Samples", "Chromosomes & M-bias", "≡", "Per-chromosome differences and read-position bias with each pipeline's trimming.", technical),
        P("methods", "Reference", "Methods & definitions", "§", "How every number in this report is defined. Each figure and table also has a collapsed panel with its own explanation.", methods_blocks),
        P("provenance", "Reference", "Provenance & files", "ⓘ", "Inputs, design, annotation checksums and the files written by this run.", provenance),
    ]
    attach_explanations(pages, ctx, glossaries)
    return pages


def render(out: Path, meta: dict, pages: list[dict], filename: str = "report.html") -> Path:
    """Write the self-contained dashboard (shared CSS + bench CSS/JS + inlined logo + data)."""
    css = (ASSETS / "dashboard_core.css").read_text(encoding="utf-8") + "\n" + (ASSETS / "dashboard_bench.css").read_text(encoding="utf-8")
    js = (ASSETS / "dashboard_bench.js").read_text(encoding="utf-8")
    core = json.loads((ASSETS / "core_manifest.json").read_text())
    arms = meta["arms"]
    cols = arm_colours(arms)
    data = {"meta": {"title": meta["title"], "mode": meta["mode"], "run": meta["run_utc"]}, "pages": pages}
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    title = html.escape(meta["title"])
    n_bio = len({r["SAMPLE_KEY"] for r in meta["design_rows"] if r["ROLE"] == "sample"})
    chips = " ".join(f'<span class="chip" style="background:{cols[a]}">{html.escape(a)}</span>' for a in arms)
    logo = ASSETS / "logo.svg"
    brand = inline_svg(logo, "Methylation benchmark") if logo.is_file() else "<b>Methylation benchmark</b>"
    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>{css}</style></head>
<body><div class="app"><aside class="side"><div class="brand">{brand}<span>{html.escape(meta['run_utc'])}</span></div><nav id="nav"></nav>
<div class="sidefoot">{SKILL} (mbench {html.escape(meta['version'])})<br>{generated}<br>Dashboard style core {core['core_version']}. Deterministic computation, no external service.</div></aside>
<div class="mainwrap"><header class="top"><button class="hamb" id="hamb" aria-label="menu">&#9776;</button><div><h1>{title}</h1><div class="sub">{n_bio} biological samples &middot; {html.escape(meta['mode'])} mode &middot; {chips}</div></div><div class="spacer"></div><button class="btn" id="btn-print">Print / save PDF</button></header>
<main class="page" id="page"><noscript>This report needs JavaScript. The same results are in report.md and the tables next to this report.</noscript></main></div></div>
<script>window.BENCHDATA={blob};</script><script>{js}</script></body></html>"""
    path = out / filename
    path.write_text(page, encoding="utf-8")
    return path
