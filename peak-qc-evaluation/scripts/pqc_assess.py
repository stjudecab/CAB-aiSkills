#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: pqc_assess.py
# Description:
# Per-sample QC assessment driven by assets/thresholds.json.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Per-sample QC assessment driven by assets/thresholds.json.

Every rule result records the value, the limit, the evidence grade (A consortium standard, B method
paper, V vendor practice, L CAB lab heuristic, I informational), and a plain-language message. A
sample verdict is derived from the rule results with a fixed, documented policy, and a sample is never
called GOOD when a core rule could not be evaluated.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

if __name__ == "__main__":  # bootstrap the cached skill environment before third-party imports
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from skill_env import bootstrap

    bootstrap()

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pqc_common as pc  # noqa: E402

LEVEL_ORDER = {"PASS": 0, "INFO": 0, "NA": 0, "WARN": 1, "FAIL": 2}
SEVERITY_ORDER = {"critical": 3, "major": 2, "minor": 1, "info": 0}
# Rules that read peak files. A missing peak file leaves these unevaluated; every other rule is a library statistic.
PEAK_BASED_RULES = {"frip", "peaks", "peak_mode", "peak_clustering", "peaks_control", "no_peaks"}
EXPECTED_PEAKS_DEFAULT = {"warnBelow": "q1", "failBelowFractionOfQ1": 0.33}


def num(row: pd.Series | dict, key: str) -> float | None:
    """Return a finite float from a row or None when missing.

    Args:
        row (pd.Series | dict): Row with metric columns.
        key (str): Column name.

    Returns:
        float | None: Value, or None for missing/NaN.
    """
    v = row.get(key) if isinstance(row, dict) else (row[key] if key in row.index else None)
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def level_for(value: float, direction: str, spec: dict) -> str:
    """Compare a value with WARN/FAIL limits.

    Args:
        value (float): Observed value.
        direction (str): 'min' (lower is worse), 'max' (higher is worse) or 'range'.
        spec (dict): Limits: warn, fail (optional), or low/high for 'range'.

    Returns:
        str: 'PASS', 'WARN' or 'FAIL' before the evidence-grade cap is applied.
    """
    if direction == "min":
        if "fail" in spec and value < spec["fail"]:
            return "FAIL"
        if "warn" in spec and value < spec["warn"]:
            return "WARN"
        return "PASS"
    if direction == "max":
        if "fail" in spec and value > spec["fail"]:
            return "FAIL"
        if "warn" in spec and value > spec["warn"]:
            return "WARN"
        return "PASS"
    if direction == "range":
        return "WARN" if value < spec["low"] or value > spec["high"] else "PASS"
    raise ValueError(f"Unknown rule direction '{direction}'.")


