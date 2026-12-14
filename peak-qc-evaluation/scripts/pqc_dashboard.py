#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: pqc_dashboard.py
# Description:
# Interactive HTML dashboard of peak-qc-evaluation.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Interactive HTML dashboard of peak-qc-evaluation.

Reads the stage outputs of a run directory (inputs/, assessment/, replicates/, context/, thresholds.used.json), builds the JSON data object
and renders it with the shared dashboard core (qc_dashboard_core.py, assets/dashboard_core.js and .css) plus this skill's domain module
(assets/dashboard_peak.js). Layout, navigation, tables, scorecards and charts match the other CAB *-qc-evaluation reports.
"""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import pqc_common as pc
import qc_dashboard_core as core

ASSETS = Path(__file__).resolve().parent.parent / "assets"
VERDICT_ORDER = ["POOR", "CAUTION", "INCONCLUSIVE", "ACCEPTABLE", "GOOD"]
VERDICT_COLOURS = {"GOOD": "#009E73", "ACCEPTABLE": "#56B4E9", "CAUTION": "#E69F00", "POOR": "#D55E00", "INCONCLUSIVE": "#999999"}
VERDICT_MEANING = {
    "GOOD": "Every evaluated rule passed and all core evidence was available.",
    "ACCEPTABLE": "Minor warnings only; usable, read the warnings.",
    "CAUTION": "At least one rule failed or several warned; use only after checking the flagged issue.",
    "POOR": "Critical or multiple failures; do not rely on this sample without a repeat or independent confirmation.",
    "INCONCLUSIVE": "A core measurement is missing, so no GOOD call is possible; see 'not evaluated'.",
}
STATUS_COLOURS = {"PASS": "#009E73", "WARN": "#E69F00", "FAIL": "#D55E00", "INFO": "#56B4E9", "NA": "#999999"}
GROUP_COLOURS = {"CONCORDANT": "#009E73", "MODERATE": "#E69F00", "OUTLIER_PRESENT": "#CC79A7", "DISCORDANT": "#D55E00",
                 "INSUFFICIENT_DATA": "#999999", "NO_REPLICATE": "#c9ced8"}
INV_MEANING = {"AVAILABLE": "read from existing delivery files", "DERIVED": "derived by this skill from delivered files", "DERIVED_FAILED": "derivation failed",
               "MISSING_RUNNABLE": "missing; the command is shown", "MISSING_NEEDS_INPUT": "missing; needs an input the delivery lacks",
               "NOT_APPLICABLE": "not applicable to this design", "AVAILABLE_NOT_PARSED": "in the delivery, not parsed here"}
ACTION_BY_RULE = {
    "depth": "top up sequencing (only if library complexity is adequate)", "mapping": "check contamination, reference and trimming",
    "duplication": "re-prepare the library (more input); deeper sequencing will not fix duplicates", "nrf": "re-prepare the library", "pbc1": "re-prepare the library",
    "pbc2": "re-prepare the library", "crosscorr": "verify IP success at positive-control loci",
    "frip": "verify enrichment in the browser; compare with other samples of the target", "peaks": "verify enrichment at known target loci before using the peak set",
    "no_peaks": "confirm the peak-calling step ran; otherwise treat the IP as failed", "peaks_control": "do not use this control for peak calling; consider repeating it",
    "tss_enrichment": "check nuclei quality and tagmentation", "mito": "consider mitochondrial depletion",
    "signal_concentration": "treat the IP as failed unless positive-control loci show enrichment",
    "replicate_outlier": "exclude from replicate-based conclusions or repeat", "replicate_discordant": "add a replicate or check known loci to decide which to trust",
    "chromatin_context": "check cell type of the state model, antibody specificity and positive loci", "control_quality": "use a different control or call peaks without control",
    "fragment_length": "supporting evidence only; inspect the cross-correlation plot",
}
# key, label, unit, category, decimals, divisor (display unit), hidden in the sample table
METRICS = [
    ("total_reads", "Sequenced reads", "M", "Yield", 1, 1e6, True), ("usable_fragments", "Usable fragments", "M", "Yield", 1, 1e6, False),
    ("mapping_pct", "Reads aligned", "%", "Alignment", 1, 1, False), ("dup_pct", "Duplicate reads", "%", "Alignment", 1, 1, False),
    ("nrf", "Non-redundant fraction (NRF)", "frac", "Complexity", 3, 1, False), ("pbc1", "PCR bottlenecking coefficient 1", "frac", "Complexity", 3, 1, True),
    ("pbc2", "PCR bottlenecking coefficient 2", "", "Complexity", 2, 1, True), ("nsc", "Normalised strand coefficient (NSC)", "", "Enrichment", 3, 1, False),
    ("rsc", "Relative strand correlation (RSC)", "", "Enrichment", 2, 1, False), ("frag_len", "Estimated fragment length", "bp", "Enrichment", 0, 1, True),
    ("frip", "Fraction of reads in peaks (FRiP)", "frac", "Enrichment", 4, 1, False), ("peaks_primary", "Called peaks", "peaks", "Enrichment", 0, 1, False),
    ("tss_enrichment", "TSS enrichment", "", "Enrichment", 2, 1, False), ("mito_pct", "Mitochondrial reads (all)", "%", "Contamination", 2, 1, True),
    ("mito_nondup_pct", "Mitochondrial reads (non-duplicate)", "%", "Contamination", 2, 1, True), ("spike_in_pct", "Spike-in reads", "%", "Contamination", 2, 1, True),
    ("gini", "Signal Gini (bins)", "", "Signal", 3, 1, False), ("gini_delta", "Gini minus control", "", "Signal", 3, 1, False),
    ("top1_share", "Signal in the top 1% of bins", "frac", "Signal", 3, 1, True), ("sip", "Signal in own peak bins", "frac", "Signal", 3, 1, True),
    ("nonzero_fraction", "Bins with signal", "frac", "Signal", 3, 1, True),
    ("peak_modes_match", "Expected peak modes present", "frac", "Enrichment", 2, 1, False),
]
LIMITATIONS = [
    "Thresholds marked L are CAB lab heuristics and V are vendor suggestions; they are not ENCODE standards.",
    "No IDR, pseudoreplicate self-consistency or rescue ratio was computed; these need BAMs. Use the reproducible-peaks skill for ChIP-R/IDR.",
    "bigWig correlations depend on the normalisation of the supplied bigWigs and on the sampled bins; with only two replicates the atypical one cannot be named.",
    "Replicate groups and targets are taken from the sample sheet (reviewed, or inferred and accepted with --acceptInferred, as recorded in the provenance); if they are wrong the replicate section is wrong.",
    "Visual inspection of tracks at known positive and negative loci is still required for every flagged sample.",
]
DESC = {
 "total_reads": "Reads sequenced for the library.",
 "usable_fragments": "Non-duplicate, properly mapped fragments: the depth the ENCODE rule is applied to.",
 "mapping_pct": "Share of reads aligned to the reference.",
 "dup_pct": "Share of reads marked as duplicates.",
 "nrf": "Non-redundant fraction: distinct fragment positions over total fragments (ENCODE: above 0.9).",
 "pbc1": "PCR bottlenecking coefficient 1: positions with exactly one read over positions with at least one (ENCODE: above 0.9).",
 "pbc2": "PCR bottlenecking coefficient 2: positions with one read over positions with two reads (ENCODE: above 10).",
 "nsc": "Normalised strand cross-correlation: height of the fragment-length peak over the background (above 1.05 suggests enrichment).",
 "rsc": "Relative strand correlation: fragment-length peak over the read-length peak (above 0.8 for sharp targets).",
 "frag_len": "Fragment length estimated from the strand cross-correlation.",
 "frip": "Fraction of reads (fragments) that fall in the sample's own peaks; depends on the peak caller and its settings.",
 "peaks_primary": "Number of peaks in the primary peak set (the mode that matches the target, control-paired when a control exists).",
 "tss_enrichment": "Signal at transcription start sites over flanking regions (ATAC).",
 "mito_pct": "Share of mapped reads on the mitochondrial genome.",
 "mito_nondup_pct": "Mitochondrial share after removing duplicates (the value the ATAC rule uses).",
 "spike_in_pct": "Share of reads aligned to the spike-in genome.",
 "gini": "Gini coefficient of binned bigWig signal: 0 = evenly spread, 1 = all signal in one bin; enriched IPs are more concentrated.",
 "gini_delta": "Gini of the IP minus the Gini of its matched control; positive values mean the IP is more concentrated than background.",
 "top1_share": "Share of all signal held by the top 1% of bins.",
 "sip": "Share of signal inside the sample's own peak bins.",
 "nonzero_fraction": "Fraction of bins with any signal; very low values make bin statistics unreliable.",
 "peak_modes_match": "Share of the expected peak-calling modes (broad, narrow) present for the target; targets in the mixed list expect both."
}

UI = {"catKey": "target", "catLabel": "target", "cats": None, "lineKeyLabel": "assay class",
      "design": [{"key": "target", "label": "Target", "desc": "Antibody target (control for input or IgG)."}, {"key": "condition", "label": "Condition", "desc": "Cell line and treatment of the sample."},
                 {"key": "assayLabel", "label": "Assay class", "desc": "Assay class that selects the rule limits (for example transcription factor, broad histone mark, control)."},
                 {"key": "role", "label": "Role", "desc": "IP, or control (input or IgG) that is the background of its IPs."}],
      "defaultExplorer": "usable_fragments", "defaultX": "usable_fragments", "defaultY": "frip",
      "pageLabels": {"library": "Library & enrichment", "replicates": "Replicates"},
      "libraryLead": "Compare libraries on any metric, with the rule limits drawn in; signal concentration against the control is in its own tab. Every chart is interactive: hover for values, click a sample to open its evidence, toggle legend entries, export as SVG or PNG.",
      "scatterCaption": "Any metric against any other, e.g. usable fragments vs FRiP, duplication vs depth. Dashed lines = rule limits (they differ by assay class).",
      "groupCaption": "Bar = share of samples per verdict; chip = replicate verdict from bigWig bin correlation (median Spearman between replicates).",
      "replicateLead": "Reproducibility of replicate IPs from binned bigWig signal (genome-wide and in peak bins), peak overlap and ChIP-R reproducible peaks, one tab per target.",
      "replicateEmpty": "No replicate analysis was run (no bigWigs or no replicate groups)."}


def jf(v):
    """JSON-safe float (None for NaN), keeping strings."""
    return v if isinstance(v, str) else core.jf(v)


def actions_for(entry: dict) -> list[str]:
    """Decision-aid actions derived from the flagged rules of a sample."""
    out: list[str] = []
    for i in entry["issues"]:
        if i["status"] not in {"WARN", "FAIL"}:
            continue
        a = ACTION_BY_RULE.get(i["id"])
        if i["id"].startswith("peer_"):
            a = "compare with its replicates in the browser before excluding"
        if a and a not in out:
            out.append(a)
    return out


def load_methods() -> dict:
    return json.loads((ASSETS / "report_methods.json").read_text(encoding="utf-8"))


def signal_reading(delta, nonzero, bands: dict) -> str:
    """One sentence describing an IP's signal concentration against its control (descriptive; the bands are uncalibrated)."""
    if nonzero is not None and not pd.isna(nonzero) and nonzero < bands.get("degenerate_nonzero_fraction", 0.01):
        return (f"degenerate: only {100 * nonzero:.3f}% of bins carry signal, so the Gini reflects a handful of bins rather than enrichment; "
                "treat as a failed measurement")
    if delta is None or pd.isna(delta):
        return "not evaluable: no resolvable control or an undefined Gini"
    if delta >= bands["signal_delta_concentrated"]:
        return "more concentrated than its control (supporting evidence of enrichment; check loci)"
    if delta <= bands["signal_delta_similar"]:
        return "less concentrated than its control (no enrichment detected in the signal distribution)"
    return "similar to its control (signal distribution does not separate IP from background)"


