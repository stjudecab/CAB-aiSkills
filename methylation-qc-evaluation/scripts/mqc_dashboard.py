#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: mqc_dashboard.py
# Description:
# Self-contained interactive HTML QC dashboard.
#########################################################################
"""Interactive HTML dashboard for methylation-qc-evaluation: one self-contained file (no network, no libraries).

Python builds a JSON data object (samples, metrics, rule results, curves, replicate matrix, evidence inventory, rules); the front end
(assets/dashboard_core.js, dashboard_methyl.js and dashboard_core.css, inlined; the sidebar shows assets/logo.svg) renders a sidebar-navigated dashboard with tabs, interactive SVG figures and wide scrollable
tables. It is designed for dozens of samples: tables page and scroll, charts are sortable and filterable, heatmaps scale their cells.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import mqc_assess as assess
import qc_dashboard_core as core
from mqc_common import GROUP_COLOURS, PROTOCOL_LABEL, SKILL_NAME, SKILL_VERSION, STATUS_COLOURS, VERDICT_COLOURS, VERDICT_MEANING, VERDICT_ORDER, is_missing

ASSETS = Path(__file__).resolve().parent.parent / "assets"

METRICS = [  # key, label, unit, category, decimals
    ("raw_reads", "Raw reads", "", "Yield", 0), ("trim_retention_pct", "Kept after trimming", "%", "Yield", 1),
    ("raw_mapping_rate", "Raw mapping rate", "%", "Mapping", 1), ("properly_paired_pct", "Properly paired", "%", "Mapping", 1),
    ("analysis_ready_retention", "Analysis-ready retention", "%", "Mapping", 1), ("duplication_rate", "Duplication rate", "", "Mapping", 3),
    ("chrM_pct", "chrM reads", "%", "Mapping", 2),
    ("sequencing_depth", "Sequencing depth", "X", "Depth & coverage", 1), ("effective_depth", "Effective depth (dedup)", "X", "Depth & coverage", 1),
    ("cpg_mean_cov", "Mean CpG coverage", "reads", "Depth & coverage", 1), ("cpg_median_cov", "Median CpG coverage", "reads", "Depth & coverage", 1),
    ("cpg_ge1_frac", "CpGs at >=1x (of baseline CpGs)", "frac", "Depth & coverage", 3), ("cpg_ge10_frac", "CpGs at >=10x (of baseline CpGs)", "frac", "Depth & coverage", 3),
    ("cpg_ref_count", "Baseline CpG count (= 1)", "CpGs", "Depth & coverage", 0), ("target_frac_of_aligned", "Aligned records on target genome", "frac", "Mapping", 3),
    ("target_mean_cov", "Mean target coverage", "X", "Depth & coverage", 1), ("on_target_read_rate", "Reads on target", "%", "Depth & coverage", 1),
    ("target_cpg_ge10_frac", "Panel CpGs at >=10x", "frac", "Depth & coverage", 3), ("target_cpg_ge30_frac", "Panel CpGs at >=30x", "frac", "Depth & coverage", 3), ("target_on_rate", "On-target bases", "frac", "Depth & coverage", 3),
    ("target_pct_20x", "Target bases >=20x", "frac", "Depth & coverage", 3),
    ("cpg_nuclear_pct", "Global CpG methylation (nuclear)", "%", "Methylation", 1), ("cpg_all_pct", "Global CpG methylation (all)", "%", "Methylation", 1),
    ("meth_low_frac", "CpGs <10% methylated", "frac", "Methylation", 3), ("meth_mid_frac", "CpGs 10-90% methylated", "frac", "Methylation", 3),
    ("meth_high_frac", "CpGs >90% methylated", "frac", "Methylation", 3), ("autosome_range_pp", "Autosome spread", "pp", "Methylation", 1),
    ("replicate_pearson", "Replicate Pearson (worst partner)", "r", "Methylation", 3),
    ("noncpg_pct", "Non-CpG methylation", "%", "Conversion & controls", 2), ("chg_pct", "CHG methylation", "%", "Conversion & controls", 2),
    ("chh_pct", "CHH methylation", "%", "Conversion & controls", 2), ("ctrl_unmeth_kit_max", "Unmethylated kit control", "%", "Conversion & controls", 2),
    ("ctrl_unmeth_generic_max", "Unmethylated generic reference", "%", "Conversion & controls", 2), ("ctrl_meth_min", "Methylated kit control", "%", "Conversion & controls", 1),
    ("ctrl_pct_maxdev", "Graded standard deviation", "pp", "Conversion & controls", 1),
    ("avg_insert_size", "Mean insert size", "bp", "Library", 0), ("median_insert_size", "Median insert size", "bp", "Library", 0),
    ("at_dropout", "AT dropout", "", "Library", 2), ("gc_dropout", "GC dropout", "", "Library", 2),
    ("mbias_max_dev_pp", "Residual M-bias", "pp", "M-bias", 1), ("mbias_trimmed_frac", "M-bias positions trimmed", "frac", "M-bias", 3),
]
INV_MEANING = {"AVAILABLE": "read from the delivered or supplied files", "DERIVED": "derived by this skill from delivered files", "DERIVED_FAILED": "derivation failed",
               "MISSING_RUNNABLE": "missing; the command is shown", "MISSING_NEEDS_INPUT": "missing; needs an input the delivery lacks",
               "NOT_APPLICABLE": "not applicable to this design", "AVAILABLE_NOT_PARSED": "in the delivery, not parsed here"}
LIMITATIONS = [
    "Verdicts are deterministic rules on delivered and derived metrics; a flag is a prompt to look, not a verdict on the experiment.",
    "Protocol, scope, replicate groups and control expectations come from the reviewed sample sheet or manifest and the control table; none was inferred.",
    "Metrics that no input provided are not assessed; a missing core metric (depth, mapping rate, non-CpG conversion) prevents a GOOD verdict.",
    "BAM-level checks (per-read non-conversion), separate CHG/CHH conversion (derived from CHG/CHH bedGraphs when delivered), genomic-context geography, SNP identity and FastQC content appear in the evidence inventory when absent.",
    "Thresholds for TAPS and Illumina 5-base are thinner than for BS-seq and EM-seq: published pass/fail limits are scarce, so many lines are grade B documentation values or grade L lab defaults.",
    "CpG fractions use the baseline named on the sample page and in the dataset findings (reference genome count, panel count, or, as a relative fallback, the CpGs seen in this run).",
]


jf = core.jf
upgma_order = core.upgma_order


DESC = {
 "raw_reads": "Read pairs or reads sequenced for the library, before trimming.",
 "trim_retention_pct": "Share of reads kept after adapter and quality trimming; a large loss points to adapter contamination or over-trimming.",
 "raw_mapping_rate": "Share of reads aligned to the target genome. In spike-in mode controls are excluded from the numerator, so a control-heavy library looks low.",
 "properly_paired_pct": "Share of aligned reads whose mate aligned in the expected orientation and distance.",
 "analysis_ready_retention": "Share of aligned reads left after duplicate removal and quality filters: what the methylation calls are built from.",
 "duplication_rate": "Fraction of aligned reads that are PCR or optical duplicates; high values reduce independent coverage.",
 "chrM_pct": "Share of aligned reads on the mitochondrial genome; large values waste sequencing.",
 "sequencing_depth": "Mean genome coverage from aligned bases (whole-genome libraries).",
 "effective_depth": "Depth after removing duplicates: the independent information in the library.",
 "cpg_mean_cov": "Mean read coverage over the CpGs that were covered at least once.",
 "cpg_median_cov": "Median read coverage over covered CpGs.",
 "cpg_ge1_frac": "Fraction of the baseline CpGs (reference genome or panel) covered by at least one read.",
 "cpg_ge10_frac": "Fraction of the baseline CpGs covered by at least 10 reads, the usual threshold for single-CpG methylation estimates.",
 "cpg_ref_count": "Number of CpGs that counts as 1 in the coverage fractions (reference genome, panel, or CpGs seen in the run).",
 "target_frac_of_aligned": "Share of aligned records that fall on the target genome rather than on spike-in controls.",
 "target_mean_cov": "Mean coverage over the capture targets (Picard HsMetrics).",
 "on_target_read_rate": "Share of reads that map to the capture targets.",
 "target_cpg_ge10_frac": "Fraction of the panel CpGs covered by at least 10 reads.",
 "target_cpg_ge30_frac": "Fraction of the panel CpGs covered by at least 30 reads.",
 "target_on_rate": "Share of aligned bases that fall in the capture territory (Picard PCT_SELECTED_BASES).",
 "target_pct_20x": "Fraction of capture-target bases covered at least 20-fold.",
 "cpg_nuclear_pct": "Global CpG methylation over nuclear chromosomes (percent of reads showing methylation).",
 "cpg_all_pct": "Global CpG methylation including all contigs.",
 "meth_low_frac": "Fraction of CpGs (at least 10 reads) that are less than 10% methylated.",
 "meth_mid_frac": "Fraction of CpGs between 10% and 90% methylated; large values mean heterogeneity or poor conversion.",
 "meth_high_frac": "Fraction of CpGs more than 90% methylated.",
 "autosome_range_pp": "Spread (percentage points) of mean methylation between autosomes; large spread suggests copy-number or technical effects.",
 "replicate_pearson": "Pearson correlation of CpG methylation with the least similar replicate of the same group (CpGs covered in both).",
 "chg_pct": "Methylation at CHG cytosines (from a Bismark report or derived from a CHG bedGraph); near zero after complete conversion except in plants and some neurons.",
 "chh_pct": "Methylation at CHH cytosines; the most sensitive non-conversion readout in mammalian DNA.",
 "noncpg_pct": "Methylation at CHG and CHH cytosines, which are almost always unmodified. Bisulfite / EM-seq: a direct measure of non-conversion. TAPS / 5-base (which convert modified cytosines): a false-positive background, not conversion; conversion needs a CpG-methylated control. CAB standard: at most 3%.",
 "ctrl_unmeth_kit_max": "Methylation of the unmethylated kit control (lambda); should be near 0 if conversion worked.",
 "ctrl_unmeth_generic_max": "Methylation of an unmethylated generic reference (for example E. coli); can include mismapped human reads.",
 "ctrl_meth_min": "Methylation of the CpG-methylated kit control (pUC19); should be near 100% (96-98% expected).",
 "ctrl_pct_maxdev": "Largest deviation from the expected methylation of graded standards.",
 "avg_insert_size": "Mean fragment length of properly paired reads.",
 "median_insert_size": "Median fragment length; bisulfite fragments are shorter than EM-seq, TAPS or 5-base fragments.",
 "at_dropout": "Picard AT dropout: loss of coverage in AT-rich regions (typical for bisulfite libraries).",
 "gc_dropout": "Picard GC dropout: loss of coverage in GC-rich regions.",
 "mbias_max_dev_pp": "Largest deviation (percentage points) of methylation at any retained read position from the read interior; uneven read ends indicate end-repair bias.",
 "mbias_trimmed_frac": "Fraction of read positions excluded from methylation calling because of M-bias."
}

UI = {"catKey": "protocol", "catLabel": "protocol", "cats": None, "lineKeyLabel": "protocol",
      "design": [{"key": "protocol", "label": "Protocol", "desc": "Library chemistry: bs (bisulfite), emseq, taps or 5base."}, {"key": "scope", "label": "Scope", "desc": "wgs (whole genome) or targeted (capture panel)."}, {"key": "role", "label": "Role", "desc": "sample, or a control-only library (spike-in mixture) that is judged on control rules only."}],
      "defaultExplorer": "sequencing_depth", "defaultX": "sequencing_depth", "defaultY": "raw_mapping_rate",
      "pageLabels": {"library": "Library & coverage"},
      "libraryLead": "Compare samples on any metric, with the rule limits drawn in. All charts are interactive: hover for values, click a sample to open its evidence, toggle legend entries, export as SVG or PNG.",
      "scatterCaption": "Any metric against any other, e.g. depth vs mapping, duplication vs depth, non-CpG methylation vs control methylation. Dashed lines = rule limits.",
      "groupCaption": "Bar = share of samples per verdict; chip = replicate concordance (worst within-group Pearson at CpGs with enough coverage in both samples).",
      "replicateLead": "CpG methylation concordance between samples (Pearson correlation at CpGs covered by enough reads in both). ENCODE expects >=0.8 between replicates; cross-group pairs are shown for context but not judged.",
      "replicateEmpty": "CpG tables were not read, so concordance was not derived."}


def build_data(ctx: dict) -> dict:
    """Assemble the JSON data object embedded in the dashboard.

    Args:
        ctx (dict): Evaluation context assembled by mqc.run.

    Returns:
        dict: Data object (samples, rules, pairs, inventory, findings, provenance, files).
    """
    m, v, rules, sheet = ctx["metrics"], ctx["verdicts"], ctx["rules"], ctx["sheet"]
    protocols = sorted(sheet["PROTOCOL"].unique())
    keys = [k for k, *_ in METRICS if k in m.columns]
    samples = []
    for s in m.index:
        st = ctx["cpg_stats"].get(s)
        mb = ctx["mbias"].get(s, {}).get("mbias_curves")
        row = {"id": s, "name": m.loc[s, "NAME"], "group": m.loc[s, "GROUP"], "protocol": m.loc[s, "PROTOCOL"], "lk": m.loc[s, "PROTOCOL"], "scope": m.loc[s, "SCOPE"],
               "included": sheet.loc[s, "INCLUDED"], "role": sheet.loc[s, "ROLE"], "verdict": v.loc[s, "verdict"], "nFail": int(v.loc[s, "n_fail"]), "nWarn": int(v.loc[s, "n_warn"]),
               "metrics": {k: jf(m.loc[s, k]) for k in keys}, "notEval": list(v.loc[s, "not_evaluated"]),
               "results": [{"rule": r["rule"], "title": r["title"], "status": r["status"], "grade": r["grade"], "value": jf(r["value"]), "limit": jf(r["limit"]),
                            "message": r["message"], "remedy": r["remedy"], "core": bool(r["core"]), "missing": bool(r["missing"]), "severity": r["severity"]} for r in v.loc[s, "results"]],
               "issues": [{"rule": r["rule"], "title": r["title"], "status": r["status"], "grade": r["grade"], "message": r["message"], "remedy": r["remedy"]} for r in v.loc[s, "issues"]]}
        row["metrics"]["mbias_bounds_known"] = bool(m.loc[s, "mbias_bounds_known"]) if "mbias_bounds_known" in m.columns else False
        den = ctx["cpg_denom"].get(s)
        if st and den:
            h = np.array(st["cov_hist"], dtype=float)
            h[0] = 0
            sites_ge = h.sum() - (np.cumsum(h) - h)  # sites with coverage >= N
            row["covX"] = list(range(1, 101))
            row["covY"] = [jf(x) for x in (sites_ge[1:101] / den["n"])]
            row["covYcov"] = [jf(x) for x in (sites_ge[1:101] / max(h.sum(), 1))]
            row["cpgBasis"] = den["basis"]
            row["cpgBaselineAbsolute"] = bool(den["absolute"])
            mh = np.array(st["meth_hist"], dtype=float)
            row["methX"] = [2.5 + 5 * i for i in range(20)]
            row["methY"] = [jf(x) for x in mh / max(mh.sum(), 1)]
        if mb and row["role"] == "sample":
            row["mbias"] = {k: {"pos": c["pos"], "pct": c["pct"], "lo": c["lo"], "hi": c["hi"]} for k, c in mb.items()}
        samples.append(row)

    rule_out = []
    for r in rules["rules"]:
        lines = {}
        for p in protocols:
            if p in r["applies"]["protocol"]:
                e = assess.effective_rule(r, p)
                lines[p] = {"warn": jf(e.get("warn")), "fail": jf(e.get("fail")), "low": jf(e.get("warnLow")), "high": jf(e.get("warnHigh")),
                            "grades": e.get("lineGrades", {}), "note": (r.get("protocolOverrides", {}).get(p, {}) or {}).get("note", "")}
        lg = r.get("lineGrades", {})
        rule_out.append({"id": r["id"], "title": r["title"], "scope": r["scope"], "metric": r["metric"], "direction": r["direction"], "core": bool(r.get("core")),
                         "severity": r["severity"], "grade": r["grade"], "source": r["source"], "remedy": r.get("remedy", ""), "applies": r["applies"], "lines": lines, "axis": r.get("axis"), "refs": r.get("refs", []), "message": r.get("message", ""),
                         "lineGradeText": ", ".join(f"{k} {g}" for k, g in lg.items())})

    pairs = ctx["pairs"]
    ids = [s for s in m.index if len(pairs) and (s in set(pairs["a"]) or s in set(pairs["b"]))]
    n = len(ids)
    mat = np.full((n, n), np.nan)
    shared = np.zeros((n, n))
    pair_rows = []
    pos = {s: i for i, s in enumerate(ids)}
    for _, r in pairs.iterrows():
        i, j = pos[r["a"]], pos[r["b"]]
        mat[i, j] = mat[j, i] = r["pearson"]
        shared[i, j] = shared[j, i] = r["shared_sites"]
        pair_rows.append({"a": m.loc[r["a"], "NAME"], "b": m.loc[r["b"], "NAME"], "same": bool(m.loc[r["a"], "GROUP"] == m.loc[r["b"], "GROUP"]),
                          "r": jf(r["pearson"]), "mad": jf(r["mean_abs_diff_pp"]), "shared": int(r["shared_sites"])})
    inv_tests = []
    inv = ctx["inventory"]
    for tid in dict.fromkeys(inv["test"]):
        sub = inv[inv["test"] == tid]
        inv_tests.append({"id": tid, "title": sub["title"].iloc[0], "fill": sub["fill"].iloc[0], "status": dict(zip(sub["sample"], sub["status"]))})

    groups = ctx["groups"].reset_index()
    group_rows = [{"group": g["group"], "n": int(g["n"]), "members": g["members"], "min_pairwise": jf(g["min_pairwise"]), "median_pairwise": jf(g["median_pairwise"]),
                   "verdict": g["verdict"], "note": g["note"], "warn_line": jf(g["warn_line"]), "fail_line": jf(g["fail_line"])} for _, g in groups.iterrows()]
    rel = lambda p: Path(p).as_posix()  # noqa: E731
    files = [{"path": "QC_report.md", "note": "Markdown summary"}, {"path": "summary.json", "note": "machine-readable summary"},
             {"path": "tables/sample_metrics.tsv", "note": "all metrics per sample"}, {"path": "tables/sample_verdicts.tsv", "note": "verdicts"},
             {"path": "tables/rule_results.tsv", "note": "every rule result"}, {"path": "tables/replicate_pairs.tsv", "note": "pairwise concordance"},
             {"path": "tables/evidence_inventory.tsv", "note": "available / derived / missing tests"}, {"path": "tables/controls.tsv", "note": "control results"},
             {"path": "tables/input_sources.tsv", "note": "source file and column of every input metric"},
             {"path": "tables/input_mapping.tsv", "note": "metrics-table column mapping"}, {"path": "logs/mqc.log", "note": "script log (layout, mapping, missing metrics)"}]
    files += [{"path": f["png"], "note": "300-dpi PNG"} for f in ctx["figures"].values() if f] + [{"path": f["pdf"], "note": "vector PDF"} for f in ctx["figures"].values() if f]
    return {"meta": {"title": f"Methylation QC: {ctx['run_name']}", "run": ctx["run_name"], "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                     "version": SKILL_VERSION},
            "verdictOrder": VERDICT_ORDER, "verdictColours": VERDICT_COLOURS, "verdictMeaning": VERDICT_MEANING, "statusColours": STATUS_COLOURS,
            "groupColours": GROUP_COLOURS, "protocols": protocols, "lineKeys": protocols, "valueLabels": {"protocol": PROTOCOL_LABEL, "role": {"sample": "sample", "control_library": "control library"}},
            "ui": UI,
            "metricDefs": [{"key": k, "label": lab, "unit": u, "cat": c, "dec": d, "desc": DESC.get(k, "")} for k, lab, u, c, d in METRICS if k in m.columns],
            "samples": samples, "rules": rule_out, "groups": group_rows,
            "pairs": {"label": "Pearson r", "short": "r", "sharedLabel": "shared CpGs", "ids": ids, "matrix": [[jf(x) for x in r] for r in mat], "shared": shared.astype(int).tolist(), "order": upgma_order(mat) if n else []},
            "pairRows": pair_rows, "inventory": {"tests": inv_tests}, "invMeaning": INV_MEANING,
            "controls": [{k: (jf(val) if not isinstance(val, str) else val) for k, val in {**r, "sample": r["sample"]}.items()} for r in ctx["ctrl_rows"]],
            "findings": ctx["findings"], "grades": rules["evidenceGrades"], "policy": rules["verdictPolicy"], "refs": rules["references"], "limitations": LIMITATIONS,
            "cpgBases": [{"basis": b, "n": len(w)} for b, w in __import__("collections").OrderedDict((d["basis"], [s for s in ctx["cpg_denom"] if ctx["cpg_denom"][s]["basis"] == d["basis"]]) for d in ctx["cpg_denom"].values()).items()],
            "provenance": {k: str(x) for k, x in ctx["provenance"].items()}, "params": {k: ("none" if x is None else str(x)) for k, x in ctx["params"].items()}, "files": files}


def render(ctx: dict, out: Path) -> Path:
    """Write ``<out>/QC_report.html`` with the CAB aiSkills logo in the sidebar.

    Args:
        ctx (dict): Evaluation context.
        out (Path): Output directory.

    Returns:
        Path: Report path.
    """
    data = build_data(ctx)
    data["ui"]["cats"] = data["protocols"]
    return core.render(out, data, ASSETS, "Methylation QC", SKILL_NAME, SKILL_VERSION, "dashboard_methyl.js", logo=ASSETS / "logo.svg",
                       subtitle=", ".join(data["protocols"]) + " &middot; ")
