from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import intersect_bed as ib  # noqa: E402


def test_intersect_deterministic_counts():
    query = [
        {"chrom": "chr1", "start": 0, "end": 10, "parts": []},
        {"chrom": "chr1", "start": 100, "end": 110, "parts": []},
    ]
    ref = [{"chrom": "chr1", "start": 5, "end": 15, "parts": []}]
    overlaps, no_overlap, summary = ib.intersect_intervals(query, ref, 1, 0.0, 0.0)
    assert len(overlaps) == 1
    assert len(no_overlap) == 1
    assert summary[0]["has_overlap"]
    assert not summary[1]["has_overlap"]