def rule_lines(rule: dict, doc: dict, genome: str | None) -> dict:
    """Limits of a rule for every assay class where it applies (same resolution as pqc_assess.evaluate_rule)."""
    lines = {}
    for ac in doc["assayClasses"]:
        if "appliesTo" in rule and ac not in rule["appliesTo"]:
            continue
        if ac in rule.get("notApplicable", {}):
            continue
        if "perGenome" in rule:
            spec = rule["perGenome"].get(genome) if genome else None
        else:
            per = rule.get("perAssay", {})
            spec = per.get(ac, per.get("default"))
        if not spec:
            continue
        g = spec.get("grade")
        lines[ac] = {"warn": core.jf(spec.get("warn")), "fail": core.jf(spec.get("fail")), "critical": core.jf(spec.get("critical")),
                     "low": core.jf(spec.get("low")), "high": core.jf(spec.get("high")), "grades": {"warn": g, "fail": g}, "note": spec.get("source", "")}
    return lines


def load_corr_matrix(rdir: Path, target: str, kind_set: str, names: list[str]) -> list[list] | None:
    """Spearman matrix of one target and bin set as written by pqc_replicates.py (corr.<target>.<bin set>.spearman.tsv)."""
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(target))
    p = rdir / f"corr.{safe}.{kind_set}.spearman.tsv"
    if not p.is_file():
        return None
    m = pd.read_csv(p, sep="\t", index_col=0, na_values=["NA"]).reindex(index=names, columns=names)
    return [[core.jf(x) for x in row] for row in m.values.astype(float)]