def evaluate_rule(rule: dict, row: pd.Series, doc: dict, genome: str | None, extras: dict) -> dict:
    """Evaluate one rule for one sample.

    Args:
        rule (dict): Rule from thresholds.json.
        row (pd.Series): Sample row from samples.tsv.
        doc (dict): Whole thresholds document (for the grade cap).
        genome (str | None): Genome build for genome-specific rules (TSS enrichment).
        extras (dict): Derived values: 'gini_delta' (float|None), 'expected_peaks' (dict|None).

    Returns:
        dict: Result with keys id, title, status ('PASS','WARN','FAIL','INFO','NA'), applicable (bool),
        reason, value, limit, grade, severity, message, remedy, source, core, enrichment.
    """
    aclass = row["assay_class"]
    res = {"id": rule["id"], "title": rule["title"], "status": "NA", "applicable": True, "reason": "", "value": None,
           "limit": None, "grade": "I", "severity": rule.get("severity", "minor"), "message": "", "remedy": rule.get("remedy", ""),
           "source": "", "core": bool(rule.get("core")), "enrichment": bool(rule.get("enrichmentEvidence"))}
    req = rule.get("requiresColumn")
    if req:  # rule only applies to samples whose column has the given value (or any non-empty value)
        have = row.get(req["column"])
        have = "" if have is None or (isinstance(have, float) and math.isnan(have)) else str(have)
        if (req.get("notEmpty") and have == "") or ("equals" in req and have != req["equals"]):
            res.update(applicable=False, reason=f"only evaluated when {req['column']} {'is set' if req.get('notEmpty') else 'is ' + str(req['equals'])}")
            return res
    if "appliesTo" in rule and aclass not in rule["appliesTo"]:
        res.update(applicable=False, reason=f"not applicable to {aclass}")
        return res
    if "notApplicable" in rule and aclass in rule["notApplicable"]:
        res.update(applicable=False, reason=rule["notApplicable"][aclass])
        return res
    if "perGenome" in rule:
        if not genome:
            res.update(reason="genome build not provided (--genome); TSS-enrichment limits are genome specific")
            return res
        spec = rule["perGenome"].get(genome)
        if spec is None:
            res.update(reason=f"no ENCODE TSS-enrichment limits bundled for genome '{genome}'")
            return res
    else:
        per = rule.get("perAssay", {})
        spec = per.get(aclass, per.get("default"))
        if spec is None:
            res.update(applicable=False, reason=f"rule has no limits for {aclass}")
            return res
    res["grade"], res["source"] = spec["grade"], spec["source"]
    metric = rule["metric"]
    if metric == "gini_delta_vs_control":
        value = extras.get("gini_delta")
        if value is None:
            res["reason"] = extras.get("gini_reason", "needs a bigWig for the sample and a resolvable control")
            return res
    else:
        value = num(row, metric)
    if value is None or (isinstance(value, float) and math.isnan(value)):
        res["reason"] = f"'{metric}' is not available (missing or undefined, for example an all-zero signal) in the source data"
        return res
    res["value"] = value
    ep = extras.get("expected_peaks")
    spec_use = dict(spec)
    if rule["id"] == "peaks" and ep:
        q1 = ep["q1"]
        spec_use = {"warn": q1, "fail": q1 * extras["expected_peaks_cfg"]["failBelowFractionOfQ1"], "grade": spec["grade"]}
        res["source"] = f"expected peak count for this antigen supplied by the user (Q1={q1:g}); {spec['source']}"
    level = level_for(value, rule["direction"], spec_use)
    # Severity escalation (critical depth limit).
    if level == "FAIL" and "critical" in spec_use and value < spec_use["critical"]:
        res["severity"] = "critical"
    if rule["id"] == "crosscorr":
        nsc = num(row, "nsc")
        if level == "PASS" and nsc is not None and nsc < spec["secondaryWarn"]:
            level = "WARN"
        res["secondary"] = "n/a" if nsc is None else f"{nsc:.2f}"
    capped = doc["failCap"][spec["grade"]]
    if LEVEL_ORDER.get(level, 0) > LEVEL_ORDER.get(capped, 0):
        level = capped
    res["status"] = level if level != "PASS" else "PASS"
    limit_key = "fail" if level == "FAIL" and "fail" in spec_use else "warn" if "warn" in spec_use else None
    if rule["direction"] == "range":
        res["limit"] = f"{spec_use['low']:g}-{spec_use['high']:g}"
    else:
        res["limit"] = spec_use.get(limit_key) if limit_key else spec_use.get("warn")
    fmt = {"value": value, "limit": res["limit"] if res["limit"] is not None else float("nan"), "grade": spec["grade"],
           "context": row.get("frip_context", ""), "secondary": res.get("secondary", ""),
           "low": spec_use.get("low", 0), "high": spec_use.get("high", 0), "fail": spec_use.get("fail", 0), "warn": spec_use.get("warn", 0),
           "expected": row.get("peak_mode_expected", ""), "observed": row.get("peak_type") or "none",
           "called": row.get("peak_modes_called") or "none", "missing": row.get("peak_modes_missing") or "none"}
    try:
        res["message"] = rule["message"].format(**fmt)
    except (KeyError, ValueError):
        res["message"] = rule["message"]
    return res


def resolve_control(row: pd.Series, df: pd.DataFrame) -> tuple[str | None, str]:
    """Find the control sample that belongs to an IP sample.

    Order: explicit 'control_sample'; otherwise the single control with the same condition; otherwise the
    only control in the dataset. Anything else is unresolved. The method used is returned so reports never
    present an inferred pairing as a fact.

    Args:
        row (pd.Series): IP sample row.
        df (pd.DataFrame): All samples.

    Returns:
        tuple[str | None, str]: (control sample name or None, method description).
    """
    names = set(df["sample"])
    explicit = str(row.get("control_sample") or "").strip()
    if explicit and explicit.lower() not in {"nan", "na"}:
        if explicit in names:
            return explicit, "explicit (sample sheet or pipeline table)"
        return None, f"declared control '{explicit}' is not among the samples"
    ctrls = df[df["is_control"].astype(bool)]
    same = ctrls[ctrls["condition"] == row["condition"]]
    if len(same) == 1:
        return same.iloc[0]["sample"], "inferred: the only control with the same condition label"
    if len(ctrls) == 1:
        return ctrls.iloc[0]["sample"], "inferred: the only control in the dataset"
    return None, "unresolved: no explicit control and no unique control for this condition"


