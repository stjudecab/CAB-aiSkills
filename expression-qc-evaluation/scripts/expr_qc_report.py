#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: expr_qc_report.py
# Description:
# Markdown, tables and summary.json of expression-qc-evaluation.
#########################################################################
"""Markdown, tables and summary.json of expression-qc-evaluation; the HTML dashboard comes from expr_qc_dashboard."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import expr_qc_dashboard
import expr_qc_interactive as ix
from expr_qc_common import SKILL_VERSION, VERDICT_ORDER, is_missing


def actions_for(row: pd.Series) -> list[str]:
    """Distinct remedies of the flagged rules of one sample."""
    out = []
    for r in row["issues"]:
        if r["remedy"] and r["remedy"] not in out:
            out.append(r["remedy"])
    return out


def build(ctx: dict) -> dict:
    """Write QC_report.html, QC_report.md, the tables and summary.json; return the summary dictionary."""
    out: Path = ctx["out"]
    metrics, verdicts, groups = ctx["metrics"], ctx["verdicts"], ctx["groups"]
    findings = ctx["findings"]
    knock = ctx.get("knock")
    counts = verdicts["verdict"].value_counts().to_dict()
    flagged = [s for s in verdicts.index if verdicts.loc[s, "verdict"] in ("POOR", "CAUTION")]
    flagged.sort(key=lambda s: (VERDICT_ORDER.index(verdicts.loc[s, "verdict"]), s))
    warned = [s for s in verdicts.index if verdicts.loc[s, "verdict"] == "ACCEPTABLE" and verdicts.loc[s, "issues"]]
    inconclusive = [s for s in verdicts.index if verdicts.loc[s, "verdict"] == "INCONCLUSIVE"]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    expr_qc_dashboard.render(ctx, out)

    md = ["# Bulk RNA-seq QC evaluation", "", f"{ctx['run_name']}: {len(metrics)} samples in {len(groups)} replicate groups.", "",
          "Verdicts are produced by fixed documented rules; they are a decision aid, not proof.", "", "## Verdict counts", ""]
    md += [f"- {v}: {counts.get(v, 0)}" for v in VERDICT_ORDER]
    md += ["", "## Samples that need attention", ""]
    for s in flagged:
        md.append(f"- **{metrics.loc[s, 'name']}** ({verdicts.loc[s, 'verdict']}): " + " ".join(i["message"] for i in verdicts.loc[s, "issues"][:3])
                  + f" Decision aid: {'; '.join(actions_for(verdicts.loc[s])[:3]) or 'review flagged rules'}")
    if not flagged:
        md.append("- none")
    md += ["", "## Dataset-level findings", ""] + ([f"- {f['scope']}: {f['message']}" for f in findings] or ["- none"])
    md += ["", "## Replicate groups", ""]
    for g, r in groups.iterrows():
        md.append(f"- {g} (n={int(r['n'])}): {r['verdict']}" + ("" if is_missing(r["median_pairwise"]) else f", median pair Spearman {r['median_pairwise']:.3f}, lowest {r['min_pairwise']:.3f}")
                  + (f". {r['note']}" if r["note"] else ""))
    if knock is not None and len(knock):
        md += ["", "## Knockdown check", ""] + [f"- {k.target} ({k.treatment}): log2FC {k.log2fc:.2f}, {k.status}" if not is_missing(k.log2fc)
                                                else f"- {k.target} ({k.treatment}): {k.status} ({k.note})" for k in knock.itertuples()]
    md += ["", "Open `QC_report.html` for the interactive figures, tables and methods."]
    (out / "QC_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    tdir = out / "tables"
    tdir.mkdir(exist_ok=True)
    vt = verdicts[["verdict", "n_fail", "n_warn", "core_missing"]].copy()
    vt.insert(0, "name", metrics["name"])
    vt.insert(1, "group", metrics["group"])
    vt["issues"] = ["; ".join(f"{i['rule']}:{i['status']}" for i in verdicts.loc[s, "issues"]) for s in verdicts.index]
    vt["not_evaluated"] = ["; ".join(verdicts.loc[s, "not_evaluated"]) for s in verdicts.index]
    vt.to_csv(tdir / "sample_verdicts.tsv", sep="\t")
    ctx["long_results"].to_csv(tdir / "rule_results.tsv", sep="\t", index=False, na_rep="NA")
    metrics.to_csv(tdir / "qc_metrics_per_sample.tsv", sep="\t", float_format="%.5g", na_rep="NA")
    groups.to_csv(tdir / "replicate_groups.tsv", sep="\t", float_format="%.4f", na_rep="NA")
    ctx["cor"].round(4).to_csv(tdir / "sample_correlation_spearman.tsv", sep="\t")
    scores = ctx["scores"].copy()
    scores.to_csv(tdir / "pca_scores.tsv", sep="\t", float_format="%.4f")
    pd.DataFrame({"PC": ["PC1", "PC2", "PC3"], "pct_variance": ctx["pct"]}).to_csv(tdir / "pca_variance.tsv", sep="\t", index=False, float_format="%.3f")
    if knock is not None and len(knock):
        knock.to_csv(tdir / "knockdown_check.tsv", sep="\t", index=False, na_rep="NA", float_format="%.4f")
    if ctx.get("inventory_table") is not None:
        ctx["inventory_table"].to_csv(tdir / "input_inventory.tsv", sep="\t", index=False)
    data = ctx.get("inputs")
    input_info = {"layout": data.layout, "matrix_type": data.matrix_type, "notes": data.notes,
                  "metric_sources": data.metric_sources, "cab_criteria": data.cab_criteria} if data is not None else {}
    summary = {"skill_version": SKILL_VERSION, "generated_utc": now, "n_samples": len(metrics), "verdict_counts": counts,
               "inputs": input_info,
               "needs_attention": [{"sample": metrics.loc[s, "name"], "id": s, "verdict": verdicts.loc[s, "verdict"],
                                    "issues": [i["message"] for i in verdicts.loc[s, "issues"][:4]], "actions": actions_for(verdicts.loc[s])[:3]}
                                   for s in flagged],
               "inconclusive": [metrics.loc[s, "name"] for s in inconclusive], "dataset_findings": findings,
               "replicate_groups": [{"group": g, "n": int(r["n"]), "verdict": r["verdict"], "median_spearman": None if is_missing(r["median_pairwise"]) else r["median_pairwise"],
                                     "outliers": r["outliers"]} for g, r in groups.iterrows()],
               "parameters": ctx["params"], "files": {"html": str(out / "QC_report.html"), "markdown": str(out / "QC_report.md"),
                                                      "tables": str(tdir)}}
    (out / "summary.json").write_text(json.dumps(ix.clean(summary), indent=2), encoding="utf-8")
    return summary
