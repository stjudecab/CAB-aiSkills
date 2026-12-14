#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: expr_qc_common.py
# Description:
# Shared constants, errors and helpers for expression-qc-evaluation.
#########################################################################
"""Shared constants, errors and helpers for expression-qc-evaluation."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

SKILL_VERSION = "0.4.0"

OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#000000"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "*"]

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
GROUP_COLOURS = {"CONCORDANT": "#009E73", "MODERATE": "#E69F00", "OUTLIER_PRESENT": "#CC79A7",
                 "DISCORDANT": "#D55E00", "NO_REPLICATE": "#999999"}
STATUS_COLOURS = {"PASS": "#009E73", "WARN": "#E69F00", "FAIL": "#D55E00", "INFO": "#56B4E9", "NA": "#999999"}


class QCInputError(ValueError):
    """Raised when inputs are inconsistent; the run must stop."""


def is_missing(value) -> bool:
    """True for None and NaN (the two ways a metric can be absent)."""
    if value is None:
        return True
    try:
        return bool(isinstance(value, float) and math.isnan(value))
    except TypeError:
        return False


def load_rules(path: Path) -> dict:
    """Read and sanity-check the rule table."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    ids = [r["id"] for r in doc["rules"]]
    if len(ids) != len(set(ids)):
        raise QCInputError("duplicate rule ids in the rule table")
    for r in doc["rules"]:
        for g in [r["grade"], *r.get("lineGrades", {}).values()]:
            if g not in doc["evidenceGrades"]:
                raise QCInputError(f"rule {r['id']} has unknown evidence grade {g!r}")
    return doc


def safe(text: str) -> str:
    """File-name-safe version of a label."""
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(text))


def sha256(path: Path) -> str:
    """SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fmt_value(value, spec: str = "{:.3g}") -> str:
    """Compact display of a metric value (booleans, strings and NaN handled)."""
    if is_missing(value):
        return "NA"
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        return spec.format(value)
    return str(value)