def verdict_from(results: list[dict], doc: dict, is_control: bool = False) -> tuple[str, str]:
    """Derive a sample verdict from rule results.

    Args:
        results (list[dict]): Rule results for one sample.
        doc (dict): thresholds document.
        is_control (bool): For input/IgG samples enrichment is not a core requirement (the aim is its absence).

    Returns:
        tuple[str, str]: (verdict, basis). Verdict is POOR, CAUTION, ACCEPTABLE, GOOD or INCONCLUSIVE; basis
        explains the decision in one sentence.
    """
    fails = [r for r in results if r["status"] == "FAIL"]
    warns = [r for r in results if r["status"] == "WARN"]
    critical = [r for r in fails if r["severity"] == "critical"]
    core_ids = set(doc["coreRules"]) - ({"enrichment"} if is_control else set())
    applicable = [r for r in results if r["applicable"]]
    core_missing = []
    for cid in core_ids:
        if cid == "enrichment":
            if not any(r["enrichment"] and r["status"] in {"PASS", "WARN", "FAIL"} for r in applicable):
                core_missing.append("an enrichment measure (FRiP, peak count, TSS enrichment or signal concentration)")
        else:
            rs = [r for r in applicable if r["id"] == cid]
            if rs and rs[0]["status"] == "NA":
                core_missing.append(rs[0]["title"])
    if critical or len(fails) >= 2:
        v, basis = "POOR", f"{len(fails)} failing rule(s)" + (" including a critical one" if critical else "")
    elif len(fails) == 1 or len(warns) >= 3:
        v, basis = "CAUTION", f"{len(fails)} failing and {len(warns)} warning rule(s)"
    elif warns:
        v, basis = "ACCEPTABLE", f"{len(warns)} warning rule(s), no failures"
    else:
        v, basis = "GOOD", "all evaluated rules passed"
    if v in {"GOOD", "ACCEPTABLE"} and core_missing:
        return "INCONCLUSIVE", f"provisional {v}; could not evaluate: {', '.join(core_missing)}"
    return v, basis


def peak_file_integrity(results: list[dict], n_peak_files, peaks_any=None) -> dict | None:
    """Judge whether a missing peak file is a serious integrity problem, using the library statistics as the reference.

    A sample with no peak file in an otherwise complete report is unusual: the report normally writes peaks for every
    library. When the other statistics (depth, duplication, mapping, mito, fragment length, TSS, NRF, PBC, ...) are in
    the expected ranges, the library is probably fine and the peak-calling step (or the move or deletion of its output)
    is the suspect. When those statistics are also off, the library is suspect too.

    A sample without a peak file whose summary table records a peak count (including 0) is not missing anything: the
    pipeline delivers only non-empty HiQ filtered peak files, so a legitimate 0 peaks after the blacklist filter has
    no file. Such a sample is graded with its recorded count.

    Args:
        results (list[dict]): Rule results of one sample.
        n_peak_files: Number of recognised peak files for the sample (None when no peak directory was given).
        peaks_any: Largest known HiQ peak count of the sample from files or the summary table (None when unknown).

    Returns:
        dict | None: None when peak files are present, a peak count is recorded, or files were not checked; otherwise
        peak_files_missing, other_metrics_in_range, n_other_evaluated and other_flags.
    """
    if n_peak_files is None or pd.isna(n_peak_files) or float(n_peak_files) != 0:
        return None
    if peaks_any is not None and not pd.isna(peaks_any):
        return None
    others = [r for r in results if r["applicable"] and r["id"] not in PEAK_BASED_RULES]
    evaluated = [r for r in others if r["status"] in {"PASS", "WARN", "FAIL"}]
    flags = [r["title"] for r in evaluated if r["status"] in {"WARN", "FAIL"}]
    return {"peak_files_missing": True, "other_metrics_in_range": bool(evaluated) and not flags,
            "n_other_evaluated": len(evaluated), "other_flags": flags}


