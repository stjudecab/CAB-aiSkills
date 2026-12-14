#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: expr_qc_assess.py
# Description:
# Rule engine, verdict policy, replicate-group verdicts and dataset findings for expression-qc-evaluation.
#########################################################################
"""Rule engine and verdict policy for expression-qc-evaluation.

Verdicts follow the same policy as peak-qc-evaluation: POOR, CAUTION, ACCEPTABLE, GOOD or
INCONCLUSIVE. A rule with grade V is capped at WARN and a rule with grade I never changes a verdict.
A core rule that cannot be evaluated gives INCONCLUSIVE, never GOOD.
"""

from __future__ import annotations

import math

import pandas as pd

from expr_qc_common import fmt_value, is_missing

NOT_APPLICABLE = "n/a"
DESIGN_LIMITED_RULES = {"replicate", "pca_outlier"}


def ruleLimits(rule: dict, replicate_type: str | None = None) -> dict:
    """warn/fail/critical lines of a rule, with replicate-type overrides applied."""
    lines = {k: rule.get(k) for k in ("warn", "fail", "critical")}
    if replicate_type and replicate_type in rule.get("perReplicateType", {}):
        lines.update(rule["perReplicateType"][replicate_type])
        if "critical" not in rule["perReplicateType"][replicate_type]:
            lines["critical"] = None
    return lines


def lineCrossed(value: float, line: float | None, direction: str) -> bool:
    """True when ``value`` is beyond ``line`` in the rule's direction (below for 'min', above for 'max')."""
    if line is None:
        return False
    return value < line if direction == "min" else value > line


def line_grade(rule: dict, line: str) -> str:
    """Evidence grade of one limit line (warn, fail, critical); falls back to the rule's grade."""
    return rule.get("lineGrades", {}).get(line, rule["grade"])


def judge(rule: dict, value, failcap: dict, replicate_type: str | None = None) -> dict:
    """Evaluate one rule on one value.

    Returns a result dict with status PASS, WARN, FAIL, INFO or NA, the value, the line that decided it and its
    evidence grade, the formatted message and the remedy. A FAIL decided by a grade V line is capped at WARN and a
    result decided by a grade I line is INFO. Status NA carries ``missing=True`` when the evidence was absent (it
    blocks a GOOD call for core rules) and ``missing=False`` when the rule does not apply (for example strand
    matching for an unstranded protocol).
    """
    result = {"rule": rule["id"], "title": rule["title"], "severity": rule["severity"], "core": rule.get("core", False),
              "grade": rule["grade"], "source": rule["source"], "remedy": rule.get("remedy", ""), "value": value,
              "limit": None, "status": "NA", "message": "", "missing": False}
    if isinstance(value, str) and value == NOT_APPLICABLE:
        result["message"] = "Not applicable to this sample."
        return result
    if is_missing(value):
        result["missing"] = True
        result["message"] = "Metric not available."
        return result
    if rule.get("kind") == "boolean":
        failed = not bool(value)
        result["status"] = "FAIL" if failed else "PASS"
        result["message"] = rule["message"].format(value=value) if failed else "Matches the expected value."
        return applyGradeCap(result, failcap, rule["grade"])
    lines = ruleLimits(rule, replicate_type)
    direction = rule["direction"]
    if lines["warn"] is None and lines["fail"] is None:
        result["status"] = "INFO"
        result["message"] = rule["message"].format(value=value, limit=float("nan"))
        return result
    name = "warn" if lines["warn"] is not None else "fail"
    status, limit = "PASS", lines[name]
    if lines["critical"] is not None and lineCrossed(value, lines["critical"], direction):
        name, status, limit = "critical", "FAIL", lines["critical"]
        result["critical"] = True
    elif lines["fail"] is not None and lineCrossed(value, lines["fail"], direction):
        name, status, limit = "fail", "FAIL", lines["fail"]
    elif lines["warn"] is not None and lineCrossed(value, lines["warn"], direction):
        name, status, limit = "warn", "WARN", lines["warn"]
    result["status"], result["limit"], result["grade"] = status, limit, line_grade(rule, name)
    result["message"] = rule["message"].format(value=value, limit=limit)
    return applyGradeCap(result, failcap, result["grade"])


