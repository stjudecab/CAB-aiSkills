#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: mqc_common.py
# Description:
# Shared constants, errors and helpers.
#########################################################################
"""Shared constants, errors and helpers for methylation-qc-evaluation."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

SKILL_NAME = "methylation-qc-evaluation"
SKILL_VERSION = "0.4.0"

OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#000000"]
VERDICT_ORDER = ["POOR", "CAUTION", "INCONCLUSIVE", "ACCEPTABLE", "GOOD"]
VERDICT_COLOURS = {"GOOD": "#009E73", "ACCEPTABLE": "#56B4E9", "CAUTION": "#E69F00",
                   "POOR": "#D55E00", "INCONCLUSIVE": "#999999"}
VERDICT_MEANING = {
    "GOOD": "Every evaluated rule passed and all core evidence was available.",
    "ACCEPTABLE": "Minor warnings only; usable, read the warnings.",
    "CAUTION": "At least one rule failed or several warned; use only after checking the flagged issue.",
    "POOR": "Critical or multiple failures; do not rely on this sample without a repeat or independent confirmation.",
    "INCONCLUSIVE": "A core measurement is missing, so no GOOD call is possible; see 'not evaluated'.",
}
GROUP_COLOURS = {"CONCORDANT": "#009E73", "MODERATE": "#E69F00", "DISCORDANT": "#D55E00",
                 "OUTLIER_PRESENT": "#CC79A7", "NO_REPLICATE": "#999999"}
STATUS_COLOURS = {"PASS": "#009E73", "WARN": "#E69F00", "FAIL": "#D55E00", "INFO": "#56B4E9", "NA": "#999999"}
PROTOCOLS = ("bs", "emseq", "taps", "5base")
SCOPES = ("wgs", "targeted")
PROTOCOL_LABEL = {"bs": "Bisulfite (BS-seq / WGBS / RRBS / capture-BS)", "emseq": "EM-seq (enzymatic, TET2/APOBEC)",
                  "taps": "TAPS (TET + pyridine borane)", "5base": "Illumina 5-base"}


class QCInputError(ValueError):
    """Raised when inputs are inconsistent; the run must stop (exit status 2)."""


def is_missing(value) -> bool:
    """True for None and NaN."""
    if value is None:
        return True
    try:
        return bool(isinstance(value, float) and math.isnan(value))
    except TypeError:
        return False


def to_float(text) -> float:
    """Float from a table cell; NA, n/a, empty and non-numeric text give NaN."""
    try:
        v = float(str(text).strip())
    except (TypeError, ValueError):
        return float("nan")
    return v


def load_rules(path: Path) -> dict:
    """Read and sanity-check the rule table."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    ids = [r["id"] for r in doc["rules"]]
    if len(ids) != len(set(ids)):
        raise QCInputError("duplicate rule ids in the rule table")
    for r in doc["rules"]:
        grades = [r["grade"], *r.get("lineGrades", {}).values()]
        for ov in r.get("protocolOverrides", {}).values():
            grades += list(ov.get("lineGrades", {}).values())
        for g in grades:
            if g not in doc["evidenceGrades"]:
                raise QCInputError(f"rule {r['id']} has unknown evidence grade {g!r}")
    return doc


def safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(text))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fmt_value(value, spec: str = "{:.4g}") -> str:
    if is_missing(value):
        return "NA"
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        return spec.format(value)
    return str(value)