def add_integrity_findings(out: dict) -> None:
    """Add a SERIOUS dataset finding for every sample whose peak files are missing.

    Args:
        out (dict): Assessment under construction (modified in place).
    """
    for s, v in out["samples"].items():
        integ = v.get("integrity")
        if not integ:
            continue
        if integ["other_metrics_in_range"]:
            msg = (f"SERIOUS: no peak file for {s}, while its other evaluated statistics ({integ['n_other_evaluated']} rules) are within the expected ranges. "
                   "An otherwise normal library without peaks points to a failed or incomplete peak-calling step (for example a job killed by the scheduler "
                   "memory limit, or an empty intermediate file) or to peak outputs that were moved or deleted, not to the library itself. "
                   "Check the pipeline logs and the Peaks directory before re-preparing or re-sequencing the library.")
        else:
            msg = (f"SERIOUS: no peak file for {s}, and other statistics are also outside the expected ranges ({'; '.join(integ['other_flags'])}). "
                   "Investigate the library and the peak-calling step; the peak-based rules could not be evaluated.")
        out["dataset_findings"].append({"scope": f"sample {s}", "rule": "peak_files_missing", "severity": "SERIOUS", "n": 1, "of": 1, "message": msg})


def assess(df: pd.DataFrame, doc: dict, genome: str | None, signal: pd.DataFrame | None, expected_peaks: pd.DataFrame | None) -> dict:
    """Assess every sample and compute peer-group findings.

    Args:
        df (pd.DataFrame): samples.tsv content.
        doc (dict): thresholds document.
        genome (str | None): Genome build for TSS-enrichment limits.
        signal (pd.DataFrame | None): Per-sample signal profile (columns sample, gini, top1_share, sip).
        expected_peaks (pd.DataFrame | None): Optional table antigen, q1, median, q3.

    Returns:
        dict: {'samples': {name: {...}}, 'dataset_findings': [...], 'peer_findings': [...]}.
    """
    if "excluded_by_user" in df.columns:
        df = df[~df["excluded_by_user"].astype(bool)].reset_index(drop=True)
    sig = signal.set_index("sample") if signal is not None and len(signal) else None
    if sig is not None:
        df = df.merge(signal[["sample", "gini", "top1_share", "sip"]], on="sample", how="left")
    exp = None
    if expected_peaks is not None:
        exp = {str(r["antigen"]).lower(): {"q1": float(r["q1"]), "median": float(r.get("median", "nan")), "q3": float(r.get("q3", "nan"))} for _, r in expected_peaks.iterrows()}
    out: dict = {"samples": {}, "dataset_findings": [], "peer_findings": []}
    for _, row in df.iterrows():
        s = row["sample"]
        extras: dict = {"expected_peaks_cfg": {**EXPECTED_PEAKS_DEFAULT, **doc.get("expectedPeakCounts", {})}}
        ctrl, how = (None, "not a control-paired rule") if bool(row["is_control"]) else resolve_control(row, df)
        if exp and str(row["target"]).lower() in exp:
            extras["expected_peaks"] = exp[str(row["target"]).lower()]
        if sig is not None and s in sig.index and not bool(row["is_control"]):
            if ctrl is not None and ctrl in sig.index:
                extras["gini_delta"] = float(sig.loc[s, "gini"] - sig.loc[ctrl, "gini"])
            else:
                extras["gini_reason"] = f"control not resolvable ({how})"
        elif sig is None or s not in sig.index:
            extras["gini_reason"] = "no bigWig signal profile for this sample"
        results = [evaluate_rule(rule, row, doc, genome, extras) for rule in doc["rules"]]
        # Rules that only make sense for IP samples must not run on controls and vice versa.
        if bool(row["is_control"]):
            results = [r for r in results if r["id"] != "signal_concentration"]
        verdict, basis = verdict_from(results, doc, bool(row["is_control"]))
        integrity = peak_file_integrity(results, row.get("n_peak_files"), row.get("peaks_any"))
        if integrity:  # a sample with no peak file cannot be graded as good, whatever its other statistics say
            verdict = "INCONCLUSIVE"
            basis = "SERIOUS: no peak file for this sample; see the integrity finding"
        issues = sorted([r for r in results if r["status"] in {"WARN", "FAIL"}],
                        key=lambda r: (-LEVEL_ORDER[r["status"]], -SEVERITY_ORDER[r["severity"]]))
        n_app = sum(1 for r in results if r["applicable"])
        n_eval = sum(1 for r in results if r["applicable"] and r["status"] in {"PASS", "WARN", "FAIL"})
        out["samples"][s] = {"verdict": verdict, "basis": basis, "role": "control" if bool(row["is_control"]) else "IP",
                             "target": row["target"], "condition": row["condition"], "assay_class": row["assay_class"],
                             "resolved_control": ctrl, "control_resolution": how, "rules": results, "issues": issues,
                             "evaluated": n_eval, "applicable": n_app, "integrity": integrity,
                             "unevaluated": [{"id": r["id"], "title": r["title"], "reason": r["reason"]} for r in results if r["applicable"] and r["status"] == "NA"]}
    add_peer_findings(df, doc, out)
    add_control_dependencies(df, out)
    add_control_dependent_calls(df, doc, out)
    add_integrity_findings(out)
    add_dataset_findings(df, doc, out)
    add_unevaluated_findings(df, out)
    return out


