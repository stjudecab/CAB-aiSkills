#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: render_rules_reference.py
# Description:
# Maintenance tool: regenerate references/qc-rules.md from assets/rules.json.
#########################################################################
"""Regenerate ``references/qc-rules.md`` from ``assets/rules.json`` (maintenance tool; standard library only).

Run after every edit of the rule table:

    python scripts/render_rules_reference.py

The test suite fails when the committed reference differs from the rendered one.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def fmtLine(rule: dict, line: str) -> str:
    """Limit value with its evidence grade, or '-' when the rule has no such line.

    Args:
        rule: Rule record.
        line: 'warn', 'fail' or 'critical'.

    Returns:
        str: Formatted cell.
    """
    value = rule.get(line)
    if value is None:
        return "-"
    grade = rule.get("lineGrades", {}).get(line, rule["grade"])
    return f"{value:g} ({grade})"


def renderRules(doc: dict) -> str:
    """Markdown reference of the rule table.

    Args:
        doc: Parsed rules.json.

    Returns:
        str: Markdown text.
    """
    out = ["# Expression QC rules", "", doc["description"], "",
           "Generated from `assets/rules.json` by `scripts/render_rules_reference.py`; edit the JSON, then re-run the script.", "",
           "## Contents", "", "- [Evidence grades](#evidence-grades)", "- [Verdict policy](#verdict-policy)", "- [Rules](#rules)",
           "- [Sources and remedies](#sources-and-remedies)", "- [References](#references)", "", "## Evidence grades", ""]
    out += [f"- **{k}**: {v}" for k, v in doc["evidenceGrades"].items()]
    out += ["", "## Verdict policy", ""] + [f"- **{k}**: {v}" for k, v in doc["verdictPolicy"].items()]
    out += ["", "## Rules", "", "| Id | Rule | Metric | WARN (grade) | FAIL (grade) | Critical (grade) | Severity | Core | Layouts |",
            "|---|---|---|---|---|---|---|---|---|"]
    for r in doc["rules"]:
        out.append(f"| {r['id']} | {r['title']} | `{r['metric']}` | {fmtLine(r, 'warn')} | {fmtLine(r, 'fail')} | "
                   f"{fmtLine(r, 'critical')} | {r['severity']} | {'yes' if r.get('core') else 'no'} | {', '.join(r.get('layouts', ['all']))} |")
    out += ["", "## Sources and remedies", ""]
    for r in doc["rules"]:
        out += [f"### {r['id']}: {r['title']}", "", f"- Source ({r['grade']}): {r['source']}"]
        if r.get("remedy"):
            out.append(f"- Decision aid: {r['remedy']}")
        out.append("")
    for k in doc.get("knockdownRules", []):
        out += [f"### {k['id']}: {k['title']}", "", f"- WARN above {k['warn']} log2, FAIL above {k['fail']} log2 (grade {k['grade']}).",
                f"- Source: {k['source']}", f"- Decision aid: {k['remedy']}", ""]
    out += ["## References", ""]
    for ref in doc["references"]:
        url = f" <{ref['url']}>" if ref.get("url") else ""
        out.append(f"- {ref['title']}{url}. {ref.get('note', '')}".rstrip())
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Args:
        argv: Arguments.

    Returns:
        int: Exit status.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rules", type=Path, default=ROOT / "assets" / "rules.json", help="Rule table (default assets/rules.json).")
    parser.add_argument("--output", type=Path, default=ROOT / "references" / "qc-rules.md", help="Markdown file to write.")
    args = parser.parse_args(argv)
    args.output.write_text(renderRules(json.loads(args.rules.read_text(encoding="utf-8"))), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
