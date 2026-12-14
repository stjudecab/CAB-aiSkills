#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: mqc_assess.py
# Description:
# Rule engine and verdict policy.
#########################################################################
"""Rule engine and verdict policy for methylation-qc-evaluation (same policy as peak- and expression-qc-evaluation).

Grade V lines are capped at WARN, grade I never changes a verdict, and a core rule that cannot be evaluated gives INCONCLUSIVE.
Rules apply per PROTOCOL and SCOPE from the reviewed sample sheet; protocol overrides replace warn/fail lines.
TAPS and Illumina 5-base convert modified cytosines: their non-CpG level is a false-positive background
(``background_noncpg``), conversion is judged only on a CpG-methylated control (``ctrl_meth``), and a sample without one
is capped at ACCEPTABLE.
"""

from __future__ import annotations

import math

import pandas as pd

from mqc_common import is_missing

# chemistries that convert modified cytosines (unmodified C stays C): non-CpG calls cannot show conversion
DIRECT_PROTOCOLS = ("taps", "5base")
MODC_UNVERIFIED = ("No judged CpG-methylated control: conversion of modified cytosines is unverified for this chemistry "
                   "(non-CpG cytosines cannot show it). Verdict capped at ACCEPTABLE.")


def effective_rule(rule: dict, protocol: str) -> dict:
    """Rule with the protocol override (lines and line grades) applied."""
    ov = rule.get("protocolOverrides", {}).get(protocol)
    if not ov:
        return rule
    r = {**rule, **{k: v for k, v in ov.items() if k in ("warn", "fail", "critical")}}
    r["lineGrades"] = {**rule.get("lineGrades", {}), **ov.get("lineGrades", {})}
    if ov.get("note"):
        r["source"] = rule["source"] + " Protocol note (" + protocol + "): " + ov["note"]
    return r


def applies(rule: dict, protocol: str, scope: str) -> bool:
    a = rule.get("applies", {})
    return protocol in a.get("protocol", [protocol]) and scope in a.get("scope", [scope])


def crossed(value: float, line, direction: str) -> bool:
    if line is None:
        return False
    return value < line if direction == "min" else value > line


def line_grade(rule: dict, line: str) -> str:
    return rule.get("lineGrades", {}).get(line, rule["grade"])


def cap_result(result: dict, failcap: dict, grade: str) -> dict:
    cap = failcap.get(grade)
    if cap == "WARN" and result["status"] == "FAIL":
        result["status"] = "WARN"
        result["critical"] = False
        result["message"] += f" (capped at WARN: grade {grade} evidence)"
    if cap == "INFO" and result["status"] in ("WARN", "FAIL", "PASS"):
        result["status"] = "INFO"
    return result


def judge(rule: dict, value, failcap: dict, extra: dict | None = None) -> dict:
    """Evaluate one rule on one value. Status PASS, WARN, FAIL, INFO or NA (``missing`` tells absent evidence from not applicable)."""
    extra = extra or {}
    result = {"rule": rule["id"], "title": rule["title"], "severity": rule["severity"], "core": rule.get("core", False),
              "grade": rule["grade"], "source": rule["source"], "remedy": rule.get("remedy", ""), "value": value,
              "limit": None, "status": "NA", "message": "", "missing": False, "critical": False}
    if is_missing(value):
        result["missing"] = True
        result["message"] = "Metric not available."
        return result
    if rule["direction"] == "range":
        lo, hi = extra.get("low", rule.get("warnLow")), extra.get("high", rule.get("warnHigh"))
        out = (lo is not None and value < lo) or (hi is not None and value > hi)
        result["limit"] = f"{lo:g}-{hi:g}%"
        result["status"] = "WARN" if out else "PASS"
        result["message"] = rule["message"].format(value=value, limit=result["limit"]) if out else f"{value:.1f}% is inside {result['limit']}."
        return cap_result(result, failcap, rule["grade"])
    warn, fail, crit = rule.get("warn"), rule.get("fail"), rule.get("critical")
    if warn is None and fail is None:
        result["status"] = "INFO"
        result["message"] = rule["message"].format(value=value, limit=float("nan"), **extra)
        return result
    name, status, limit = ("warn" if warn is not None else "fail"), "PASS", (warn if warn is not None else fail)
    if crit is not None and crossed(value, crit, rule["direction"]):
        name, status, limit, result["critical"] = "critical", "FAIL", crit, True
    elif fail is not None and crossed(value, fail, rule["direction"]):
        name, status, limit = "fail", "FAIL", fail
    elif warn is not None and crossed(value, warn, rule["direction"]):
        name, status, limit = "warn", "WARN", warn
    result["status"], result["limit"], result["grade"] = status, limit, line_grade(rule, name)
    result["message"] = rule["message"].format(value=value, limit=limit, **extra)
    return cap_result(result, failcap, result["grade"])