def build_inventory(df: pd.DataFrame, groups_n: dict, ctx: dict | None, chipr_ok: set) -> list[dict]:
    """Which QC tests exist for each sample, which this skill derived and which are missing (with the command that would fill them)."""
    ids = list(df["sample"])
    row = {r["sample"]: r for _, r in df.iterrows()}

    def has(s: str, col: str) -> bool:
        v = row[s].get(col)
        return v is not None and not (isinstance(v, float) and math.isnan(v)) and str(v) not in ("", "NA")

    def col_test(col: str, fill: str, applies=lambda s: True):
        return {s: ("NOT_APPLICABLE" if not applies(s) else "AVAILABLE" if has(s, col) else "MISSING_RUNNABLE") for s in ids}

    atac = lambda s: str(row[s].get("assay_class", "")).startswith("atac")  # noqa: E731
    nonctrl = lambda s: not bool(row[s]["is_control"])  # noqa: E731
    bw = {s: has(s, "bigwig") for s in ids}
    tests = [
        ("alignment", "Alignment and duplication rates", "samtools stats / flagstat and Picard MarkDuplicates on the BAM", col_test("mapping_pct", "")),
        ("depth", "Usable fragments (depth)", "Count non-duplicate, properly mapped fragments from the BAM (samtools view -c -F 1804 -f 2)", col_test("usable_fragments", "")),
        ("complexity", "Library complexity (NRF, PBC1, PBC2)", "NRF/PBC1/PBC2 from the BAM (ENCODE definition, e.g. the ENCODE pipeline or bedtools); add the columns to --metricsTable or the manifest", col_test("nrf", "")),
        ("crosscorr", "Strand cross-correlation (NSC, RSC)", "run_spp.R (phantompeakqualtools) on the BAM", col_test("rsc", "", nonctrl)),
        ("frip", "FRiP", "Count fragments in peaks (bedtools intersect) against the sample's own peaks", col_test("frip", "", nonctrl)),
        ("peaks", "Peak calls", "Call peaks (MACS2/MACS3; SICER for broad marks) with and without the matched control", col_test("peaks_primary", "")),
        ("tss", "TSS enrichment", "ENCODE ATAC pipeline TSS enrichment score from the BAM", col_test("tss_enrichment", "", atac)),
        ("mito", "Mitochondrial read fraction", "samtools idxstats on the BAM (chrM versus total)", col_test("mito_nondup_pct", "", atac)),
        ("signal", "bigWig signal profile (Gini, top-bin share, share in peaks)", "Provide bigWig coverage files (--bigwigDir)",
         {s: "DERIVED" if bw[s] else "MISSING_NEEDS_INPUT" for s in ids}),
        ("replicate", "Replicate reproducibility (bin correlation, PCA, peak overlap)", "Needs at least two IP replicates with bigWigs in one replicate group",
         {s: ("NOT_APPLICABLE" if (not nonctrl(s) or groups_n.get(row[s]["replicate_group"], 1) < 2) else "DERIVED" if bw[s] else "MISSING_NEEDS_INPUT") for s in ids}),
        ("chipr", "ChIP-R reproducible peaks", "Run with the reproducible-peaks skill available (default) or pass --chiprScript",
         {s: ("NOT_APPLICABLE" if not nonctrl(s) else "DERIVED" if row[s]["replicate_group"] in chipr_ok else "MISSING_RUNNABLE") for s in ids}),
        ("context", "Chromatin-state geography of peaks", "Pass --cellType (Roadmap 15-state) or --stateBed with --expectedStates",
         {s: ("NOT_APPLICABLE" if not nonctrl(s) else "DERIVED" if ctx and s in ctx.get("samples", {}) else "MISSING_NEEDS_INPUT") for s in ids}),
        ("idr", "IDR / pseudoreplicate self-consistency", "Run IDR on replicate peak files with the reproducible-peaks skill (needs BAMs for pseudoreplicates)",
         {s: ("NOT_APPLICABLE" if not nonctrl(s) else "MISSING_RUNNABLE") for s in ids}),
    ]
    def files_of(s: str) -> dict:
        try:
            return json.loads(row[s].get("peak_files") or "{}")
        except (TypeError, ValueError):
            return {}

    def peaks_detail(s: str) -> str:
        by_mode: dict = {}
        for k in files_of(s):
            mode, ctl = k.split("_", 1)
            by_mode.setdefault(mode, set()).add("with control" if ctl == "ctrl" else "without control")
        if not by_mode:  # no delivered file: a recorded count (only non-empty files are delivered) means a real 0
            pa = row[s].get("peaks_any")
            return "0 HiQ peaks after the blacklist filter (summary table; no file delivered)" if pa is not None and not (isinstance(pa, float) and math.isnan(pa)) else "no peak files"
        return "; ".join(f"{m}: {' + '.join(sorted(v))}" for m, v in sorted(by_mode.items()))

    def modes_status(s: str) -> str:
        m = row[s].get("peak_modes_match")
        if row[s].get("peak_mode_expected") in ("control", "unknown", "") or m is None or (isinstance(m, float) and math.isnan(m)):
            return "NOT_APPLICABLE"
        return "AVAILABLE" if float(m) >= 1.0 else "MISSING_RUNNABLE"

    def modes_detail(s: str) -> str:
        r = row[s]
        exp = r.get("peak_mode_expected")
        if exp in ("control", "unknown", ""):
            return ""
        miss = r.get("peak_modes_missing")
        return f"expected {exp} ({r.get('peak_mode_source', '')}); called {r.get('peak_modes_called') or 'none'}" + (f"; MISSING {miss}" if miss else "")

    out = []
    for t, title, fill, st in tests:
        rec = {"id": t, "title": title, "fill": fill, "status": st}
        if t == "peaks":
            rec["detail"] = {s: peaks_detail(s) for s in ids}
        out.append(rec)
        if t == "peaks":
            out.append({"id": "peak_modes", "title": "Peak-calling modes against the target's expected mode (broad / mixed / narrow lists)",
                        "fill": "Run the missing mode with the CAB peak-calling pipeline (mixed targets: broad and narrow, each with and without control; broad targets: broad), or correct the target in the sample sheet",
                        "status": {s: modes_status(s) for s in ids}, "detail": {s: modes_detail(s) for s in ids}})
    return out