def add_unevaluated_findings(df: pd.DataFrame, out: dict) -> None:
    """Flag samples for which no rule could be evaluated and name the likely cause.

    A sample with zero evaluated rules is not a quality statement, it is a configuration or input problem (most often an
    unresolved target class from the sample sheet, or missing metrics). Without this finding the report only shows
    INCONCLUSIVE, which looks like a data problem.

    Args:
        df (pd.DataFrame): Samples.
        out (dict): Assessment under construction (modified in place).
    """
    dead = [s for s, v in out["samples"].items() if v["evaluated"] == 0]
    if not dead:
        return
    cls = df.set_index("sample")["target_class"].to_dict()
    unresolved = [s for s in dead if str(cls.get(s, "unknown")).lower() in {"unknown", ""}]
    msg = f"No rule could be evaluated for {len(dead)} of {len(df)} samples ({', '.join(dead[:6])}{'...' if len(dead) > 6 else ''})."
    if unresolved:
        msg += (f" {len(unresolved)} of them have target_class 'unknown', so no rule set applies. Check the target and target_class columns of the sample "
                "sheet (leave target_class blank to derive it from the target) and rerun.")
    else:
        msg += " Check that the metrics table has the depth, alignment and duplication columns and that the protocol is right."
    out["dataset_findings"].append({"scope": "whole dataset", "rule": "no_rules_evaluated", "n": len(dead), "of": len(df), "message": msg})


def add_peer_findings(df: pd.DataFrame, doc: dict, out: dict) -> None:
    """Compare each sample with its replicate group (peers) and record outliers.

    A peer outlier is a robust-z outlier (n>=3) or a large fold difference (n==2). Only the direction that
    indicates a quality problem lowers a verdict: low depth, low peak count, low FRiP. A high peak-count outlier
    is reported as WARN because it often reflects noisy calls. With two replicates the report states that the
    odd one out cannot be identified from these metrics alone.

    Args:
        df (pd.DataFrame): Samples.
        doc (dict): thresholds document.
        out (dict): Assessment under construction (modified in place).
    """
    cfg = doc["groupRules"]
    for gname, g in df[~df["is_control"].astype(bool)].groupby("replicate_group"):
        names = g["sample"].tolist()
        if len(names) < 2:
            continue
        for metric in cfg["withinGroupOutlier"]["metrics"]:
            raw = metric.replace("log10_", "")
            vals = {n: num(g[g["sample"] == n].iloc[0], raw) for n in names}
            vals = {n: v for n, v in vals.items() if v is not None and (v > 0 or not metric.startswith("log10_"))}
            if len(vals) < 2:
                continue
            tr = {n: (math.log10(v) if metric.startswith("log10_") else v) for n, v in vals.items()}
            if len(tr) >= cfg["withinGroupOutlier"]["minGroupSize"]:
                z = dict(zip(tr.keys(), pc.robust_z(tr.values())))
                for n, zv in z.items():
                    if abs(zv) > cfg["withinGroupOutlier"]["madZ"]:
                        low = zv < 0
                        counts = raw in {"peaks_primary"}
                        if low or counts:
                            msg = f"{raw} = {vals[n]:g} is {'unusually low' if low else 'unusually high'} among its {len(vals)} replicates (robust z = {zv:+.1f}; median-absolute-deviation rule)."
                            out["peer_findings"].append({"sample": n, "group": gname, "metric": raw, "status": "WARN", "grade": "L", "message": msg, "remedy": "Compare this sample with the replicates in the browser and in the signal-correlation analysis before excluding it."})
            else:
                a, b = list(vals.items())
                hi, lo = (a, b) if a[1] >= b[1] else (b, a)
                fold = hi[1] / lo[1] if lo[1] > 0 else float("inf")
                limit = cfg["pairFoldDifference"]["peaks"] if raw == "peaks_primary" else cfg["pairFoldDifference"]["depth"] if raw == "usable_fragments" else None
                if limit and fold > limit:
                    msg = f"the two replicates differ {fold:.1f}-fold in {raw} ({a[0]}: {a[1]:g}; {b[0]}: {b[1]:g}). With two replicates these metrics cannot say which one is atypical."
                    for n in (a[0], b[0]):
                        out["peer_findings"].append({"sample": n, "group": gname, "metric": raw, "status": "WARN", "grade": "L", "message": msg, "remedy": "A third replicate or an independent check at known target loci is needed to adjudicate."})
    for f in out["peer_findings"]:
        entry = out["samples"].get(f["sample"])
        if entry is not None:
            entry["issues"].append({"id": f"peer_{f['metric']}", "title": "Differs from replicates", "status": f["status"], "grade": f["grade"], "severity": "minor",
                                    "message": f["message"], "remedy": f["remedy"], "value": None, "limit": None, "source": "peer comparison within replicate group", "applicable": True})
            entry["rules"].append({**entry["issues"][-1], "core": False, "enrichment": False, "reason": ""})
            entry["verdict"], entry["basis"] = verdict_from(entry["rules"], doc, entry["role"] == "control")