def applyGradeCap(result: dict, failcap: dict, grade: str) -> dict:
    """Apply the evidence-grade caps (V capped at WARN, I informational)."""
    cap = failcap.get(grade)
    if cap == "WARN" and result["status"] == "FAIL":
        result["status"] = "WARN"
        result["critical"] = False
        result["message"] += f" (capped at WARN: grade {grade} evidence)"
    if cap == "INFO" and result["status"] in ("WARN", "FAIL", "PASS"):
        result["status"] = "INFO"
    return result


def verdict(results: list[dict]) -> tuple[str, dict]:
    """Verdict and counts from the rule results of one sample (policy as in the rule table)."""
    fails = [r for r in results if r["status"] == "FAIL"]
    warns = [r for r in results if r["status"] == "WARN"]
    critical = any(r["severity"] == "critical" for r in fails) or any(r.get("critical") for r in fails)
    core_missing = [r["rule"] for r in results if r["core"] and r["status"] == "NA" and r["missing"]]
    counts = {"fail": len(fails), "warn": len(warns), "core_missing": core_missing}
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


def group_verdicts(groups: pd.DataFrame, per_sample: pd.Series, excl: dict, rule: dict) -> pd.DataFrame:
    """Replicate-group verdicts (CONCORDANT, MODERATE, DISCORDANT, OUTLIER_PRESENT, NO_REPLICATE).

    An outlier is named only for groups of three or more, and only when the remaining members reach
    the WARN line while the candidate falls below it.
    """
    rows = []
    for group, g in groups.iterrows():
        lines = ruleLimits(rule, g["replicate_type"])
        outliers = []
        if g["n"] == 1 or math.isnan(g["median_pairwise"]):
            v, note = "NO_REPLICATE", "A single sample: replicate concordance cannot be evaluated."
        else:
            low = g["min_pairwise"]
            if low >= lines["warn"]:
                v, note = "CONCORDANT", ""
            elif low >= lines["fail"]:
                v, note = "MODERATE", ""
            else:
                v, note = "DISCORDANT", ""
            if g["n"] >= 3 and low < lines["warn"]:
                for m, rest in excl.get(group, {}).items():
                    if rest >= lines["warn"] and per_sample[m] < lines["warn"]:
                        outliers.append(m)
                if outliers:
                    v, note = "OUTLIER_PRESENT", "Outlier named because the other members agree with each other."
            if g["n"] == 2 and low < lines["warn"]:
                note = "With two replicates the atypical sample cannot be named from the metrics alone."
        rows.append({"group": group, "verdict": v, "outliers": ";".join(outliers), "note": note,
                     "warn_line": lines["warn"], "fail_line": lines["fail"]})
    return groups.join(pd.DataFrame(rows).set_index("group"))