def build_data(run: Path, published: bool = False) -> dict:
    inp, asd, rdir, cdir = run / "inputs", run / "assessment", run / "replicates", run / "context"
    df = pd.read_csv(inp / "samples.tsv", sep="\t", na_values=["NA"], keep_default_na=False, dtype={"control_sample": str, "lab_id": str})
    pc.set_lab_ids(pc.lab_ids_from_frame(df))
    if "excluded_by_user" in df.columns:
        df = df[~df["excluded_by_user"].astype(bool)].reset_index(drop=True)
    ing = pc.load_json(inp / "ingest_report.json")
    asm = pc.load_json(asd / "assessment.json")
    doc = pc.load_thresholds(run / "thresholds.used.json" if (run / "thresholds.used.json").is_file() else None)
    rep = pc.load_json(rdir / "replicates.json") if (rdir / "replicates.json").is_file() else None
    ctx = pc.load_json(cdir / "context.json") if (cdir / "context.json").is_file() else None
    params = pc.load_json(run / "run_parameters.json") if (run / "run_parameters.json").is_file() else {}
    genome = params.get("genome")
    prof = None
    if (rdir / "signal_profile.tsv").is_file():
        prof = pd.read_csv(rdir / "signal_profile.tsv", sep="\t", na_values=["NA"], keep_default_na=False).set_index("sample")
    tpl = load_methods()
    bands = tpl["bands"]
    label = lambda s: pc.display_label(s, 60)  # noqa: E731
    assay_labels = {k: v["label"] for k, v in doc["assayClasses"].items()}
    targets = sorted({str(t) for t in df.loc[~df["is_control"].astype(bool), "target"]} | {str(t) for t in df["target"]})
    keys = [m for m in METRICS if m[0] in df.columns or m[0] in ("gini_delta", "gini", "top1_share", "sip", "nonzero_fraction")]
    samples, readings = [], {}
    for _, r in df.iterrows():
        s = r["sample"]
        en = asm["samples"][s]
        is_ctrl = bool(r["is_control"])
        ctrl = en.get("resolved_control")
        met = {}
        p = prof.loc[s] if prof is not None and s in prof.index else None
        delta = None
        if p is not None and ctrl in prof.index and not is_ctrl:
            delta = float(p["gini"] - prof.loc[ctrl, "gini"])
        for k, _lab, _u, _c, _d, div, _h in keys:
            if k == "gini_delta":
                val = delta
            elif k in ("gini", "top1_share", "sip", "nonzero_fraction"):
                val = None if p is None else p[k]
            else:
                val = r.get(k)
            met[k] = None if val is None or isinstance(val, str) or (isinstance(val, float) and math.isnan(val)) else core.jf(float(val) / div)
        reading = None
        if p is not None:
            reading = "control (reference for its IP samples)" if is_ctrl else signal_reading(delta, p["nonzero_fraction"], bands)
        readings[s] = reading
        results = []
        for x in en["rules"]:
            if not x.get("applicable", True):
                continue
            missing = x["status"] == "NA"
            results.append({"rule": x["id"], "title": x["title"], "status": x["status"], "grade": x.get("grade", "I"), "value": jf(x.get("value")),
                            "limit": jf(x.get("limit")), "message": x.get("message") or x.get("reason", ""), "remedy": x.get("remedy", ""),
                            "core": bool(x.get("core")), "missing": bool(missing), "severity": x.get("severity", "minor"), "source": x.get("source", "")})
        issues = [{"rule": i["id"], "title": i["title"], "status": i["status"], "grade": i.get("grade", "I"), "message": i["message"],
                   "remedy": i.get("remedy", "")} for i in en["issues"]]
        samples.append({"id": s, "name": label(s), "group": r["replicate_group"], "target": str(r["target"]), "condition": str(r["condition"]),
                        "assayLabel": assay_labels.get(r["assay_class"], r["assay_class"]), "lk": r["assay_class"], "protocol": str(r["target"]),
                        "role": "control" if is_ctrl else "sample", "included": "yes", "verdict": en["verdict"],
                        "nFail": sum(1 for i in en["issues"] if i["status"] == "FAIL"), "nWarn": sum(1 for i in en["issues"] if i["status"] == "WARN"),
                        "metrics": met, "notEval": [f"{u['title']}: {u['reason']}" for u in en["unevaluated"]], "results": results, "issues": issues,
                        "basis": en["basis"], "control": label(ctrl) if ctrl else "", "controlHow": en.get("control_resolution", ""),
                        "peakContext": str(r.get("peak_context", "")), "fripContext": str(r.get("frip_context", "")), "reading": reading,
                        "actions": actions_for(en)})
    # rules: those of thresholds.json that applied to at least one evaluated sample
    used = {x["rule"] for sm in samples for x in sm["results"]}
    rule_out = []
    for r in doc["rules"]:
        if r["id"] not in used:
            continue
        lines = {k: v for k, v in rule_lines(r, doc, genome).items() if k in {sm['lk'] for sm in samples}}
        if not lines:
            continue
        rec = core.rule_record({**r, "scope": "sample", "grade": "I", "source": "The limits and their basis depend on the assay class; the basis for this sample's class is shown below."},
                               lines, {"protocol": sorted(lines)})
        grades = sorted({ln["grades"]["warn"] for ln in lines.values() if ln["grades"]["warn"]})
        rec["lineGradeText"] = ", ".join(grades)
        rec["grade"] = grades[0] if grades else "I"
        if r["id"] == "depth":
            rec["display"] = {"div": 1e6, "suffix": "M"}
        rule_out.append(rec)
    # groups and replicate analysis
    group_rows, chipr_ok, peak_rep = [], set(), {}
    if rep:
        for t, tinfo in rep.get("targets", {}).items():
            names = tinfo["samples"]
            entry = {"samples": names, "nBins": tinfo.get("n_bins", {}), "notes": tinfo.get("notes", []), "groups": [], "pca": {}, "matrices": {}}
            for kset in tinfo.get("n_bins", {}):
                m = load_corr_matrix(rdir, t, kset, names)
                if m is not None:
                    arr = np.array([[np.nan if x is None else x for x in row] for row in m], dtype=float)
                    entry["matrices"][kset] = {"matrix": m, "order": core.upgma_order(arr) if len(names) > 2 else list(range(len(names)))}
            for kset, pca in tinfo.get("pca", {}).items():
                entry["pca"][kset] = {"explained": [core.jf(x) for x in pca["explained"]], "scores": {n: [core.jf(x) for x in v] for n, v in pca["scores"].items()}}
            for gname, g in tinfo["groups"].items():
                pr = rep["peak_concordance"].get(f"{t} / {gname}", {})
                chipr = pr.get("chipr")
                if chipr and chipr.get("status") == "OK":
                    chipr_ok.add(gname)
                rec = {"group": gname, "target": t, "n": len(g["members"]), "members": ";".join(label(m) for m in g["members"]), "verdict": g["verdict"],
                       "min_pairwise": core.jf(g.get("min_r")), "median_pairwise": core.jf(g.get("median_r")), "primaryBins": g.get("primary_bin_set", ""),
                       "otherMedian": core.jf(g.get("median_r_other_bin_set")), "otherBins": g.get("other_bin_set", ""),
                       "outliers": "; ".join(f"{label(o['sample'])} [{'+'.join(o['bin_sets'])}]" for o in g.get("outliers", [])),
                       "note": " ".join(g.get("notes", [])), "peakBand": g.get("peak_band", ""), "peakOverlap": core.jf(g.get("peak_top_overlap_median")),
                       "chipr": ("%d reproducible peaks (ChIP-R, -m %d of %d replicates)" % (chipr["optimal_peaks"], chipr["min_entries"], chipr["n_inputs"])
                                 if chipr and chipr.get("status") == "OK" else (f"failed: {chipr.get('error', '')}" if chipr else "")),
                       "replicate_type": "", "warn_line": None, "fail_line": None}
                entry["groups"].append(rec)
                group_rows.append(rec)
            peak_rep[t] = entry
    members_n = {}
    for sm in samples:
        if sm["role"] == "sample":
            members_n[sm["group"]] = members_n.get(sm["group"], 0) + 1
    seen = {g["group"] for g in group_rows}
    for gname, n in members_n.items():
        if gname not in seen:
            group_rows.append({"group": gname, "n": n, "members": ";".join(sm["name"] for sm in samples if sm["group"] == gname), "verdict": "NO_REPLICATE" if n == 1 else "INSUFFICIENT_DATA",
                               "min_pairwise": None, "median_pairwise": None, "note": "a single sample; reproducibility cannot be assessed" if n == 1 else "no bigWig comparison available"})
    findings = list(asm["dataset_findings"]) + [{"scope": "ingest", "message": w} for w in ing.get("warnings", [])]
    if ing.get("broken_symlinks"):
        findings.append({"scope": "ingest", "message": f"{len(ing['broken_symlinks'])} dangling symlink(s) in the peak or bigWig directories were not used; the affected samples lack that evidence."})
    # signal curves
    curves = {}
    if (rdir / "signal_curves.tsv").is_file():
        cdf = pd.read_csv(rdir / "signal_curves.tsv", sep="\t")
        for s, g in cdf.groupby("sample"):
            curves[s] = {"x": [core.jf(math.log10(v)) for v in g["bin_fraction"]], "y": [core.jf(v) for v in g["cum_signal_fraction"]]}
    ctx_out = None
    if ctx:
        ctx_out = {"state_file": Path(ctx["state_file"]).name, "cell": ctx["cell_type_label"],
                   "samples": [{"id": s, "name": label(s), "target": c["target"], "nPeaks": c["n_peaks"], "status": c["status"], "expected": core.jf(c.get("expected_fraction")),
                                "depleted": core.jf(c.get("depleted_fraction")), "enrichment": core.jf(c.get("expected_enrichment")),
                                "detail": "; ".join(c.get("broken", [])) or c.get("reason", "")} for s, c in ctx["samples"].items()]}
    inv = build_inventory(df, members_n, ctx, chipr_ok)
    bins = (rep or {}).get("bins", {})
    if published:
        files = [{"path": "QC_report.md", "note": "Markdown summary"}, {"path": "summary.json", "note": "machine-readable summary"},
                 {"path": "tables/rule_results.tsv", "note": "every rule result"}, {"path": "tables/sample_verdicts.tsv", "note": "verdicts"},
                 {"path": "tables/sample_metrics.tsv", "note": "metrics and metadata of every sample"}, {"path": "tables/assessment.json", "note": "full rule trail per sample"},
                 {"path": "tables/replicates/replicates.json", "note": "replicate analysis"}, {"path": "tables/replicates/replicate_groups.tsv", "note": "replicate group table"},
                 {"path": "tables/replicates/signal_profile.tsv", "note": "signal concentration per sample"}, {"path": "tables/thresholds.used.json", "note": "rule table used"},
                 {"path": "figures/", "note": "static PNG/PDF figures (overview, signal; replicates/ and context/ subfolders)"}]
    else:
        files = [{"path": "report.md", "note": "Markdown summary"}, {"path": "summary.json", "note": "machine-readable summary"},
                 {"path": "rule_results.tsv", "note": "every rule result"}, {"path": "../assessment/verdicts.tsv", "note": "verdicts"},
                 {"path": "../assessment/assessment.json", "note": "full rule trail per sample"}, {"path": "../replicates/replicates.json", "note": "replicate analysis"},
                 {"path": "../replicates/replicate_groups.tsv", "note": "replicate group table"}, {"path": "../replicates/signal_profile.tsv", "note": "signal concentration per sample"},
                 {"path": "../inputs/samples.tsv", "note": "metrics and metadata of every sample"}]
    refs_list = [{"id": k, "title": v, "url": "", "note": ""} for k, v in tpl["references"].items()]
    data = {"meta": {"title": f"Peak-based QC: {ing['layout']['layout']} results", "run": f"{ing['protocol']} · {len(df)} samples", "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                     "version": pc.SKILL_VERSION},
            "verdictOrder": VERDICT_ORDER, "verdictColours": VERDICT_COLOURS, "verdictMeaning": VERDICT_MEANING, "statusColours": STATUS_COLOURS,
            "groupColours": GROUP_COLOURS, "protocols": sorted({s["lk"] for s in samples}), "lineKeys": sorted({s["lk"] for s in samples}),
            "valueLabels": {"role": {"sample": "IP", "control": "control (input/IgG)"}}, "ui": {**UI, "cats": targets},
            "metricDefs": [{"key": k, "label": lab, "unit": u, "cat": c, "dec": d, "hideInTable": h, "desc": DESC.get(k, "")} for k, lab, u, c, d, _, h in keys if any(sm["metrics"].get(k) is not None for sm in samples)],
            "samples": samples, "rules": rule_out, "groups": group_rows, "pairs": {"label": "Spearman rho", "short": "rho", "ids": [], "matrix": [], "order": []}, "pairRows": [],
            "peakRep": peak_rep, "repBins": bins, "curves": curves, "context": ctx_out, "inventory": {"tests": inv}, "invMeaning": INV_MEANING,
            "findings": findings, "grades": doc["evidenceGrades"], "policy": doc["verdictPolicy"], "refs": [], "limitations": LIMITATIONS,
            "methods": {"methods": tpl["methods"], "references": tpl["references"]}, "signalBands": bands,
            "provenance": {"Skill": f"{pc.SKILL_NAME} {pc.SKILL_VERSION}", "Layout": ing["layout"]["layout"], "Protocol": ing["protocol"],
                           "samples.tsv SHA-256": core.file_sha256(inp / "samples.tsv"),
                           "thresholds SHA-256": core.file_sha256(run / "thresholds.used.json") if (run / "thresholds.used.json").is_file() else "bundled"},
            "params": {k: ("none" if v is None else str(v)) for k, v in sorted(params.items())}, "files": files}
    data["refs"] = [{"id": "doc", "title": "Evidence grades and sources are listed per rule; method references are under Method details.", "url": "", "note": ""}]
    return data


def render(run: Path, out: Path, published: bool = False) -> Path:
    data = build_data(run, published)
    return core.render(out, data, ASSETS, "Peak QC", pc.SKILL_NAME, pc.SKILL_VERSION, "dashboard_peak.js", logo=ASSETS / "logo.svg", filename="QC_report.html" if published else "report.html",
                       subtitle=f"{data['provenance']['Protocol']} &middot; ")