def add_control_dependencies(df: pd.DataFrame, out: dict) -> None:
    """Propagate a poor control verdict to the IP samples that depend on it.

    Args:
        df (pd.DataFrame): Samples.
        out (dict): Assessment under construction (modified in place).
    """
    for s, e in out["samples"].items():
        c = e.get("resolved_control")
        if e["role"] == "IP" and c and out["samples"].get(c, {}).get("verdict") in {"POOR", "CAUTION"}:
            e["issues"].append({"id": "control_quality", "title": "Matched control is weak", "status": "INFO", "grade": "L", "severity": "minor",
                                "message": f"The matched control {c} is rated {out['samples'][c]['verdict']} ({e['control_resolution']}). Control-paired peak calls and any IP-versus-input contrast inherit that weakness.",
                                "remedy": "Compare the control-paired and no-control peak sets; prefer a different control if one exists.", "value": None, "limit": None,
                                "source": "dependency on control QC", "applicable": True})


def add_control_dependent_calls(df: pd.DataFrame, doc: dict, out: dict) -> None:
    """Note when a broad-domain target's peak count depends strongly on the control used for calling.

    A broad mark called with a control-paired model often shows many narrow calls that cluster inside the broad domain,
    while the no-control call set is sparse (or the reverse). The result is informative, not a verdict: the note says
    which call to re-make in broad mode and which control comparison to inspect.

    Args:
        df (pd.DataFrame): Samples.
        doc (dict): thresholds document (groupRules.controlDependentCalls gives the ratio limits).
        out (dict): Assessment under construction (modified in place).
    """
    spec = doc.get("groupRules", {}).get("controlDependentCalls", {"ratioLow": 0.2, "ratioHigh": 5.0, "grade": "L"})
    for _, row in df.iterrows():
        s = row["sample"]
        if bool(row["is_control"]) or row.get("peak_mode_expected") != "broad" or s not in out["samples"]:
            continue
        ratio = row.get("ctrl_noc_peak_ratio")
        ratio = None if ratio is None or (isinstance(ratio, float) and math.isnan(ratio)) else float(ratio)
        if ratio is None or spec["ratioLow"] <= ratio <= spec["ratioHigh"]:
            continue
        direction = "more" if ratio > 1 else "fewer"
        fold = ratio if ratio > 1 else 1 / ratio
        out["samples"][s]["issues"].append({
            "id": "control_dependent_calls", "title": "Peak count depends on the control used for calling", "status": "INFO", "grade": spec["grade"],
            "severity": "minor", "value": ratio, "limit": f"{spec['ratioLow']:g}-{spec['ratioHigh']:g}", "source": "Lab observation (H3K36me3, IgG-controlled versus no-control calls); provisional",
            "applicable": True, "remedy": "Re-call the target in broad mode (MACS2 --broad, or the lab's broad setting) with and without the control and compare the two broad sets with the narrow ones before deciding which control is right.",
            "message": f"The control-paired call set has {fold:.1f}-fold {direction} peaks than the no-control set ({int(row['peaks_ctrl'])} versus {int(row['peaks_noc'])}). For a broad mark this is the typical signature of narrow calls tiling broad domains under one control and missing them under the other.",
        })


