#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: expr_qc_interactive.py
# Description:
# JSON-safe conversion and clustering-order helpers for expression-qc-evaluation.
#########################################################################
"""JSON-safe conversion and clustering order helpers for expression-qc-evaluation.

The interactive report is built by expr_qc_dashboard.py on the shared dashboard core; this module keeps the small helpers
that the static figures and summary.json need (the hierarchical clustering order of the correlation heatmap and JSON cleaning).
"""

from __future__ import annotations

import json
import math

import numpy as np

def clean(obj):
    """Make an object JSON-safe: numpy scalars to Python, NaN and infinity to null."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return None if math.isnan(v) or math.isinf(v) else round(v, 6)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    return obj


def to_json(obj) -> str:
    return json.dumps(clean(obj)).replace("</", "<\\/")


def cluster_order(matrix: np.ndarray) -> list[int]:
    """Leaf order of an average-linkage clustering on 1 - correlation (identity order below 3 samples)."""
    from scipy.cluster.hierarchy import leaves_list, linkage
    from scipy.spatial.distance import squareform
    m = np.asarray(matrix, dtype=float)
    n = m.shape[0]
    if n < 3:
        return list(range(n))
    x = np.where(np.isfinite(m), m, np.nanmin(m) if np.isfinite(m).any() else 0.0)
    d = 1.0 - (x + x.T) / 2.0
    np.fill_diagonal(d, 0.0)
    d = np.clip(d, 0, None)
    return [int(i) for i in leaves_list(linkage(squareform(d, checks=False), method="average"))]