def verdict(results: list[dict]) -> tuple[str, dict]:
    fails = [r for r in results if r["status"] == "FAIL"]
    warns = [r for r in results if r["status"] == "WARN"]
    critical = any(r["severity"] == "critical" for r in fails) or any(r.get("critical") for r in fails)
    core_missing = [r["rule"] for r in results if r["core"] and r["status"] == "NA" and r["missing"]]
    counts = {"fail": len(fails), "warn": len(warns), "core_missing": core_missing}
    if not results:
        return "INCONCLUSIVE", counts
    if critical or len(fails) >= 2:
        return "POOR", counts
    if len(fails) == 1:
        return "CAUTION", counts
    if core_missing:
        return "INCONCLUSIVE", counts
    if len(warns) >= 3:
        return "CAUTION", counts
    if warns:
        return "ACCEPTABLE", counts
    return "GOOD", counts


def evaluate_samples(vals: pd.DataFrame, sheet: pd.DataFrame, rules_doc: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Rule results and verdicts for every sample (sample- and group-scope rules; group metric already per sample)."""
    failcap = rules_doc["failCap"]
    rows, long_rows = [], []
    for s in vals.index:
        proto, scope = sheet.loc[s, "PROTOCOL"], sheet.loc[s, "SCOPE"]
        results = []
        control_library = sheet.loc[s, "ROLE"] == "control_library"
        for base in rules_doc["rules"]:
            if not applies(base, proto, scope):
                continue
            info_only = control_library and not base["id"].startswith("ctrl_")  # judged on controls only; library rules shown for information
            rule = effective_rule(base, proto)
            value = vals.loc[s, rule["metric"]] if rule["metric"] in vals.columns else float("nan")
            extra = {}
            if rule["id"] in ("conversion_noncpg", "background_noncpg"):
                if sheet.loc[s, "CH_METHYLATION_EXPECTED"] == "yes":
                    continue
                extra["conv"] = 100.0 - value if not is_missing(value) else float("nan")
            modc_check = rule["id"] == "ctrl_meth" and proto in DIRECT_PROTOCOLS and not control_library
            if rule["id"] == "cpg_global":
                lo, hi = sheet.loc[s, "EXPECTED_CPG_MIN"], sheet.loc[s, "EXPECTED_CPG_MAX"]
                extra = {"low": rule["warnLow"] if is_missing(lo) else lo, "high": rule["warnHigh"] if is_missing(hi) else hi}
            if rule["id"].startswith(("ctrl_", "mbias")) and is_missing(value) and not modc_check:
                continue  # optional evidence: evaluated only when present (reported in the inventory)
            if rule["id"] in ("trim_retention", "properly_paired") and is_missing(value):
                continue
            if rule["id"] == "properly_paired" and sheet.loc[s, "PAIRED"] == "no":
                continue
            if rule["id"] == "cpg_ge10" and "cpg_baseline_absolute" in vals.columns and not bool(vals.loc[s, "cpg_baseline_absolute"]):
                rule = {**rule, "warn": None, "fail": None, "grade": "I"}  # relative (run-union) baseline: shown, not judged
            res = judge(rule, value, failcap, extra)
            if modc_check and res["status"] == "NA":
                res["message"] = MODC_UNVERIFIED
            if info_only:
                res["missing"] = False
                if res["status"] in ("PASS", "WARN", "FAIL"):
                    res["status"] = "INFO"
                    res["critical"] = False
                    res["message"] = "Control-only library, not judged: " + res["message"]
                elif res["status"] == "NA":
                    res["message"] = "Control-only library: metric not available (not judged)."
            results.append(res)
            long_rows.append({"sample": s, **{k: res[k] for k in ("rule", "status", "grade", "severity", "value", "limit", "message", "source")}})
        v, counts = verdict(results)
        if v == "GOOD" and proto in DIRECT_PROTOCOLS and not control_library and \
                not any(r["rule"] == "ctrl_meth" and r["status"] in ("PASS", "WARN", "FAIL") for r in results):
            v = "ACCEPTABLE"  # conversion of modified cytosines unverified
        if control_library and not any(r["status"] in ("PASS", "WARN", "FAIL") for r in results):
            v = "INCONCLUSIVE"  # no control evidence to judge
        issues = sorted([r for r in results if r["status"] in ("FAIL", "WARN")],
                        key=lambda r: (r["status"] != "FAIL", r["severity"] != "critical"))
        rows.append({"sample": s, "verdict": v, "n_fail": counts["fail"], "n_warn": counts["warn"],
                     "core_missing": ";".join(counts["core_missing"]), "issues": issues, "results": results,
                     "not_evaluated": [r["title"] for r in results if r["status"] == "NA" and r["missing"]],
                     "evaluated": sum(1 for r in results if r["status"] in ("PASS", "WARN", "FAIL", "INFO"))})
    return pd.DataFrame(rows).set_index("sample"), pd.DataFrame(long_rows)


def group_verdicts(groups: pd.DataFrame, rule: dict) -> pd.DataFrame:
    """CONCORDANT / MODERATE / DISCORDANT / NO_REPLICATE per GROUP. With three or more samples an outlier is named only when
    the remaining members agree; with two the atypical sample is never named."""
    out = []
    for g, r in groups.iterrows():
        if r["n"] == 1 or math.isnan(r["min_pairwise"]):
            v, note = "NO_REPLICATE", "A single sample: replicate concordance cannot be evaluated."
        elif r["min_pairwise"] >= rule["warn"]:
            v, note = "CONCORDANT", ""
        elif r["min_pairwise"] >= rule["fail"]:
            v, note = "MODERATE", ""
        else:
            v, note = "DISCORDANT", ""
        if r["n"] == 2 and v in ("MODERATE", "DISCORDANT"):
            note = "With two replicates the atypical sample cannot be named from the correlation alone."
        out.append({"group": g, "verdict": v, "note": note, "warn_line": rule["warn"], "fail_line": rule["fail"]})
    return groups.join(pd.DataFrame(out).set_index("group"))


def dataset_findings(metrics: pd.DataFrame, verdicts: pd.DataFrame, groups: pd.DataFrame, sheet: pd.DataFrame, unlisted: list[str],
                     inventory: pd.DataFrame, has_control_expectations: bool, control_polarity_note: str | None) -> list[dict]:
    f = []
    if unlisted:
        f.append({"scope": "sample sheet", "message": f"{len(unlisted)} sample(s) of the delivery are not in the sample sheet and were not evaluated: {', '.join(unlisted[:6])}."})
    singles = [g for g, r in groups.iterrows() if r["n"] == 1]
    if singles:
        f.append({"scope": "replicates", "message": f"Group(s) with a single sample: {', '.join(singles)}. Replicate concordance cannot be evaluated for them."})
    if sheet["ROLE"].eq("control_library").any():
        f.append({"scope": "control libraries", "message": f"{', '.join(sheet.loc[sheet['ROLE'] == 'control_library', 'NAME'])}: control-only library, judged on control rules only (library rules such as depth and mapping do not apply). It does not count as a biological sample."})
    if sheet["INCLUDED"].eq("no").any():
        f.append({"scope": "analysis scope", "message": f"Evaluated but marked INCLUDED=no: {', '.join(sheet.loc[sheet['INCLUDED'] == 'no', 'NAME'])}."})
    have_ctrl = metrics[["ctrl_unmeth_kit_max", "ctrl_meth_min"]].notna().any().any()
    no_exp = (" No control expectations were given (--controls or --controlProfile), so controls found in the delivery are shown "
              "but not judged.") if not has_control_expectations else ""
    direct = sheet["PROTOCOL"].isin(DIRECT_PROTOCOLS) & sheet["ROLE"].eq("sample")
    if not have_ctrl and (~sheet["PROTOCOL"].isin(DIRECT_PROTOCOLS)).any():
        msg = ("No kit conversion control (unmethylated and/or methylated) was evaluated. For bisulfite / EM-seq samples conversion "
               "rests on the non-CpG measurement (CAB standard: conversion >= 97%).")
        f.append({"scope": "conversion", "message": msg + no_exp})
    if direct.any():
        unverified = [sheet.loc[s, "NAME"] for s in sheet.index[direct] if s in metrics.index and is_missing(metrics.loc[s, "ctrl_meth_min"])]
        msg = ("TAPS / 5-base convert modified cytosines and leave unmodified ones, so the non-CpG level of these samples is a "
               "false-positive background (rule background_noncpg), not conversion efficiency; a library whose conversion failed "
               "would still show a low non-CpG level. Conversion of modified cytosines is measured only on a CpG-methylated control "
               "(rule ctrl_meth).")
        if unverified:
            msg += (f" No methylated control was judged for {len(unverified)} of {int(direct.sum())} sample(s), so conversion is "
                    "unverified and their verdicts are capped at ACCEPTABLE.")
        f.append({"scope": "conversion", "message": msg + no_exp})
    if control_polarity_note:
        f.append({"scope": "controls", "message": control_polarity_note})
    miss = inventory[inventory["status"].isin(["MISSING_RUNNABLE", "MISSING_NEEDS_INPUT"])]["test"].unique().tolist()
    if miss:
        f.append({"scope": "evidence gaps", "message": "Tests with no source in the delivery and not derived by this skill: " + ", ".join(miss) + ". See the evidence inventory for the command or input that fills each gap."})
    if sheet["PROTOCOL"].nunique() > 1:
        f.append({"scope": "protocols", "message": "Samples use different protocols (" + ", ".join(sorted(sheet['PROTOCOL'].unique())) +
                  "). Rules and overrides are applied per sample protocol; compare absolute metrics across protocols with care."})
    bad = [s for s, r in verdicts.iterrows() if r["verdict"] in ("POOR", "CAUTION")]
    if bad and len(bad) >= max(3, len(verdicts) // 3):
        f.append({"scope": "run", "message": f"{len(bad)} of {len(verdicts)} samples are POOR or CAUTION; check for a shared cause (batch, plate, lane, kit lot)."})
    return f