def add_dataset_findings(df: pd.DataFrame, doc: dict, out: dict) -> None:
    """Detect issues shared by most samples of a target, which point to the design rather than single libraries.

    Args:
        df (pd.DataFrame): Samples.
        doc (dict): thresholds document.
        out (dict): Assessment under construction (modified in place).
    """
    frac = doc["groupRules"]["systematicFraction"]
    ip = df[~df["is_control"].astype(bool)]
    for target, g in ip.groupby("target"):
        if len(g) < 3:
            continue
        counts: dict[str, list[str]] = {}
        for s in g["sample"]:
            for r in out["samples"][s]["rules"]:
                if r["status"] in {"WARN", "FAIL"} and not r["id"].startswith(("peer_", "replicate_")):
                    counts.setdefault(r["id"], []).append(s)
        for rid, members in counts.items():
            if len(members) / len(g) >= frac:
                title = next(r["title"] for r in out["samples"][members[0]]["rules"] if r["id"] == rid)
                out["dataset_findings"].append({"scope": f"target {target}", "rule": rid, "n": len(members), "of": len(g),
                                                "message": f"{len(members)} of {len(g)} {target} samples flag '{title}'. When most samples of one target share a flag the cause is more likely the protocol, the sequencing allocation, or an over-strict rule for this target than {len(members)} independent library failures."})
    all_ip = ip
    if len(all_ip) >= 4:
        for rid in {"depth", "duplication", "mapping"}:
            members = [s for s in all_ip["sample"] if any(r["id"] == rid and r["status"] in {"WARN", "FAIL"} for r in out["samples"][s]["rules"])]
            if len(members) / len(all_ip) >= frac:
                out["dataset_findings"].append({"scope": "whole dataset", "rule": rid, "n": len(members), "of": len(all_ip),
                                                "message": f"{len(members)} of {len(all_ip)} IP samples flag '{rid}'. A dataset-wide flag points to a batch-level cause (sequencing run, library prep, reference or the report itself)."})


def apply_replicate_findings(assessment: dict, replicates: dict, doc: dict) -> None:
    """Add replicate-reproducibility findings to the sample assessments and recompute verdicts.

    An outlier replicate gets a FAIL when its mean Spearman to peers is below 'outlierFailBelow', otherwise a WARN.
    Members of a DISCORDANT group receive a WARN (with two replicates the odd one cannot be named). MODERATE and
    CONCORDANT groups add nothing to the verdict.

    Args:
        assessment (dict): Assessment from assess() (modified in place).
        replicates (dict): Parsed replicates.json.
        doc (dict): thresholds document.
    """
    cfg = doc["replicates"]
    fail_below = cfg.get("outlierFailBelow", 0.25)
    for tname, tinfo in replicates.get("targets", {}).items():
        for gname, g in tinfo["groups"].items():
            flagged = {o["sample"]: o for o in g.get("outliers", [])}
            for s in g.get("members", []):
                e = assessment["samples"].get(s)
                if e is None:
                    continue
                issue = None
                if s in flagged:
                    o = flagged[s]
                    status = "FAIL" if o["mean_r_to_peers"] < fail_below else "WARN"
                    issue = {"id": "replicate_outlier", "title": "Replicate outlier", "status": status, "grade": "L", "severity": "major",
                             "message": f"Disagrees with its {len(g['members']) - 1} replicate(s) in {gname}: mean Spearman to peers {o['mean_r_to_peers']:.2f} versus {o['median_r_among_others']:.2f} among the others (flagged in: {', '.join(o['bin_sets'])}).",
                             "remedy": "Check this sample at positive-control loci in the browser; if it is not enriched, exclude it from replicate-based conclusions."}
                elif g.get("verdict") == "DISCORDANT":
                    issue = {"id": "replicate_discordant", "title": "Replicates are discordant", "status": "WARN", "grade": "L", "severity": "major",
                             "message": f"The replicates of {gname} are discordant (median Spearman {g['median_r']:.2f}, {g['primary_bin_set']}); with {len(g['members'])} replicates the atypical one cannot be identified from these metrics.",
                             "remedy": "Add a replicate or check known target loci to decide which sample to trust."}
                if issue:
                    issue.update({"value": g.get("median_r"), "limit": cfg["spearmanBands"]["moderate"], "source": "replicate signal correlation (pqc_replicates.py)", "applicable": True})
                    e["issues"].insert(0 if issue["status"] == "FAIL" else len(e["issues"]), issue)
                    e["rules"].append({**issue, "core": False, "enrichment": False, "reason": ""})
                    e["verdict"], e["basis"] = verdict_from(e["rules"], doc, e["role"] == "control")
        for gname, g in tinfo["groups"].items():
            for s in g.get("members", []):
                if s in assessment["samples"]:
                    assessment["samples"][s]["replicate_group_verdict"] = g.get("verdict")