def evaluate_samples(vals: pd.DataFrame, rules_doc: dict, cab_criteria: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Rule results and verdicts for every sample.

    Args:
        vals: Library metrics joined with replicate_spearman, pca_outlier_ratio and rle_median_abs.
        rules_doc: Rule table.
        cab_criteria: Apply rules restricted to the CAB layout (``"layouts": ["cab"]``); otherwise they are not applicable.

    Returns:
        tuple: (verdict table, long rule-result table).
    """
    rules = [r for r in rules_doc["rules"] if r["scope"] in ("sample", "group")]
    failcap = rules_doc["failCap"]
    rows, long_rows = [], []
    for s in vals.index:
        results = []
        for rule in rules:
            metric = rule["metric"]
            if rule["id"] == "rseqc_agreement" and is_missing(vals.loc[s, "rseqc_dominant_fraction"]):
                continue  # evaluated only when RSeQC results were supplied
            if rule["id"] == "tin" and is_missing(vals.loc[s, "tin_median"]):
                continue
            if "cab" in rule.get("layouts", ["any"]) and not cab_criteria:
                value = NOT_APPLICABLE  # CAB house criteria are not applied to other pipelines
            else:
                value = vals.loc[s, metric] if metric in vals.columns else float("nan")
            res = judge(rule, value, failcap, vals.loc[s, "replicate_type"] if rule["id"] == "replicate" else None)
            results.append(res)
            long_rows.append({"sample": s, **{k: res[k] for k in ("rule", "status", "grade", "severity", "value", "limit",
                                                                   "message", "source")}})
        v, counts = verdict(results)
        issues = [r for r in results if r["status"] in ("FAIL", "WARN")]
        issues.sort(key=lambda r: (r["status"] != "FAIL", r["severity"] != "critical"))
        not_eval = [r["title"] for r in results if r["status"] == "NA" and r["missing"]]
        rows.append({"sample": s, "verdict": v, "n_fail": counts["fail"], "n_warn": counts["warn"],
                     "core_missing": ";".join(counts["core_missing"]), "issues": issues, "results": results,
                     "not_evaluated": not_eval,
                     "evaluated": sum(1 for r in results if r["status"] in ("PASS", "WARN", "FAIL", "INFO")),
                     "applicable": sum(1 for r in results if not (r["status"] == "NA" and not r["missing"]))})
    return pd.DataFrame(rows).set_index("sample"), pd.DataFrame(long_rows)


def missing_rule_summary(verdicts: pd.DataFrame, rules_doc: dict) -> list[dict]:
    """Verdict-relevant rules that could not be assessed for lack of an input metric, with the number of samples affected.

    Replicate and PCA rules (missing for singleton groups by design) and informational rules (grade I) are left out.

    Args:
        verdicts: Output of ``evaluate_samples`` (holds every rule result per sample).
        rules_doc: Rule table.

    Returns:
        list[dict]: rule, title, metric, core flag and the count of samples without the metric (rule-table order).
    """
    counts: dict[str, int] = {}
    for results in verdicts["results"]:
        for r in results:
            if r["rule"] in DESIGN_LIMITED_RULES or r["grade"] == "I":
                continue  # singletons are a design limit, informational rules never change a verdict
            if r["status"] == "NA" and r["missing"]:
                counts[r["rule"]] = counts.get(r["rule"], 0) + 1
    out = []
    for rule in rules_doc["rules"]:
        if rule["id"] in counts:
            out.append({"rule": rule["id"], "title": rule["title"], "metric": rule["metric"], "core": rule.get("core", False),
                        "n_missing": counts[rule["id"]], "n": len(verdicts)})
    return out


def evaluate_knockdown(knock: pd.DataFrame, rules_doc: dict) -> pd.DataFrame:
    """Apply the knockdown rule to every target row; a single knockdown sample cannot pass."""
    rule = {**rules_doc["knockdownRules"][0], "scope": "knockdown", "severity": "major", "core": False}
    statuses, messages = [], []
    for _, k in knock.iterrows():
        if k["note"]:
            statuses.append("INCONCLUSIVE")
            messages.append(k["note"])
            continue
        res = judge(rule, k["log2fc"], rules_doc["failCap"])
        status = res["status"]
        msg = res["message"]
        if k["n_kd"] < 2 and status == "PASS":
            status = "WARN"
            msg += " Only one knockdown sample: the estimate cannot pass."
        statuses.append(status)
        messages.append(msg)
    out = knock.copy()
    out["status"], out["message"] = statuses, messages
    return out


def cab_status_check(metrics: pd.DataFrame, rules_doc: dict) -> dict:
    """Compare the Automapper STATUS column with the CAB mapping-status criteria computed from the metrics.

    Returns the number of samples compared, the mismatches and whether the report STATUS values were usable.
    """
    crit = rules_doc.get("cabStatusCriteria", {}).get("criteria", [])
    mismatches, compared = [], 0
    for s in metrics.index:
        status = str(metrics.loc[s, "report_status"]).upper()
        if status not in ("PASS", "WARNING") or not crit:
            continue
        flags = []
        for c in crit:
            v = metrics.loc[s, c["metric"]]
            if is_missing(v) or (isinstance(v, str) and v == NOT_APPLICABLE):
                continue
            flags.append(v < c["value"] if c["op"] == "<" else v > c["value"])
        compared += 1
        computed = "WARNING" if any(flags) else "PASS"
        if computed != status:
            mismatches.append(f"{metrics.loc[s, 'name']} (report {status}, criteria {computed})")
    return {"compared": compared, "mismatches": mismatches}


def dataset_findings(metrics: pd.DataFrame, verdicts: pd.DataFrame, groups: pd.DataFrame, unlisted: list[str],
                     infer_used: bool, rules_doc: dict | None = None, strand_label: str = "Automapper",
                     input_notes: list[str] | None = None) -> list[dict]:
    """Run-level findings that no single sample shows.

    Args:
        metrics: Per-sample metrics.
        verdicts: Per-sample verdicts.
        groups: Replicate-group table.
        unlisted: Samples in the inputs but not in the sheet.
        infer_used: Whether any RSeQC infer_experiment result was used.
        rules_doc: Rule table (enables the CAB STATUS cross-check).
        strand_label: Name of the pipeline-reported strandedness source.
        input_notes: Warnings from the input layer (missing metrics, unit fixes) to surface in the report.

    Returns:
        list[dict]: Findings with ``scope`` and ``message``.
    """
    findings = []
    if rules_doc is not None and "results" in verdicts.columns:
        gaps = missing_rule_summary(verdicts, rules_doc)
        if gaps:
            parts = [f"{g['title']}{' (core)' if g['core'] else ''} [{g['metric']}] {g['n_missing']}/{g['n']}" for g in gaps]
            findings.append({"scope": "not assessed", "message": "Not assessed for lack of input metrics (shown as NA; a missing core "
                             "metric prevents a GOOD verdict): " + "; ".join(parts) + ". Supply the metric through --metrics, the "
                             "sample sheet or column_renames.tsv (see references/input-contract.md)."})
    for n in input_notes or []:
        if n.startswith(("Metrics present for only", "Alignment rate taken", "The expression matrix holds", "Skipped discovered")):
            findings.append({"scope": "inputs", "message": n})
    if unlisted:
        findings.append({"scope": "sample sheet", "message": f"{len(unlisted)} sample(s) of the run are not in the sample sheet "
                         f"and were not evaluated: {', '.join(unlisted[:6])}{' ...' if len(unlisted) > 6 else ''}."})
    singles = [g for g, r in groups.iterrows() if r["n"] == 1]
    if singles:
        findings.append({"scope": "replicates", "message": f"Group(s) with a single sample: {', '.join(singles)}. Replicate concordance, "
                         "PCA outlier checks and differential testing are not possible for them."})
    excluded = list(metrics.index[metrics["included"] == "no"])
    if excluded:
        findings.append({"scope": "analysis scope", "message": f"{len(excluded)} sample(s) are evaluated here but marked INCLUDED=no "
                         f"for downstream analysis: {', '.join(metrics.loc[excluded, 'name'])}."})
    uses_halving = metrics["aligned_reads"].notna() & metrics["aligned_fragments"].eq(metrics["aligned_reads"])
    if (metrics["paired"] == "unknown").all() and uses_halving.any():
        findings.append({"scope": "depth rule", "message": "PAIRED is unknown for every sample: aligned reads were compared with the "
                         "depth reference without halving for mate-pairs. Add PAIRED to the sample sheet for an exact comparison."})
    if not infer_used:
        findings.append({"scope": "strandedness", "message": f"Strandedness comes from the {strand_label} columns only. Run RSeQC "
                         "infer_experiment.py on the BAMs and pass --rseqcDir to confirm it independently."})
    if rules_doc is not None:
        chk = cab_status_check(metrics, rules_doc)
        if chk["compared"] and not chk["mismatches"]:
            findings.append({"scope": "CAB criteria", "message": f"The Automapper STATUS column agrees with the CAB mapping-status criteria "
                             f"(raw reads, mapped reads, rRNA, duplication, strand) for all {chk['compared']} samples."})
        elif chk["mismatches"]:
            findings.append({"scope": "CAB criteria", "message": f"The Automapper STATUS column disagrees with the CAB mapping-status criteria "
                             f"for {len(chk['mismatches'])} of {chk['compared']} samples: {'; '.join(chk['mismatches'][:5])}."})
    poor = [s for s, r in verdicts.iterrows() if r["verdict"] in ("POOR", "CAUTION")]
    if poor and len(poor) >= max(3, len(verdicts) // 3):
        findings.append({"scope": "run", "message": f"{len(poor)} of {len(verdicts)} samples are POOR or CAUTION; check whether a shared "
                         "cause (batch, library-prep plate, sequencing lane) affects them."})
    batches = metrics["batch"] if "batch" in metrics.columns else pd.Series("", index=metrics.index)
    if len(poor) >= 2 and batches.nunique() > 1 and (batches != "").all():
        flagged = batches[poor].value_counts()
        top, n_top = flagged.index[0], int(flagged.iloc[0])
        if n_top == len(poor) and (batches == top).sum() < len(batches):
            findings.append({"scope": "batch", "message": f"All {len(poor)} POOR or CAUTION samples are in batch {top}; "
                             "suspect a batch-level cause before excluding samples one by one."})
    return findings
