#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: mqc_report.py
# Description:
# Tables, Markdown summary and summary.json.
#########################################################################
"""Tables, Markdown summary and summary.json for methylation-qc-evaluation; the HTML dashboard comes from mqc_dashboard."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from mqc_common import SKILL_NAME, SKILL_VERSION, VERDICT_ORDER


def build(ctx: dict) -> dict:
    """Write tables, the HTML dashboard, QC_report.md and summary.json.

    Args:
        ctx (dict): Evaluation context assembled by mqc.run.

    Returns:
        dict: summary.json content.
    """
    out: Path = ctx["out"]
    (out / "tables").mkdir(exist_ok=True)
    m, v, groups, rules = ctx["metrics"], ctx["verdicts"], ctx["groups"], ctx["rules"]
    names = m["NAME"].to_dict()
    scalar = [c for c in m.columns if c not in ("ctrl_detail", "mbias_curves", "NAME")]
    m[["NAME"] + scalar].to_csv(out / "tables/sample_metrics.tsv", sep="\t")
    ctx["long_results"].to_csv(out / "tables/rule_results.tsv", sep="\t", index=False)
    v.drop(columns=["issues", "results"]).to_csv(out / "tables/sample_verdicts.tsv", sep="\t")
    groups.to_csv(out / "tables/replicate_groups.tsv", sep="\t")
    ctx["pairs"].to_csv(out / "tables/replicate_pairs.tsv", sep="\t", index=False)
    ctx["inventory"].to_csv(out / "tables/evidence_inventory.tsv", sep="\t", index=False)
    pd.DataFrame(ctx["ctrl_rows"]).to_csv(out / "tables/controls.tsv", sep="\t", index=False)
    if "input_sources" in ctx:
        ctx["input_sources"].to_csv(out / "tables/input_sources.tsv", sep="\t", index=False)
        ctx["input_mapping"].to_csv(out / "tables/input_mapping.tsv", sep="\t", index=False)

    counts = {k: int((v["verdict"] == k).sum()) for k in VERDICT_ORDER}
    import mqc_dashboard
    mqc_dashboard.render(ctx, out)

    md = [f"# Methylation QC evaluation: {ctx['run_name']}", "", "Verdicts: " + ", ".join(f"{k} {n}" for k, n in counts.items() if n), "", "| Sample | Protocol | Verdict | Issues |", "|---|---|---|---|"]
    for x in m.index:
        md.append(f"| {names[x]} | {m.loc[x, 'PROTOCOL']} | {v.loc[x, 'verdict']} | " + "; ".join(f"{r['status']} {r['title']}" for r in v.loc[x, "issues"]) + " |")
    md += ["", "## Dataset findings", ""] + [f"- **{f['scope']}**: {f['message']}" for f in ctx["findings"]]
    (out / "QC_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    summary = {"skill": f"{SKILL_NAME} {SKILL_VERSION}", "verdict_counts": counts, "input_notes": ctx.get("input_notes", []),
               "verdicts": {names[x]: v.loc[x, "verdict"] for x in v.index},
               "issues": {names[x]: [{"rule": r["rule"], "status": r["status"], "grade": r["grade"], "message": r["message"]} for r in v.loc[x, "issues"]] for x in v.index},
               "groups": groups.reset_index()[["group", "verdict", "min_pairwise"]].to_dict("records"),
               "findings": ctx["findings"], "inventory_status_counts": ctx["inventory"]["status"].value_counts().to_dict(),
               "provenance": ctx["provenance"], "params": ctx["params"],
               "files": {"html": str(out / "QC_report.html"), "md": str(out / "QC_report.md")}}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    return summary
