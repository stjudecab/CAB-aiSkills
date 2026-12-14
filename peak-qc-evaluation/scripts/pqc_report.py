#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: pqc_report.py
# Description:
# Markdown, tables, supplemental figures and summary.json of peak-qc-evaluation; the HTML dashboard comes from pqc_dashboard.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Markdown, tables, supplemental figures and summary.json of peak-qc-evaluation; the HTML dashboard comes from pqc_dashboard.

The report answers three questions in this order: which samples can be trusted, which cannot and why, and whether the replicates
reproduce one another. Every flag shows its value, the limit, the evidence grade and the source, and the report states what was not
evaluated so that silence is never mistaken for a pass.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

if __name__ == "__main__":  # bootstrap the cached skill environment before third-party imports
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from skill_env import bootstrap

    bootstrap()

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pqc_common as pc  # noqa: E402
import pqc_dashboard  # noqa: E402
import pqc_plots as plots  # noqa: E402
from pqc_dashboard import VERDICT_ORDER, actions_for, load_methods, signal_reading  # noqa: E402,F401


def publish_extras(run: Path, pub: Path) -> None:
    """Copy the tables and figures of the working directory next to the published report (QC_results layout)."""
    import shutil
    tdir = pub / "tables"
    (tdir / "replicates").mkdir(parents=True, exist_ok=True)
    for src, name in ((run / "inputs" / "samples.tsv", "sample_metrics.tsv"), (run / "assessment" / "verdicts.tsv", "sample_verdicts.tsv"),
                      (run / "assessment" / "assessment.json", "assessment.json"), (run / "thresholds.used.json", "thresholds.used.json"),
                      (run / "inputs" / "ingest_report.json", "ingest_report.json")):
        if src.is_file():
            shutil.copyfile(src, tdir / name)
    for f in (run / "replicates").glob("*"):
        if f.suffix in (".tsv", ".json") and f.is_file():
            shutil.copyfile(f, tdir / "replicates" / f.name)
    for sub, name in (("replicates/figures", "replicates"), ("context/figures", "context")):
        d = run / sub
        if d.is_dir():
            shutil.copytree(d, pub / "figures" / name, dirs_exist_ok=True)