def apply_context_findings(assessment: dict, context: dict, doc: dict) -> None:
    """Add chromatin-context results to the sample assessments and recompute verdicts.

    A PASS counts as enrichment evidence (peaks sit where the target should be); WARN and FAIL are lab-heuristic findings
    (grade L) and can lower the verdict.

    Args:
        assessment (dict): Assessment from assess() (modified in place).
        context (dict): Parsed context.json.
        doc (dict): thresholds document.
    """
    cell = context.get("cell_type_label", "unspecified")
    for s, c in context.get("samples", {}).items():
        e = assessment["samples"].get(s)
        if e is None or c.get("status") in (None, "NA"):
            continue
        base = {"id": "chromatin_context", "title": "Chromatin-state geography of peaks", "grade": "L", "severity": "major", "core": False,
                "enrichment": c["status"] == "PASS", "applicable": True, "reason": "", "value": c.get("expected_fraction"), "limit": doc["context"]["expectedFractionMin"],
                "source": doc["context"]["source"], "remedy": "Confirm the cell type of the state model, the antibody specificity, and look at positive-control loci."}
        if c["status"] == "PASS":
            e["rules"].append({**base, "status": "PASS", "message": f"{100 * c['expected_fraction']:.0f}% of peaks in the states expected for {e['target']} in {cell}."})
        else:
            msg = f"Peak geography does not match what {e['target']} should show in {cell}: " + "; ".join(c.get("broken", [])) + "."
            issue = {**base, "status": c["status"], "message": msg}
            e["rules"].append(issue)
            e["issues"].append(issue)
            e["issues"].sort(key=lambda r: (-LEVEL_ORDER.get(r["status"], 0), -SEVERITY_ORDER.get(r.get("severity", "minor"), 0)))
        e["verdict"], e["basis"] = verdict_from(e["rules"], doc, e["role"] == "control")


def verdicts_table(assessment: dict) -> pd.DataFrame:
    """Flatten the assessment into one row per sample.

    Args:
        assessment (dict): Output of assess().

    Returns:
        pd.DataFrame: Columns sample, role, target, condition, verdict, basis, n_fail, n_warn, evaluated, applicable, top_issue.
    """
    rows = []
    for s, e in assessment["samples"].items():
        top = e["issues"][0]["message"] if e["issues"] else ""
        rows.append({"sample": s, "role": e["role"], "target": e["target"], "condition": e["condition"], "verdict": e["verdict"],
                     "basis": e["basis"], "n_fail": sum(1 for i in e["issues"] if i["status"] == "FAIL"),
                     "n_warn": sum(1 for i in e["issues"] if i["status"] == "WARN"), "evaluated": e["evaluated"],
                     "applicable": e["applicable"], "top_issue": top})
    return pd.DataFrame(rows)


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Args:
        argv (list[str] | None): Argument list; defaults to sys.argv[1:].

    Returns:
        int: Exit status (0 on success).
    """
    ap = argparse.ArgumentParser(description="Assess per-sample QC from samples.tsv with the rule table.")
    ap.add_argument("--samples", type=Path, required=True, help="samples.tsv from pqc_inputs.py")
    ap.add_argument("--outDir", type=Path, required=True)
    ap.add_argument("--thresholds", type=Path, help="Override assets/thresholds.json")
    ap.add_argument("--genome", help="Genome build for TSS-enrichment limits (hg19, hg38, mm9, mm10).")
    ap.add_argument("--signalProfile", type=Path, help="signal_profile.tsv from pqc_replicates.py")
    ap.add_argument("--replicates", type=Path, help="replicates.json from pqc_replicates.py; adds outlier and discordance findings.")
    ap.add_argument("--context", type=Path, help="context.json from pqc_context.py")
    ap.add_argument("--expectedPeakCounts", type=Path, help="TSV with columns antigen,q1[,median,q3] to replace the generic peak-count floor.")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)
    log = pc.get_logger("pqc_assess", args.verbose)
    df = pd.read_csv(args.samples, sep="\t", na_values=["NA"], keep_default_na=False, dtype={"is_control": bool, "control_sample": str})
    df["control_sample"] = df["control_sample"].fillna("")
    sig = pd.read_csv(args.signalProfile, sep="\t") if args.signalProfile else None
    expected = pd.read_csv(args.expectedPeakCounts, sep="\t") if args.expectedPeakCounts else None
    doc = pc.load_thresholds(args.thresholds)
    result = assess(df, doc, args.genome, sig, expected)
    if args.replicates:
        apply_replicate_findings(result, pc.load_json(args.replicates), doc)
    if args.context:
        apply_context_findings(result, pc.load_json(args.context), doc)
    args.outDir.mkdir(parents=True, exist_ok=True)
    pc.write_json(args.outDir / "assessment.json", result)
    table = verdicts_table(result)
    table.to_csv(args.outDir / "verdicts.tsv", sep="\t", index=False)
    log.info("Verdicts: %s", table["verdict"].value_counts().to_dict())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