def build(run: Path, publish: Path | None = None) -> dict:
    """Assemble the report files for a run directory.

    Args:
        run (Path): Orchestrator run directory containing inputs/, assessment/, replicates/, context/ (optional).
        publish (Path | None): Deliverable directory (QC_results layout: QC_report.html, QC_report.md, summary.json, tables/, figures/).
            When None the report is written to <run>/report (report.html, report.md) as before.

    Returns:
        dict: Machine-readable summary (also written to report/summary.json).
    """
    inp, asd, rdir = run / "inputs", run / "assessment", run / "replicates"
    out = Path(publish) if publish else run / "report"
    html_name, md_name = ("QC_report.html", "QC_report.md") if publish else ("report.html", "report.md")
    rules_path = out / "tables" / "rule_results.tsv" if publish else out / "rule_results.tsv"
    if publish:
        rules_path.parent.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(inp / "samples.tsv", sep="\t", na_values=["NA"], keep_default_na=False, dtype={"control_sample": str, "lab_id": str})
    pc.set_lab_ids(pc.lab_ids_from_frame(df))
    if "excluded_by_user" in df.columns:
        df = df[~df["excluded_by_user"].astype(bool)].reset_index(drop=True)
    ing = pc.load_json(inp / "ingest_report.json")
    asm = pc.load_json(asd / "assessment.json")
    ver = pd.read_csv(asd / "verdicts.tsv", sep="\t", na_values=["NA"], keep_default_na=False)
    rep = pc.load_json(rdir / "replicates.json") if (rdir / "replicates.json").is_file() else None
    params = pc.load_json(run / "run_parameters.json") if (run / "run_parameters.json").is_file() else {}
    counts = ver["verdict"].value_counts().to_dict()
    flagged = [(s, en) for s, en in asm["samples"].items() if en["verdict"] in {"POOR", "CAUTION"}]
    flagged.sort(key=lambda kv: (VERDICT_ORDER.index(kv[1]["verdict"]), kv[0]))
    inc = [s for s, en in asm["samples"].items() if en["verdict"] == "INCONCLUSIVE"]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    plots.overview_figure(out, df, ver)  # supplemental static figure (PNG/PDF)
    prof_p, curves_p = rdir / "signal_profile.tsv", rdir / "signal_curves.tsv"
    sig_md: list[str] = []
    if prof_p.is_file():
        tpl = load_methods()
        prof = pd.read_csv(prof_p, sep="\t", na_values=["NA"], keep_default_na=False).set_index("sample")
        vmap = dict(zip(ver["sample"], ver["verdict"]))
        meta = {}
        sig_md = ["", "## Signal concentration (IP against control)", ""]
        for _, r in df.iterrows():
            s = r["sample"]
            if s not in prof.index:
                continue
            is_ctrl = bool(r["is_control"])
            ctrl = None if is_ctrl else asm["samples"].get(s, {}).get("resolved_control")
            p = prof.loc[s]
            delta = float(p["gini"] - prof.loc[ctrl, "gini"]) if ctrl in prof.index else None
            meta[s] = {"target": r["target"], "is_control": is_ctrl, "control": ctrl, "verdict": vmap.get(s), "delta": delta, "sip": p["sip"]}
            reading = "control (reference for its IP samples)" if is_ctrl else signal_reading(delta, p["nonzero_fraction"], tpl["bands"])
            line = f"- {pc.display_label(s, 60)} ({'control' if is_ctrl else 'IP'}): Gini {p['gini']:.3f}"
            if delta is not None and not pd.isna(delta):
                line += f", delta {delta:+.3f}"
            sig_md.append(line + f". {reading}.")
        if curves_p.is_file() and meta:
            curves = pd.read_csv(curves_p, sep="\t")
            if len(curves):
                plots.signal_figure(out, curves, meta)  # supplemental static figure (PNG/PDF)
    pqc_dashboard.render(run, out, published=bool(publish))
    md = ["# Peak-based QC evaluation", "", f"{ing['layout']['layout']} results, protocol {ing['protocol']}, {len(df)} samples.", "",
          "Verdicts are produced by fixed documented rules; they are a decision aid, not proof.", "", "## Verdict counts", ""]
    md += [f"- {v}: {counts.get(v, 0)}" for v in VERDICT_ORDER]
    md += ["", "## Samples that need attention", ""]
    for s, en in flagged:
        md.append(f"- **{pc.display_label(s, 60)}** ({en['verdict']}): " + " ".join(i["message"] for i in en["issues"][:3]) + f" Decision aid: {'; '.join(actions_for(en)) or 'review flagged rules'}.")
    if not flagged:
        md.append("- none")
    md += ["", "## Dataset-level findings", ""] + ([f"- {f['scope']}: {f['message']}" for f in asm["dataset_findings"]] or ["- none"])
    md += sig_md
    if rep:
        md += ["", "## Replicate groups", ""]
        for t, tinfo in rep.get("targets", {}).items():
            for g in tinfo["groups"].values():
                md.append(f"- {t} / {g['group']}: {g['verdict']}" + (f" (median Spearman {g['median_r']:.2f})" if g.get("median_r") == g.get("median_r") and g.get("median_r") is not None else "") + (" " + " ".join(g.get("notes", [])) if g.get("notes") else ""))
    (out / md_name).write_text("\n".join(md) + "\n")
    rows = []
    for s, en in asm["samples"].items():
        for i in en["rules"]:
            if i.get("status") in {"PASS", "WARN", "FAIL", "INFO"} or (i.get("applicable") and i.get("status") == "NA"):
                rows.append({"sample": s, "rule": i["id"], "status": i.get("status"), "grade": i.get("grade"), "value": i.get("value"), "limit": i.get("limit"), "message": i.get("message") or i.get("reason"), "source": i.get("source")})
    pd.DataFrame(rows).to_csv(rules_path, sep="\t", index=False, na_rep="NA")
    summary = {"skill_version": pc.SKILL_VERSION, "generated_utc": now, "n_samples": len(df), "verdict_counts": counts,
               "needs_attention": [{"sample": s, "label": pc.display_label(s, 60), "verdict": en["verdict"], "issues": [i["message"] for i in en["issues"][:3]], "actions": actions_for(en)} for s, en in flagged],
               "inconclusive": inc, "dataset_findings": asm["dataset_findings"],
               "replicate_groups": [{"target": t, "group": g["group"], "verdict": g["verdict"], "median_spearman": g.get("median_r"), "outliers": [o["sample"] for o in g.get("outliers", [])]}
                                    for t, ti in (rep or {}).get("targets", {}).items() for g in ti["groups"].values()],
               "parameters": params, "files": {"html": str(out / html_name), "markdown": str(out / md_name), "rule_results": str(rules_path)}}
    pc.write_json(out / "summary.json", summary)
    if publish:
        publish_extras(run, out)
    return summary


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Args:
        argv (list[str] | None): Argument list; defaults to sys.argv[1:].

    Returns:
        int: Exit status.
    """
    ap = argparse.ArgumentParser(description="Build report.html / report.md from a run directory.")
    ap.add_argument("--runDir", type=Path, required=True)
    ap.add_argument("--publishDir", type=Path, default=None, help="Write the deliverables (QC_report.html, QC_report.md, summary.json, tables/, figures/) here.")
    args = ap.parse_args(argv)
    s = build(args.runDir, args.publishDir)
    pc.get_logger("pqc_report").info("Report written: %s (verdicts %s)", s["files"]["html"], s["verdict_counts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
